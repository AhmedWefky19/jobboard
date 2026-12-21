"""HTTP client for the public Arbeitnow job-board API.

The API is free and needs no key. Its terms ask callers to be gentle and to
link back to arbeitnow.com, so this client sends an identifying User-Agent,
uses a timeout on every request, and retries with a linear backoff instead of
hammering the endpoint.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Iterator

import requests

from .models import InvalidJobError, Job

DEFAULT_BASE_URL = "https://www.arbeitnow.com/api/job-board-api"
DEFAULT_USER_AGENT = (
    "job-aggregator/1.0 (portfolio project; polite reader; "
    "links back to https://www.arbeitnow.com)"
)
_RETRY_STATUS_CODES = {429, 500, 502, 503, 504}


class ApiError(RuntimeError):
    """Raised when the upstream API cannot be read."""


@dataclass(frozen=True)
class Page:
    """One parsed page of results."""

    number: int
    jobs: tuple[Job, ...]
    skipped: int
    has_next: bool


class ArbeitnowClient:
    """Read job postings from the Arbeitnow API, one page at a time."""

    def __init__(
        self,
        *,
        base_url: str = DEFAULT_BASE_URL,
        session: requests.Session | None = None,
        timeout: float = 20.0,
        max_retries: int = 3,
        backoff_seconds: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
        user_agent: str = DEFAULT_USER_AGENT,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", user_agent)
        self.session.headers.setdefault("Accept", "application/json")
        self.timeout = timeout
        self.max_retries = max(1, max_retries)
        self.backoff_seconds = backoff_seconds
        self._sleep = sleep

    # -- single page -----------------------------------------------------
    def fetch_page(self, page: int = 1) -> dict:
        """Return the decoded JSON payload for one page (1-based)."""
        if page < 1:
            raise ValueError("page numbers start at 1")

        params = {"page": page} if page > 1 else None
        last_error: Exception | None = None

        for attempt in range(1, self.max_retries + 1):
            try:
                response = self.session.get(self.base_url, params=params, timeout=self.timeout)
            except requests.RequestException as exc:  # DNS, timeout, connection reset
                last_error = exc
            else:
                if response.status_code == 200:
                    return self._decode(response)
                if response.status_code in _RETRY_STATUS_CODES:
                    last_error = ApiError(f"HTTP {response.status_code} for page {page}")
                else:
                    raise ApiError(
                        f"unexpected HTTP {response.status_code} for page {page}"
                    )
            if attempt < self.max_retries:
                self._sleep(self.backoff_seconds * attempt)

        raise ApiError(f"could not read page {page} after {self.max_retries} attempts: {last_error}")

    @staticmethod
    def _decode(response: requests.Response) -> dict:
        try:
            payload = response.json()
        except ValueError as exc:
            raise ApiError("response was not valid JSON") from exc
        if not isinstance(payload, dict) or "data" not in payload:
            raise ApiError("response did not look like the job-board API")
        if not isinstance(payload["data"], list):
            raise ApiError("response 'data' field was not a list")
        return payload

    # -- parsing ---------------------------------------------------------
    @staticmethod
    def parse_page(number: int, payload: dict) -> Page:
        """Turn a raw payload into a Page, skipping records we cannot use."""
        jobs: list[Job] = []
        skipped = 0
        for record in payload.get("data", []):
            try:
                jobs.append(Job.from_api_record(record))
            except InvalidJobError:
                skipped += 1

        links = payload.get("links") or {}
        has_next = bool(links.get("next")) and bool(jobs)
        return Page(number=number, jobs=tuple(jobs), skipped=skipped, has_next=has_next)

    # -- iteration -------------------------------------------------------
    def iter_pages(self, max_pages: int | None = None) -> Iterator[Page]:
        """Yield pages until the API runs out of results or `max_pages` is hit."""
        if max_pages is not None and max_pages < 1:
            raise ValueError("max_pages must be at least 1")

        page_number = 1
        while True:
            payload = self.fetch_page(page_number)
            page = self.parse_page(page_number, payload)
            yield page
            if not page.has_next:
                return
            if max_pages is not None and page_number >= max_pages:
                return
            page_number += 1

    def iter_jobs(self, max_pages: int | None = None) -> Iterator[Job]:
        for page in self.iter_pages(max_pages=max_pages):
            yield from page.jobs
