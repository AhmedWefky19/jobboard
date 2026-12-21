from datetime import datetime, timezone

from jobboard.models import Job
from jobboard.storage import JobStore
from jobboard.web import create_app


def test_index_lists_postings(client):
    response = client.get("/")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Senior Python Engineer" in body
    assert "Product Designer" in body
    assert "postings" in body


def test_index_respects_per_page(app, client):
    body = client.get("/?per_page=2").get_data(as_text=True)

    assert body.count("job-card") == 2


def test_index_filters_by_keyword(client):
    body = client.get("/?q=designer").get_data(as_text=True)

    assert "Product Designer" in body
    assert "Senior Python Engineer" not in body


def test_index_filters_remote_only(client):
    body = client.get("/?remote=1").get_data(as_text=True)

    assert "Senior Python Engineer" in body
    assert "Data Engineer" not in body


def test_index_filters_onsite_only(client):
    body = client.get("/?remote=0").get_data(as_text=True)

    assert "Data Engineer" in body
    assert "Frontend Developer" not in body


def test_index_paginates(client):
    first = client.get("/?per_page=2&page=1").get_data(as_text=True)
    second = client.get("/?per_page=2&page=2").get_data(as_text=True)

    assert "Page 1 of 3" in first
    assert "Page 2 of 3" in second
    assert first != second


def test_index_ignores_broken_parameters(client):
    response = client.get("/?page=abc&per_page=abc&sort=nonsense&remote=maybe")

    assert response.status_code == 200


def test_index_shows_empty_state_when_nothing_matches(client):
    body = client.get("/?q=cobol").get_data(as_text=True)

    assert "No postings matched" in body


def test_detail_page_shows_description(client):
    response = client.get("/jobs/python-engineer-berlin")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Build APIs in Python." in body
    assert "Acme GmbH" in body


def test_detail_page_returns_404_for_unknown_slug(client):
    response = client.get("/jobs/nope")

    assert response.status_code == 404


def test_health_endpoint(client):
    payload = client.get("/healthz").get_json()

    assert payload["status"] == "ok"
    assert payload["postings"] == 5


def test_html_is_escaped(tmp_path, sample_jobs):
    db_path = str(tmp_path / "escape.db")
    app = create_app(db_path=db_path)
    with JobStore(db_path) as store:
        store.upsert_many([
        Job(
            slug="xss",
            title="<script>alert(1)</script>",
            company="Evil & Co",
            location="Berlin",
            remote=False,
            url="",
            description="<b>bold</b>",
            posted_at=datetime(2026, 12, 20, tzinfo=timezone.utc),
        )
        ])

    body = app.test_client().get("/").get_data(as_text=True)

    assert "<script>alert(1)</script>" not in body
    assert "&lt;script&gt;" in body
