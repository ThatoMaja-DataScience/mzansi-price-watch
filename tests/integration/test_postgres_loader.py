"""Needs a running Postgres: set PW_PG_DSN (CI provides one as a service container)."""

from __future__ import annotations

import os
from datetime import UTC, date, datetime

import pandas as pd
import psycopg2
import pytest

from price_watch.load import PostgresLoader

DSN = os.getenv("PW_PG_DSN")
pytestmark = [pytest.mark.integration,
              pytest.mark.skipif(not DSN, reason="PW_PG_DSN not set")]

DAY = date(2001, 1, 1)  # far from any real data


def _frame(n: int) -> pd.DataFrame:
    return pd.DataFrame([{
        "source": "it_test", "snapshot_date": DAY, "fetched_at": datetime.now(UTC),
        "search_term": "kettle", "page": 1, "position": i, "plid": 1000 + i,
        "product_id": None, "tsin": None, "title": f"Kettle {i}", "subtitle": None,
        "brand": "B", "product_url": "https://example.test", "selling_price": 100.0 + i,
        "selling_price_max": None, "listing_price": None, "claimed_saving_pct": None,
        "promotion_id": None, "is_in_stock": True, "stock_status": "In stock",
        "distribution_centres": "JHB", "is_preorder": False, "star_rating": 4.5,
        "review_count": 3,
    } for i in range(n)])


def _count() -> int:
    with psycopg2.connect(DSN) as conn, conn.cursor() as cur:
        cur.execute("select count(*) from raw.listings where source='it_test'")
        return cur.fetchone()[0]


def test_reloading_a_day_replaces_it():
    loader = PostgresLoader(DSN)
    try:
        loader.load_partition(_frame(5), "it_test", DAY)
        loader.load_partition(_frame(5), "it_test", DAY)
        assert _count() == 5
        loader.load_partition(_frame(3), "it_test", DAY)
        assert _count() == 3
    finally:
        with psycopg2.connect(DSN) as conn, conn.cursor() as cur:
            cur.execute("delete from raw.listings where source='it_test'")
            cur.execute("delete from raw.load_audit where source='it_test'")
