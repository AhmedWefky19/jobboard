"""SQLite persistence for job postings."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Iterator, Sequence

from .formatting import to_utc
from .models import Job

SCHEMA_VERSION = 1
_CHUNK = 400

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    slug          TEXT PRIMARY KEY,
    title         TEXT NOT NULL,
    company       TEXT NOT NULL DEFAULT '',
    location      TEXT NOT NULL DEFAULT '',
    remote        INTEGER NOT NULL DEFAULT 0,
    url           TEXT NOT NULL DEFAULT '',
    description   TEXT NOT NULL DEFAULT '',
    tags          TEXT NOT NULL DEFAULT '[]',
    job_types     TEXT NOT NULL DEFAULT '[]',
    posted_at     TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    last_seen_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_jobs_posted_at ON jobs (posted_at DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_location  ON jobs (location);
CREATE INDEX IF NOT EXISTS idx_jobs_remote    ON jobs (remote);

CREATE TABLE IF NOT EXISTS sync_runs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at   TEXT NOT NULL,
    finished_at  TEXT NOT NULL,
    pages        INTEGER NOT NULL,
    fetched      INTEGER NOT NULL,
    inserted     INTEGER NOT NULL,
    updated      INTEGER NOT NULL,
    skipped      INTEGER NOT NULL
);
"""


@dataclass(frozen=True)
class UpsertStats:
    inserted: int
    updated: int

    @property
    def total(self) -> int:
        return self.inserted + self.updated


def _iso(value: datetime) -> str:
    return to_utc(value).strftime("%Y-%m-%dT%H:%M:%SZ")


def _row_to_job(row: sqlite3.Row) -> Job:
    return Job(
        slug=row["slug"],
        title=row["title"],
        company=row["company"],
        location=row["location"],
        remote=bool(row["remote"]),
        url=row["url"],
        description=row["description"],
        tags=tuple(json.loads(row["tags"] or "[]")),
        job_types=tuple(json.loads(row["job_types"] or "[]")),
        posted_at=datetime.strptime(row["posted_at"], "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        ),
    )


class JobStore:
    """A thin, explicit wrapper around one SQLite file."""

    def __init__(self, db_path: str | Path = "jobs.db") -> None:
        self.db_path = str(db_path)
        self._conn: sqlite3.Connection | None = None

    # -- connection handling ---------------------------------------------
    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            if self.db_path != ":memory:":
                Path(self.db_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(self.db_path)
            self._conn.row_factory = sqlite3.Row
            try:
                # WAL is faster for readers and writers sharing a file. Some
                # synced folders (OneDrive, network drives) reject it, and the
                # default journal mode works fine there, so a failure is not fatal.
                self._conn.execute("PRAGMA journal_mode = WAL")
            except sqlite3.DatabaseError:
                pass
            self._conn.execute("PRAGMA foreign_keys = ON")
        return self._conn

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> "JobStore":
        self.init_schema()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def init_schema(self) -> None:
        self.conn.executescript(_SCHEMA)
        self.conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        self.conn.commit()

    # -- writes -----------------------------------------------------------
    def upsert_many(self, jobs: Iterable[Job]) -> UpsertStats:
        """Insert new postings and refresh ones we already have."""
        batch = list(jobs)
        if not batch:
            return UpsertStats(inserted=0, updated=0)

        existing = self._existing_slugs([job.slug for job in batch])
        now = _iso(datetime.now(timezone.utc))

        rows = [
            (
                job.slug,
                job.title,
                job.company,
                job.location,
                1 if job.remote else 0,
                job.url,
                job.description,
                json.dumps(list(job.tags), ensure_ascii=False),
                json.dumps(list(job.job_types), ensure_ascii=False),
                _iso(job.posted_at),
                now,
                now,
            )
            for job in batch
        ]

        with self.conn:
            self.conn.executemany(
                """
                INSERT INTO jobs (
                    slug, title, company, location, remote, url, description,
                    tags, job_types, posted_at, first_seen_at, last_seen_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(slug) DO UPDATE SET
                    title         = excluded.title,
                    company       = excluded.company,
                    location      = excluded.location,
                    remote        = excluded.remote,
                    url           = excluded.url,
                    description   = excluded.description,
                    tags          = excluded.tags,
                    job_types     = excluded.job_types,
                    posted_at     = excluded.posted_at,
                    last_seen_at  = excluded.last_seen_at
                """,
                rows,
            )

        inserted = sum(1 for job in batch if job.slug not in existing)
        return UpsertStats(inserted=inserted, updated=len(batch) - inserted)

    def _existing_slugs(self, slugs: Sequence[str]) -> set[str]:
        found: set[str] = set()
        for start in range(0, len(slugs), _CHUNK):
            chunk = slugs[start : start + _CHUNK]
            placeholders = ",".join("?" for _ in chunk)
            cursor = self.conn.execute(
                f"SELECT slug FROM jobs WHERE slug IN ({placeholders})", chunk
            )
            found.update(row["slug"] for row in cursor)
        return found

    def record_sync(
        self,
        *,
        started_at: datetime,
        finished_at: datetime,
        pages: int,
        fetched: int,
        inserted: int,
        updated: int,
        skipped: int,
    ) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO sync_runs (
                    started_at, finished_at, pages, fetched, inserted, updated, skipped
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    _iso(started_at),
                    _iso(finished_at),
                    pages,
                    fetched,
                    inserted,
                    updated,
                    skipped,
                ),
            )

    # -- reads ------------------------------------------------------------
    def count(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"])

    def get(self, slug: str) -> Job | None:
        row = self.conn.execute("SELECT * FROM jobs WHERE slug = ?", (slug,)).fetchone()
        return _row_to_job(row) if row else None

    def top_locations(self, limit: int = 12) -> list[str]:
        cursor = self.conn.execute(
            """
            SELECT location, COUNT(*) AS n
            FROM jobs
            WHERE location <> ''
            GROUP BY location
            ORDER BY n DESC, location ASC
            LIMIT ?
            """,
            (limit,),
        )
        return [row["location"] for row in cursor]

    def last_sync(self) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM sync_runs ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None

    def recent_syncs(self, limit: int = 5) -> list[dict]:
        cursor = self.conn.execute(
            "SELECT * FROM sync_runs ORDER BY id DESC LIMIT ?", (limit,)
        )
        return [dict(row) for row in cursor]

    def summary(self) -> dict:
        row = self.conn.execute(
            """
            SELECT
                COUNT(*)                                        AS total,
                COUNT(DISTINCT company)                         AS companies,
                SUM(CASE WHEN remote = 1 THEN 1 ELSE 0 END)     AS remote_jobs,
                MIN(posted_at)                                  AS oldest,
                MAX(posted_at)                                  AS newest
            FROM jobs
            """
        ).fetchone()
        return {
            "total": int(row["total"] or 0),
            "companies": int(row["companies"] or 0),
            "remote_jobs": int(row["remote_jobs"] or 0),
            "oldest": row["oldest"],
            "newest": row["newest"],
        }
