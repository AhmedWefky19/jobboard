"""Domain model: a single normalised job posting."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping

from .text import strip_html

_MAX_DESCRIPTION_CHARS = 12_000
_MAX_TAGS = 15


class InvalidJobError(ValueError):
    """Raised when an API record does not contain the fields we need."""


def _clean_str(value: Any) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    return " ".join(value.split())


def _clean_tuple(value: Any) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        return ()
    cleaned = []
    for item in value:
        text = _clean_str(item)
        if text and text not in cleaned:
            cleaned.append(text)
    return tuple(cleaned[:_MAX_TAGS])


@dataclass(frozen=True, slots=True)
class Job:
    """A normalised job posting, independent of the API that produced it."""

    slug: str
    title: str
    company: str
    location: str
    remote: bool
    url: str
    description: str
    tags: tuple[str, ...] = ()
    job_types: tuple[str, ...] = ()
    posted_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        if not self.slug:
            raise InvalidJobError("job slug is required")
        if not self.title:
            raise InvalidJobError("job title is required")

    @classmethod
    def from_api_record(cls, record: Mapping[str, Any]) -> "Job":
        """Build a Job from one record of the Arbeitnow job-board API."""
        if not isinstance(record, Mapping):
            raise InvalidJobError("record is not an object")

        slug = _clean_str(record.get("slug"))
        title = _clean_str(record.get("title"))
        if not slug or not title:
            raise InvalidJobError("record is missing a slug or a title")

        created_at = record.get("created_at")
        if isinstance(created_at, (int, float)):
            posted_at = datetime.fromtimestamp(float(created_at), tz=timezone.utc)
        else:
            raise InvalidJobError("record is missing a usable created_at timestamp")

        description = strip_html(record.get("description"))
        if len(description) > _MAX_DESCRIPTION_CHARS:
            description = description[:_MAX_DESCRIPTION_CHARS].rstrip()

        return cls(
            slug=slug,
            title=title,
            company=_clean_str(record.get("company_name")),
            location=_clean_str(record.get("location")),
            remote=bool(record.get("remote", False)),
            url=_clean_str(record.get("url")),
            description=description,
            tags=_clean_tuple(record.get("tags")),
            job_types=_clean_tuple(record.get("job_types")),
            posted_at=posted_at,
        )

    def matches_keyword(self, keyword: str) -> bool:
        """Case-insensitive check used by tests and quick in-memory filtering."""
        needle = keyword.strip().lower()
        if not needle:
            return True
        haystack = " ".join(
            [self.title, self.company, self.location, " ".join(self.tags), self.description]
        ).lower()
        return all(term in haystack for term in needle.split())
