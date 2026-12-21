"""Read-only aggregates over the stored postings, for the dashboard strip.

Everything here is derived from the same SQLite file the CLI fills, so the
numbers on the page always match what `jobboard stats` reports.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterable, Mapping, Sequence

from .storage import JobStore

DEFAULT_LIMIT = 6
FRESH_DAYS = 7


@dataclass(frozen=True)
class Bar:
    """One labelled count, with its length relative to the biggest in its group."""

    label: str
    count: int
    share: float

    @property
    def percent(self) -> int:
        return int(round(self.share * 100))


@dataclass(frozen=True)
class BoardAnalytics:
    total: int
    companies: int
    remote_count: int
    onsite_count: int
    fresh_count: int
    locations: int = 0
    top_companies: tuple[Bar, ...] = ()
    top_tags: tuple[Bar, ...] = ()
    top_locations: tuple[Bar, ...] = ()

    @property
    def has_data(self) -> bool:
        return self.total > 0

    @property
    def remote_share(self) -> float:
        if not self.total:
            return 0.0
        return self.remote_count / self.total

    @property
    def onsite_share(self) -> float:
        if not self.total:
            return 0.0
        return self.onsite_count / self.total

    @property
    def remote_percent(self) -> int:
        return int(round(self.remote_share * 100))

    @property
    def onsite_percent(self) -> int:
        return 100 - self.remote_percent if self.total else 0

    @property
    def fresh_percent(self) -> int:
        if not self.total:
            return 0
        return int(round(self.fresh_count / self.total * 100))


def _to_bars(counts: Mapping[str, int], limit: int) -> tuple[Bar, ...]:
    """Turn a label -> count mapping into sorted bars, dropping blank labels."""
    cleaned = {
        label.strip(): count
        for label, count in counts.items()
        if label and label.strip() and count > 0
    }
    if not cleaned:
        return ()
    ordered = sorted(cleaned.items(), key=lambda item: (-item[1], item[0].casefold()))
    top = ordered[: max(1, limit)]
    biggest = top[0][1]
    return tuple(
        Bar(label=label, count=count, share=count / biggest) for label, count in top
    )


def _counts(store: JobStore, column: str, limit: int) -> Counter[str]:
    rows = store.conn.execute(
        f"""
        SELECT {column} AS label, COUNT(*) AS n
        FROM jobs
        WHERE {column} <> ''
        GROUP BY {column}
        ORDER BY n DESC, label ASC
        LIMIT ?
        """,
        (max(limit * 3, 20),),
    ).fetchall()
    return Counter({row["label"]: int(row["n"]) for row in rows})


def _tag_counts(store: JobStore) -> Counter[str]:
    counts: Counter[str] = Counter()
    for row in store.conn.execute("SELECT tags FROM jobs"):
        try:
            tags = json.loads(row["tags"] or "[]")
        except (TypeError, ValueError):
            continue
        if not isinstance(tags, list):
            continue
        # A posting that repeats a tag should still count once for it.
        for tag in {str(tag).strip() for tag in tags}:
            if tag:
                counts[tag] += 1
    return counts


def board_analytics(
    store: JobStore,
    *,
    limit: int = DEFAULT_LIMIT,
    fresh_days: int = FRESH_DAYS,
    now: datetime | None = None,
) -> BoardAnalytics:
    """Aggregate the whole board: companies, tags, places, remote share, freshness."""
    summary = store.summary()
    total = int(summary["total"])
    remote_count = int(summary["remote_jobs"])
    moment = now or datetime.now(timezone.utc)
    cutoff = (moment - timedelta(days=fresh_days)).strftime("%Y-%m-%dT%H:%M:%SZ")

    fresh_count = int(
        store.conn.execute(
            "SELECT COUNT(*) AS n FROM jobs WHERE posted_at >= ?", (cutoff,)
        ).fetchone()["n"]
    )

    locations = int(
        store.conn.execute(
            "SELECT COUNT(DISTINCT location) AS n FROM jobs WHERE location <> ''"
        ).fetchone()["n"]
    )

    return BoardAnalytics(
        total=total,
        companies=int(summary["companies"]),
        remote_count=remote_count,
        onsite_count=total - remote_count,
        fresh_count=fresh_count,
        locations=locations,
        top_companies=_to_bars(_counts(store, "company", limit), limit),
        top_tags=_to_bars(_tag_counts(store), limit),
        top_locations=_to_bars(_counts(store, "location", limit), limit),
    )
