from __future__ import annotations

from datetime import date

from price_watch.transform import flatten_envelope

META = {"source": "takealot", "term": "air fryer", "page": 1,
        "fetched_at": "2026-12-03T04:00:00+00:00"}


def _env(payload, page=1):
    return {"_meta": {**META, "page": page}, "payload": payload}


def test_flattens_core_fields(takealot_page):
    records, _ = flatten_envelope(_env(takealot_page), date(2026, 12, 3))
    r = records[0]
    assert r.plid == 98945485
    assert r.brand == "Russell Hobbs"
    assert r.selling_price == 999
    assert r.listing_price == 1499
    assert r.claimed_saving_pct == 33
    assert r.distribution_centres == "CPT,DBN,JHB"
    assert r.product_url == ("https://www.takealot.com/"
                             "russell-hobbs-digital-9l-air-fryer-rhaf09s/PLID98945485")
    assert r.is_in_stock is True and r.position == 0


def test_price_range_and_non_discount_listing_price(takealot_page):
    records, _ = flatten_envelope(_env(takealot_page), date(2026, 12, 3))
    r = records[1]
    assert r.selling_price == 1099 and r.selling_price_max == 1299
    # listing price equal to selling price is not a discount -> nulled
    assert r.listing_price is None
    assert r.subtitle is None  # blank strings normalised


def test_rejects_are_reported_not_dropped(takealot_page):
    records, rejects = flatten_envelope(_env(takealot_page), date(2026, 12, 3))
    assert len(records) == 2
    assert len(rejects) == 1
    assert rejects[0]["plid"] == 555
    assert "selling_price" in rejects[0]["reason"]


def test_positions_continue_across_pages(takealot_page):
    records, _ = flatten_envelope(_env(takealot_page, page=2), date(2026, 12, 3))
    assert records[0].position == 36
