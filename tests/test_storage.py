from dataclasses import replace
from datetime import datetime, timezone

from jobboard.storage import JobStore


def test_upsert_inserts_new_jobs(store, sample_jobs):
    stats = store.upsert_many(sample_jobs)

    assert stats.inserted == len(sample_jobs)
    assert stats.updated == 0
    assert store.count() == len(sample_jobs)


def test_upsert_updates_existing_job(store, sample_jobs):
    store.upsert_many(sample_jobs[:1])
    changed = replace(sample_jobs[0], title="Renamed Role")

    stats = store.upsert_many([changed])

    assert stats.inserted == 0
    assert stats.updated == 1
    assert store.count() == 1
    assert store.get(sample_jobs[0].slug).title == "Renamed Role"


def test_upsert_keeps_first_seen_at(store, sample_jobs):
    store.upsert_many(sample_jobs[:1])
    first_seen = store.conn.execute(
        "SELECT first_seen_at FROM jobs WHERE slug = ?", (sample_jobs[0].slug,)
    ).fetchone()["first_seen_at"]

    store.upsert_many(sample_jobs[:1])
    again = store.conn.execute(
        "SELECT first_seen_at FROM jobs WHERE slug = ?", (sample_jobs[0].slug,)
    ).fetchone()["first_seen_at"]

    assert first_seen == again


def test_upsert_empty_list_is_a_noop(store):
    stats = store.upsert_many([])

    assert (stats.inserted, stats.updated) == (0, 0)
    assert store.count() == 0


def test_round_trip_preserves_a_job(store, sample_jobs):
    job = sample_jobs[2]
    store.upsert_many([job])

    assert store.get(job.slug) == job


def test_get_returns_none_for_unknown_slug(store):
    assert store.get("does-not-exist") is None


def test_top_locations_orders_by_count(store, sample_jobs):
    store.upsert_many(sample_jobs)

    locations = store.top_locations(2)

    assert locations[0] == "Berlin"  # two postings
    assert len(locations) == 2


def test_record_sync_and_last_sync(store):
    now = datetime.now(timezone.utc)
    store.record_sync(
        started_at=now,
        finished_at=now,
        pages=2,
        fetched=600,
        inserted=580,
        updated=20,
        skipped=0,
    )

    last = store.last_sync()

    assert last["pages"] == 2
    assert last["inserted"] == 580
    assert len(store.recent_syncs()) == 1


def test_summary_counts(store, sample_jobs):
    store.upsert_many(sample_jobs)

    summary = store.summary()

    assert summary["total"] == 5
    assert summary["companies"] == 4  # Acme GmbH appears twice
    assert summary["remote_jobs"] == 2


def test_store_creates_parent_directory(tmp_path):
    nested = tmp_path / "data" / "nested" / "jobs.db"
    with JobStore(nested) as job_store:
        job_store.upsert_many([])
        assert job_store.count() == 0
    assert nested.exists()
