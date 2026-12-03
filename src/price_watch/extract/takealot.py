"""Takealot connector.

Uses the public JSON endpoint that takealot.com's own search page calls. Responses look like:

    {"sections": {"products": {
        "results": [{"product_views": {"core": {...}, "buybox_summary": {...}, ...}}, ...],
        "paging": {"next_is_after": "<cursor>", "total_num_found": 763, ...}}}}

Pages hold 36 products and are walked with the `after` cursor. The client is deliberately
polite: one request at a time, a fixed delay between requests, an honest User-Agent, and
exponential back-off on 429/5xx.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import requests
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from price_watch.extract.base import RawPage

log = logging.getLogger(__name__)

API_VERSION = "v-1-12-0"
BASE_URL = f"https://api.takealot.com/rest/{API_VERSION}/searches/products"
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class RetryableHTTPError(Exception):
    """Raised for responses worth retrying (rate limits, server errors)."""


class SchemaChangedError(Exception):
    """Raised when the response no longer has the shape the pipeline expects."""


class TakealotClient:
    name = "takealot"

    def __init__(
        self,
        session: requests.Session | None = None,
        delay_s: float = 1.5,
        timeout_s: float = 20.0,
        user_agent: str = "MzansiPriceWatch/0.1",
        sleep=time.sleep,
    ) -> None:
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": user_agent, "Accept": "application/json"})
        self.delay_s = delay_s
        self.timeout_s = timeout_s
        self._sleep = sleep

    @retry(
        reraise=True,
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=2, min=2, max=30),
        retry=retry_if_exception_type((RetryableHTTPError, requests.ConnectionError,
                                       requests.Timeout)),
        before_sleep=before_sleep_log(log, logging.WARNING),
    )
    def _get(self, params: dict[str, Any]) -> dict[str, Any]:
        resp = self.session.get(BASE_URL, params=params, timeout=self.timeout_s)
        if resp.status_code in RETRYABLE_STATUS:
            raise RetryableHTTPError(f"HTTP {resp.status_code} for {params}")
        resp.raise_for_status()
        return resp.json()

    @staticmethod
    def _products_section(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            section = payload["sections"]["products"]
            section["results"]  # noqa: B018 - existence check
        except (KeyError, TypeError) as exc:
            raise SchemaChangedError(
                "Takealot response is missing sections.products.results; the API may have changed"
            ) from exc
        return section

    def search_pages(self, term: str, max_pages: int = 3) -> Iterator[RawPage]:
        """Yield up to `max_pages` pages of results for one search term."""
        after: str | None = None
        for page_no in range(1, max_pages + 1):
            params: dict[str, Any] = {"qsearch": term}
            if after:
                params["after"] = after
            fetched_at = datetime.now(UTC)
            payload = self._get(params)
            section = self._products_section(payload)
            n = len(section["results"])
            log.info("takealot term=%r page=%d products=%d", term, page_no, n)
            yield RawPage(
                source=self.name,
                term=term,
                page=page_no,
                fetched_at=fetched_at,
                request_params=params,
                api_version=API_VERSION,
                payload=payload,
            )
            after = (section.get("paging") or {}).get("next_is_after")
            if not after or n == 0:
                break
            self._sleep(self.delay_s)
