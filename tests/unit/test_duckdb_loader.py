from __future__ import annotations

from datetime import UTC, date, datetime

import duckdb
import pandas as pd

from price_watch.load import DuckDBLoader

DAY = date(2026, 12, 3)


def _frame(n: int, day: date = DAY) -> pd.DataFrame:
    return pd.DataFrame([{
        "source": "takealot", "snapshot_date": day, "fetched_at": datetime.now(UTC),
        "search_term": "kettle", "page": 1, "position": i, "plid": 1000 + i,
        "product_id": None, "tsin": None, "title": f"Kettle {i}", "subtitle": None,
        "brand": "B", "product_url": "https://example.test", "selling_price": 100.0 + i,
        "selling_price_max": None, "listing_price": None, "claimed_saving_pct": None,
        "promotion_id": None, "is_in_stock": True, "stock_status": "In stock",
        "distribution_centres": "JHB", "is_preorder": False, "star_rating": 4.5,
        "review_count": 3,
    } for i in range(n)])


def _count(path, sql="select count(*) from raw.listings") -> int:
    with duckdb.connect(str(path), read_only=True) as con:
        return con.execute(sql).fetchone()[0]


def test_reloading_a_day_replaces_it(tmp_path):
    db = tmp_path / "wh.duckdb"
    loader = DuckDBLoader(db)
    loader.load_partition(_frame(5), "takealot", DAY)
    loader.load_partition(_frame(5), "takealot", DAY)
    assert _count(db) == 5
    loader.load_partition(_frame(3), "takealot", DAY)
    assert _count(db) == 3
    assert _count(db, "select count(*) from raw.load_audit") == 3


def test_other_days_are_untouched(tmp_path):
    db = tmp_path / "wh.duckdb"
    loader = DuckDBLoader(db)
    loader.load_partition(_frame(4, date(2026, 12, 2)), "takealot", date(2026, 12, 2))
    loader.load_partition(_frame(2), "takealot", DAY)
    loader.load_partition(_frame(1), "takealot", DAY)
    assert _count(db) == 5
