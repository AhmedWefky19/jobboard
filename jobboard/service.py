"""Ingestion: pull postings from the API and store them."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from .client import ArbeitnowClient
from .storage import JobStore


@dataclass(frozen=True)
class IngestReport:
    pages: int
    fetched: int
    inserted: int
    updated: int
    skipped: int
    duration_seconds: float
    started_at: datetime

    def summary(self) -> str:
        return (
            f"{self.fetched} postings from {self.pages} page(s) in "
            f"{self.duration_seconds:.1f}s - {self.inserted} new, "
            f"{self.updated} updated, {self.skipped} skipped"
        )


def ingest(
    store: JobStore,
    client: ArbeitnowClient,
    *,
    max_pages: int | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> IngestReport:
    """Fetch pages from the API and upsert every posting into the store."""
    store.init_schema()
    started_at = datetime.now(timezone.utc)
    clock = time.monotonic()

    pages = 0
    fetched = 0
    skipped = 0
    collected = []

    for page in client.iter_pages(max_pages=max_pages):
        pages += 1
        fetched += len(page.jobs)
        skipped += page.skipped
        collected.extend(page.jobs)
        if progress is not None:
            progress(page.number, fetched)

    stats = store.upsert_many(collected)
    duration = time.monotonic() - clock
    finished_at = datetime.now(timezone.utc)

    store.record_sync(
        started_at=started_at,
        finished_at=finished_at,
        pages=pages,
        fetched=fetched,
        inserted=stats.inserted,
        updated=stats.updated,
        skipped=skipped,
    )

    return IngestReport(
        pages=pages,
        fetched=fetched,
        inserted=stats.inserted,
        updated=stats.updated,
        skipped=skipped,
        duration_seconds=duration,
        started_at=started_at,
    )
