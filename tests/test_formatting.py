from datetime import datetime, timedelta, timezone

from jobboard.formatting import format_date, humanize_ago

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)


def test_humanize_ago_minutes():
    assert humanize_ago(NOW - timedelta(minutes=5), now=NOW) == "5 min ago"


def test_humanize_ago_hours():
    assert humanize_ago(NOW - timedelta(hours=3), now=NOW) == "3 h ago"


def test_humanize_ago_days():
    assert humanize_ago(NOW - timedelta(days=9), now=NOW) == "9 d ago"


def test_humanize_ago_months():
    assert humanize_ago(NOW - timedelta(days=70), now=NOW) == "2 mo ago"


def test_humanize_ago_just_now():
    assert humanize_ago(NOW - timedelta(seconds=20), now=NOW) == "just now"


def test_humanize_ago_handles_naive_datetimes():
    assert humanize_ago(datetime(2026, 12, 21, 9, 0), now=NOW) == "3 h ago"


def test_format_date_uses_utc():
    assert format_date(NOW) == "2026-12-21"
