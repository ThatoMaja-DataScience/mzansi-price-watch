"""Synthetic price history in the exact shape of a Takealot API response.

Real price history only builds up one day at a time, so this module exists for two reasons:
  1. CI: run the full pipeline + dbt tests with no network access.
  2. Demo: see the dashboard on day one, before real history has accumulated.

Synthetic rows are written under the separate source name `takealot_synthetic`, and dbt
ignores them unless you pass `--vars '{include_synthetic: true}'`. They never mix with real data.

Each product follows one pricing scenario so every discount-integrity verdict is exercised:
    stable              price barely moves, no "was" price
    genuine_sale        sells at its usual price, then drops 20% for the last few days
    inflated_reference  always sells at the same price with a permanent, never-charged "was" price
    hike_then_sale      price raised 30% for a week, then "discounted" back to normal
    stockout            goes out of stock for a stretch
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta

from price_watch.extract.base import RawPage

SOURCE = "takealot_synthetic"
SCENARIOS = ["stable", "genuine_sale", "inflated_reference", "hike_then_sale", "stockout"]
CATALOGUE = {
    "air fryer": ("Brand A", "Digital Air Fryer", 899),
    "kettle": ("Brand B", "Cordless Kettle 1.7L", 349),
    "smart tv": ("Brand C", "55 inch 4K Smart TV", 7999),
    "power bank": ("Brand D", "20000mAh Power Bank", 499),
}


def _price_for(scenario: str, base: float, day: int, n_days: int) -> tuple[float, float | None,
                                                                            bool]:
    """Return (selling_price, listing_price, in_stock) for day index `day`."""
    if scenario == "stable":
        return base, None, True
    if scenario == "genuine_sale":
        if day >= n_days - 4:
            return round(base * 0.8), base, True
        return base, None, True
    if scenario == "inflated_reference":
        return base, round(base * 1.4), True
    if scenario == "hike_then_sale":
        if n_days - 12 <= day < n_days - 4:
            return round(base * 1.3), None, True
        if day >= n_days - 4:
            return base, round(base * 1.3), True
        return base, None, True
    if scenario == "stockout":
        return base, None, not (n_days - 10 <= day < n_days - 6)
    raise ValueError(scenario)


def _view(plid: int, term: str, brand: str, title: str, selling: float, listing: float | None,
          in_stock: bool, rng: random.Random) -> dict:
    saving = f"{round((1 - selling / listing) * 100)}%" if listing else None
    return {
        "type": "product_views",
        "product_views": {
            "core": {
                "id": plid,
                "title": f"{brand} {title}",
                "slug": f"{brand}-{title}".lower().replace(" ", "-"),
                "subtitle": None,
                "brand": brand,
                "star_rating": 4.5,
                "reviews": 100,
            },
            "badges": {"entries": [], "promotion_id": 999 if listing else None},
            "review_summary": {"star_rating": round(rng.uniform(3.8, 4.9), 1),
                               "review_count": rng.randint(10, 3000)},
            "buybox_summary": {
                "listing_price": listing,
                "prices": [selling],
                "saving": saving,
                "product_id": plid * 10,
                "tsin": plid * 100,
                "is_preorder": False,
            },
            "stock_availability_summary": {
                "status": "In stock" if in_stock else "Out of stock",
                "is_in_stock": in_stock,
                "distribution_centres": ["CPT", "JHB"] if in_stock else [],
            },
        },
    }


def synthetic_pages(end_date: date, days: int, seed: int = 42) -> Iterator[tuple[date, RawPage]]:
    """Yield (snapshot_date, RawPage) for `days` days ending on `end_date`."""
    for d in range(days):
        snapshot = end_date - timedelta(days=days - 1 - d)
        rng = random.Random(seed * 10_000 + d)
        for t_idx, (term, (brand, title, base)) in enumerate(CATALOGUE.items()):
            results = []
            for s_idx, scenario in enumerate(SCENARIOS):
                plid = 9_000_000_000 + t_idx * 100 + s_idx  # far outside real PLID range
                selling, listing, stock = _price_for(scenario, base, d, days)
                results.append(_view(plid, term, brand, f"{title} ({scenario})", selling,
                                     listing, stock, rng))
            payload = {"sections": {"products": {
                "results": results,
                "paging": {"next_is_after": "", "total_num_found": len(results)},
            }}}
            yield snapshot, RawPage(
                source=SOURCE,
                term=term,
                page=1,
                fetched_at=datetime.combine(snapshot, time(4, 0), tzinfo=UTC),
                request_params={"qsearch": term},
                api_version="synthetic",
                payload=payload,
            )
