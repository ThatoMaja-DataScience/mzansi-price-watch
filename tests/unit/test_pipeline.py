from __future__ import annotations

import io
from collections import Counter
from dataclasses import replace
from datetime import UTC, date, datetime

import pandas as pd
import pytest

from price_watch import pipeline, synthetic
from price_watch.config import Settings
from price_watch.extract.base import RawPage
from price_watch.storage import LocalLake, curated_key, raw_key

DAY = date(2026, 12, 3)


class FakeSource:
    name = "takealot"

    def __init__(self, payload, fail_terms=()):
        self.payload = payload
        self.fail_terms = set(fail_terms)

    def search_pages(self, term, max_pages):
        if term in self.fail_terms:
            raise ConnectionError("boom")
        for page in range(1, max_pages + 1):
            yield RawPage("takealot", term, page, datetime(2026, 12, 3, 4, tzinfo=UTC),
                          {"qsearch": term}, "test", self.payload)


@pytest.fixture
def settings(tmp_path, search_terms_file):
    return replace(Settings.from_env(), lake_root=str(tmp_path / "lake"),
                   search_terms_file=search_terms_file)


def test_extract_then_transform(settings, takealot_page):
    lake = LocalLake(settings.lake_root)
    res = pipeline.extract(settings, DAY, source=FakeSource(takealot_page), lake=lake)
    assert res.counts == {"pages": 6, "terms_ok": 3, "terms_failed": 0}
    assert lake.list_keys("raw/")[0] == raw_key("takealot", DAY, "air fryer", 1)

    res = pipeline.transform(settings, DAY, lake=lake)
    assert res.counts == {"raw_pages": 6, "records": 12, "rejects": 6}
    df = pd.read_parquet(io.BytesIO(lake.get_bytes(curated_key("takealot", DAY))))
    assert set(df["search_term"]) == {"air fryer", "kettle", "laptop"}
    assert df["selling_price"].gt(0).all()


def test_extract_tolerates_a_failing_term(settings, takealot_page):
    lake = LocalLake(settings.lake_root)
    res = pipeline.extract(settings, DAY, FakeSource(takealot_page, {"kettle"}), lake)
    assert res.counts["terms_failed"] == 1 and res.counts["terms_ok"] == 2


def test_extract_fails_when_most_terms_fail(settings, takealot_page):
    lake = LocalLake(settings.lake_root)
    with pytest.raises(pipeline.ExtractFailed):
        pipeline.extract(settings, DAY, FakeSource(takealot_page, {"kettle", "laptop"}), lake)


def test_transform_without_raw_data_raises(settings):
    with pytest.raises(FileNotFoundError):
        pipeline.transform(settings, DAY, lake=LocalLake(settings.lake_root))


def test_synthetic_history_covers_every_scenario():
    pages = list(synthetic.synthetic_pages(DAY, days=30))
    assert len({d for d, _ in pages}) == 30
    titles = Counter(
        r["product_views"]["core"]["title"].split("(")[-1].rstrip(")")
        for _, p in pages for r in p.payload["sections"]["products"]["results"]
    )
    assert set(titles) == set(synthetic.SCENARIOS)
