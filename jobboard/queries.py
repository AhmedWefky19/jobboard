"""Filtering and paging over the stored postings.

Every value that comes from a user is passed as a SQL parameter; the only
strings interpolated into SQL are the ORDER BY fragments from a fixed map.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any, Sequence

from .models import Job
from .storage import JobStore, _row_to_job

SORTS: dict[str, str] = {
    "newest": "posted_at DESC, title COLLATE NOCASE ASC",
    "oldest": "posted_at ASC, title COLLATE NOCASE ASC",
    "title": "title COLLATE NOCASE ASC, posted_at DESC",
    "company": "company COLLATE NOCASE ASC, posted_at DESC",
}
DEFAULT_SORT = "newest"
MAX_PER_PAGE = 100
MAX_TERMS = 8

_LIKE_ESCAPE = "\\"


def _escape_like(value: str) -> str:
    """Escape the LIKE wildcards so a search for '50%' does not match everything."""
    return (
        value.replace(_LIKE_ESCAPE, _LIKE_ESCAPE * 2)
        .replace("%", f"{_LIKE_ESCAPE}%")
        .replace("_", f"{_LIKE_ESCAPE}_")
    )


@dataclass(frozen=True)
class JobFilter:
    """What the user asked for. Empty strings mean 'no filter'."""

    keyword: str = ""
    location: str = ""
    company: str = ""
    remote: bool | None = None
    sort: str = DEFAULT_SORT
    page: int = 1
    per_page: int = 20

    def normalised(self) -> "JobFilter":
        sort = self.sort if self.sort in SORTS else DEFAULT_SORT
        return replace(
            self,
            keyword=self.keyword.strip(),
            location=self.location.strip(),
            company=self.company.strip(),
            sort=sort,
            page=max(1, int(self.page)),
            per_page=min(MAX_PER_PAGE, max(1, int(self.per_page))),
        )

    @property
    def is_empty(self) -> bool:
        return not (self.keyword or self.location or self.company) and self.remote is None


@dataclass(frozen=True)
class SearchResult:
    jobs: list[Job]
    total: int
    page: int
    per_page: int
    pages: int

    @property
    def first_index(self) -> int:
        return 0 if not self.total else (self.page - 1) * self.per_page + 1

    @property
    def last_index(self) -> int:
        return min(self.total, self.page * self.per_page)

    @property
    def has_previous(self) -> bool:
        return self.page > 1

    @property
    def has_next(self) -> bool:
        return self.page < self.pages


def _where_clause(f: JobFilter) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    terms = [t for t in f.keyword.lower().split() if t][:MAX_TERMS]
    for term in terms:
        pattern = f"%{_escape_like(term)}%"
        clauses.append(
            "("
            "LOWER(title) LIKE ? ESCAPE '\\' OR "
            "LOWER(company) LIKE ? ESCAPE '\\' OR "
            "LOWER(location) LIKE ? ESCAPE '\\' OR "
            "LOWER(tags) LIKE ? ESCAPE '\\' OR "
            "LOWER(description) LIKE ? ESCAPE '\\'"
            ")"
        )
        params.extend([pattern] * 5)

    if f.location:
        clauses.append("LOWER(location) LIKE ? ESCAPE '\\'")
        params.append(f"%{_escape_like(f.location.lower())}%")

    if f.company:
        clauses.append("LOWER(company) LIKE ? ESCAPE '\\'")
        params.append(f"%{_escape_like(f.company.lower())}%")

    if f.remote is not None:
        clauses.append("remote = ?")
        params.append(1 if f.remote else 0)

    if not clauses:
        return "", []
    return "WHERE " + " AND ".join(clauses), params


def search_jobs(store: JobStore, filters: JobFilter) -> SearchResult:
    """Run a filtered, paged search and return the page plus the total count."""
    f = filters.normalised()
    where, params = _where_clause(f)

    total = int(
        store.conn.execute(f"SELECT COUNT(*) AS n FROM jobs {where}", params).fetchone()["n"]
    )
    pages = max(1, math.ceil(total / f.per_page))
    page = min(f.page, pages)
    offset = (page - 1) * f.per_page

    order_by = SORTS[f.sort]
    rows: Sequence[Any] = store.conn.execute(
        f"SELECT * FROM jobs {where} ORDER BY {order_by} LIMIT ? OFFSET ?",
        [*params, f.per_page, offset],
    ).fetchall()

    return SearchResult(
        jobs=[_row_to_job(row) for row in rows],
        total=total,
        page=page,
        per_page=f.per_page,
        pages=pages,
    )


def search_all(store: JobStore, filters: JobFilter) -> list[Job]:
    """Every matching posting, unpaged (used by `export`)."""
    f = filters.normalised()
    where, params = _where_clause(f)
    rows = store.conn.execute(
        f"SELECT * FROM jobs {where} ORDER BY {SORTS[f.sort]}", params
    ).fetchall()
    return [_row_to_job(row) for row in rows]
