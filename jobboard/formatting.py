"""Formatting helpers shared by the CLI and the web UI."""

from __future__ import annotations

from datetime import datetime, timezone


def to_utc(value: datetime) -> datetime:
    """Return a timezone-aware UTC datetime (naive values are assumed to be UTC)."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def humanize_ago(when: datetime, *, now: datetime | None = None) -> str:
    """Render how long ago something happened, e.g. '3 h ago'."""
    now = to_utc(now or datetime.now(timezone.utc))
    delta_seconds = int((now - to_utc(when)).total_seconds())
    if delta_seconds < 60:
        return "just now"
    minutes = delta_seconds // 60
    if minutes < 60:
        return f"{minutes} min ago"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} h ago"
    days = hours // 24
    if days < 30:
        return f"{days} d ago"
    months = days // 30
    if months < 12:
        return f"{months} mo ago"
    return f"{days // 365} y ago"


def format_date(when: datetime) -> str:
    """Render a posting date as YYYY-MM-DD."""
    return to_utc(when).strftime("%Y-%m-%d")
