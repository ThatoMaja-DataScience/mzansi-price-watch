from __future__ import annotations

import copy

import pytest

from price_watch.extract.takealot import BASE_URL, SchemaChangedError, TakealotClient


class FakeResponse:
    def __init__(self, status: int, payload: dict | None = None):
        self.status_code = status
        self._payload = payload or {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests

            raise requests.HTTPError(f"HTTP {self.status_code}")


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []
        self.headers: dict = {}

    def get(self, url, params=None, timeout=None):
        assert url == BASE_URL
        self.calls.append(dict(params))
        return self.responses.pop(0)


@pytest.fixture(autouse=True)
def no_retry_sleep(monkeypatch):
    monkeypatch.setattr(TakealotClient._get.retry, "sleep", lambda _s: None)


def _page(base: dict, cursor: str) -> dict:
    p = copy.deepcopy(base)
    p["sections"]["products"]["paging"]["next_is_after"] = cursor
    return p


def test_walks_cursor_until_exhausted(takealot_page):
    session = FakeSession([
        FakeResponse(200, _page(takealot_page, "CURSOR2")),
        FakeResponse(200, _page(takealot_page, "")),
    ])
    client = TakealotClient(session=session, sleep=lambda _s: None)
    pages = list(client.search_pages("air fryer", max_pages=5))

    assert [p.page for p in pages] == [1, 2]
    assert session.calls == [{"qsearch": "air fryer"},
                             {"qsearch": "air fryer", "after": "CURSOR2"}]
    assert pages[0].envelope()["_meta"]["term"] == "air fryer"


def test_respects_max_pages(takealot_page):
    session = FakeSession([FakeResponse(200, _page(takealot_page, f"C{i}")) for i in range(5)])
    client = TakealotClient(session=session, sleep=lambda _s: None)
    assert len(list(client.search_pages("kettle", max_pages=2))) == 2


def test_retries_on_rate_limit(takealot_page):
    session = FakeSession([
        FakeResponse(429),
        FakeResponse(503),
        FakeResponse(200, _page(takealot_page, "")),
    ])
    client = TakealotClient(session=session, sleep=lambda _s: None)
    pages = list(client.search_pages("laptop", max_pages=1))
    assert len(pages) == 1
    assert len(session.calls) == 3


def test_fails_loudly_when_schema_changes():
    session = FakeSession([FakeResponse(200, {"unexpected": True})])
    client = TakealotClient(session=session, sleep=lambda _s: None)
    with pytest.raises(SchemaChangedError):
        list(client.search_pages("laptop", max_pages=1))


def test_sets_honest_user_agent():
    session = FakeSession([])
    TakealotClient(session=session, user_agent="MzansiPriceWatch/test")
    assert session.headers["User-Agent"] == "MzansiPriceWatch/test"
