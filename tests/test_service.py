from jobboard.client import Page
from jobboard.service import ingest


class FakeClient:
    """A stand-in for ArbeitnowClient that replays fixed pages."""

    def __init__(self, pages):
        self.pages = pages
        self.requested = []

    def iter_pages(self, max_pages=None):
        self.requested.append(max_pages)
        for page in self.pages:
            yield page


def build_pages(sample_jobs):
    return [
        Page(number=1, jobs=tuple(sample_jobs[:3]), skipped=1, has_next=True),
        Page(number=2, jobs=tuple(sample_jobs[3:]), skipped=0, has_next=False),
    ]


def test_ingest_stores_every_page(store, sample_jobs):
    client = FakeClient(build_pages(sample_jobs))

    report = ingest(store, client)

    assert report.pages == 2
    assert report.fetched == 5
    assert report.inserted == 5
    assert report.updated == 0
    assert report.skipped == 1
    assert store.count() == 5


def test_ingest_records_a_sync_run(store, sample_jobs):
    ingest(store, FakeClient(build_pages(sample_jobs)))

    last = store.last_sync()

    assert last["pages"] == 2
    assert last["fetched"] == 5
    assert last["inserted"] == 5


def test_ingest_is_idempotent(store, sample_jobs):
    pages = build_pages(sample_jobs)
    ingest(store, FakeClient(pages))
    second = ingest(store, FakeClient(pages))

    assert second.inserted == 0
    assert second.updated == 5
    assert store.count() == 5


def test_ingest_passes_max_pages_through(store, sample_jobs):
    client = FakeClient(build_pages(sample_jobs))

    ingest(store, client, max_pages=1)

    assert client.requested == [1]


def test_ingest_reports_progress(store, sample_jobs):
    seen = []

    ingest(store, FakeClient(build_pages(sample_jobs)), progress=lambda n, f: seen.append((n, f)))

    assert seen == [(1, 3), (2, 5)]


def test_report_summary_is_readable(store, sample_jobs):
    report = ingest(store, FakeClient(build_pages(sample_jobs)))

    assert "5 postings from 2 page(s)" in report.summary()
