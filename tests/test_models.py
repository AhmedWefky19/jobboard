from datetime import datetime, timezone

import pytest

from jobboard.models import InvalidJobError, Job


def test_from_api_record_maps_fields(sample_payload):
    job = Job.from_api_record(sample_payload["data"][0])

    assert job.slug == "senior-python-engineer-berlin-100001"
    assert job.title == "Senior Python Engineer (m/w/d)"
    assert job.company == "Acme Analytics GmbH"
    assert job.location == "Berlin"
    assert job.remote is True
    assert job.tags == ("Python", "Backend")
    assert job.job_types == ("Full-time",)
    assert job.posted_at == datetime.fromtimestamp(1797800000, tz=timezone.utc)


def test_from_api_record_strips_html_from_description(sample_payload):
    job = Job.from_api_record(sample_payload["data"][0])

    assert "<" not in job.description
    assert "data pipelines" in job.description
    assert "tracker()" not in job.description


def test_from_api_record_requires_slug_and_title(sample_payload):
    with pytest.raises(InvalidJobError):
        Job.from_api_record(sample_payload["data"][3])  # no title

    with pytest.raises(InvalidJobError):
        Job.from_api_record({"title": "No slug", "created_at": 1})


def test_from_api_record_requires_timestamp():
    with pytest.raises(InvalidJobError):
        Job.from_api_record({"slug": "x", "title": "y"})


def test_from_api_record_rejects_non_mapping():
    with pytest.raises(InvalidJobError):
        Job.from_api_record(["not", "a", "dict"])  # type: ignore[arg-type]


def test_tags_are_deduplicated_and_capped():
    record = {
        "slug": "x",
        "title": "y",
        "created_at": 1,
        "tags": ["a", "a", "b"] + [f"t{i}" for i in range(30)],
    }
    job = Job.from_api_record(record)
    assert job.tags[:3] == ("a", "b", "t0")
    assert len(job.tags) <= 15


def test_matches_keyword_requires_every_term(sample_payload):
    job = Job.from_api_record(sample_payload["data"][0])
    assert job.matches_keyword("python")
    assert job.matches_keyword("python backend")
    assert not job.matches_keyword("python rust")
    assert job.matches_keyword("")
