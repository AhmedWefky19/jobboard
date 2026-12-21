"""Shared fixtures: a sample API payload, a seeded store and a web client."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from jobboard.models import Job
from jobboard.storage import JobStore
from jobboard.web import create_app

FIXTURES = Path(__file__).parent / "fixtures"
BASE_TIME = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


def make_job(**overrides) -> Job:
    """Build a Job with sensible defaults; pass overrides to vary one field."""
    defaults = dict(
        slug="sample-job",
        title="Sample Job",
        company="Sample Company",
        location="Berlin",
        remote=False,
        url="https://example.test/job",
        description="A sample description.",
        tags=("Python",),
        job_types=("Full-time",),
        posted_at=BASE_TIME,
    )
    defaults.update(overrides)
    return Job(**defaults)


@pytest.fixture
def sample_payload() -> dict:
    return json.loads((FIXTURES / "page_1.json").read_text(encoding="utf-8"))


@pytest.fixture
def store(tmp_path):
    job_store = JobStore(tmp_path / "jobs.db")
    job_store.init_schema()
    yield job_store
    job_store.close()


@pytest.fixture
def sample_jobs() -> list[Job]:
    return [
        make_job(
            slug="python-engineer-berlin",
            title="Senior Python Engineer",
            company="Acme GmbH",
            location="Berlin",
            remote=True,
            description="Build APIs in Python.",
            tags=("Python", "Backend"),
            posted_at=BASE_TIME,
        ),
        make_job(
            slug="product-designer-munich",
            title="Product Designer",
            company="Studio Nord",
            location="Munich",
            remote=False,
            description="Figma and design systems.",
            tags=("Design",),
            posted_at=BASE_TIME - timedelta(days=1),
        ),
        make_job(
            slug="data-engineer-berlin",
            title="Data Engineer",
            company="Acme GmbH",
            location="Berlin",
            remote=False,
            description="Pipelines with Python and SQL.",
            tags=("Python", "SQL"),
            posted_at=BASE_TIME - timedelta(days=2),
        ),
        make_job(
            slug="frontend-developer-hamburg",
            title="Frontend Developer",
            company="Kite Labs",
            location="Hamburg",
            remote=True,
            description="React and TypeScript.",
            tags=("JavaScript",),
            posted_at=BASE_TIME - timedelta(days=3),
        ),
        make_job(
            slug="sales-manager-cologne",
            title="Sales Manager 100% Remote",
            company="Vertrieb AG",
            location="Cologne",
            remote=False,
            description="Field sales, no coding.",
            tags=("Sales",),
            posted_at=BASE_TIME - timedelta(days=4),
        ),
    ]


@pytest.fixture
def seeded_store(store, sample_jobs):
    store.upsert_many(sample_jobs)
    return store


@pytest.fixture
def app(seeded_store):
    return create_app(db_path=seeded_store.db_path, per_page=2)


@pytest.fixture
def client(app):
    return app.test_client()
