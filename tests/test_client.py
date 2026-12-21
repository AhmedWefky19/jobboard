import pytest
import requests

from jobboard.client import ApiError, ArbeitnowClient


class FakeResponse:
    def __init__(self, payload=None, status_code=200, invalid_json=False):
        self._payload = payload
        self.status_code = status_code
        self._invalid_json = invalid_json

    def json(self):
        if self._invalid_json:
            raise ValueError("not json")
        return self._payload


class FakeSession:
    """A requests.Session stand-in that replays scripted responses."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []
        self.headers = {}

    def get(self, url, params=None, timeout=None):
        self.calls.append({"url": url, "params": params, "timeout": timeout})
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def build_client(responses, **kwargs):
    sleeps = []
    session = FakeSession(responses)
    client = ArbeitnowClient(session=session, sleep=sleeps.append, backoff_seconds=0.5, **kwargs)
    return client, session, sleeps


def test_fetch_page_returns_payload(sample_payload):
    client, session, _ = build_client([FakeResponse(sample_payload)])

    assert client.fetch_page(1) == sample_payload
    assert session.calls[0]["params"] is None
    assert session.calls[0]["timeout"] == 20.0


def test_fetch_page_sends_page_parameter(sample_payload):
    client, session, _ = build_client([FakeResponse(sample_payload)])
    client.fetch_page(3)

    assert session.calls[0]["params"] == {"page": 3}


def test_fetch_page_retries_server_errors_then_succeeds(sample_payload):
    client, session, sleeps = build_client(
        [FakeResponse({}, status_code=503), FakeResponse(sample_payload)]
    )

    assert client.fetch_page(1) == sample_payload
    assert len(session.calls) == 2
    assert sleeps == [0.5]


def test_fetch_page_retries_network_errors(sample_payload):
    client, session, _ = build_client(
        [requests.ConnectionError("boom"), FakeResponse(sample_payload)]
    )

    assert client.fetch_page(1) == sample_payload
    assert len(session.calls) == 2


def test_fetch_page_gives_up_after_max_retries():
    client, session, sleeps = build_client(
        [FakeResponse({}, status_code=500) for _ in range(3)]
    )

    with pytest.raises(ApiError, match="could not read page 1"):
        client.fetch_page(1)

    assert len(session.calls) == 3
    assert sleeps == [0.5, 1.0]


def test_fetch_page_does_not_retry_client_errors():
    client, session, _ = build_client([FakeResponse({}, status_code=404)])

    with pytest.raises(ApiError, match="HTTP 404"):
        client.fetch_page(1)

    assert len(session.calls) == 1


def test_fetch_page_rejects_invalid_json():
    client, _, _ = build_client([FakeResponse(invalid_json=True)])

    with pytest.raises(ApiError, match="not valid JSON"):
        client.fetch_page(1)


def test_fetch_page_rejects_unexpected_shape():
    client, _, _ = build_client([FakeResponse({"items": []})])

    with pytest.raises(ApiError, match="job-board API"):
        client.fetch_page(1)


def test_fetch_page_rejects_page_zero():
    client, _, _ = build_client([])

    with pytest.raises(ValueError):
        client.fetch_page(0)


def test_parse_page_skips_broken_records(sample_payload):
    page = ArbeitnowClient.parse_page(1, sample_payload)

    assert len(page.jobs) == 3
    assert page.skipped == 1
    assert page.has_next is False


def test_iter_pages_stops_at_last_page(sample_payload):
    next_payload = dict(sample_payload, links={"next": "https://example.test?page=2"})
    client, session, _ = build_client(
        [FakeResponse(next_payload), FakeResponse(sample_payload)]
    )

    pages = list(client.iter_pages())

    assert [p.number for p in pages] == [1, 2]
    assert len(session.calls) == 2


def test_iter_pages_respects_max_pages(sample_payload):
    next_payload = dict(sample_payload, links={"next": "https://example.test?page=2"})
    client, session, _ = build_client([FakeResponse(next_payload) for _ in range(5)])

    pages = list(client.iter_pages(max_pages=2))

    assert len(pages) == 2
    assert len(session.calls) == 2


def test_iter_pages_rejects_zero_max_pages(sample_payload):
    client, _, _ = build_client([FakeResponse(sample_payload)])

    with pytest.raises(ValueError):
        list(client.iter_pages(max_pages=0))


def test_iter_jobs_flattens_pages(sample_payload):
    client, _, _ = build_client([FakeResponse(sample_payload)])

    assert len(list(client.iter_jobs())) == 3
