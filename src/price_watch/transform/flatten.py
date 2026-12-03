"""Turn a raw Takealot page into flat, validated listing records.

Every product in a page becomes one ListingRecord. Products that fail validation are not
silently dropped: they are returned as rejects with a reason, counted in the load audit,
and can be inspected later.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

PRODUCT_URL = "https://www.takealot.com/{slug}/PLID{plid}"


class ListingRecord(BaseModel):
    source: str
    snapshot_date: date
    fetched_at: datetime
    search_term: str
    page: int = Field(ge=1)
    position: int = Field(ge=0)  # rank within the search results, 0-based across pages

    plid: int = Field(gt=0, description="Takealot product-line id (the PLID in the URL)")
    product_id: int | None = None
    tsin: int | None = Field(default=None, description="id of the offer winning the buy box")
    title: str = Field(min_length=1)
    subtitle: str | None = None
    brand: str | None = None
    product_url: str

    selling_price: float = Field(gt=0, description="price shown to the shopper, ZAR")
    selling_price_max: float | None = Field(default=None, description="top of a 'from R x' range")
    listing_price: float | None = Field(default=None, description="crossed-out 'was' price, ZAR")
    claimed_saving_pct: float | None = Field(default=None, ge=0, le=100)
    promotion_id: int | None = None

    is_in_stock: bool | None = None
    stock_status: str | None = None
    distribution_centres: str | None = None
    is_preorder: bool | None = None

    star_rating: float | None = Field(default=None, ge=0, le=5)
    review_count: int | None = Field(default=None, ge=0)

    @field_validator("brand", "subtitle", mode="before")
    @classmethod
    def blank_to_none(cls, v: Any) -> Any:
        return v.strip() or None if isinstance(v, str) else v

    @model_validator(mode="after")
    def listing_price_must_exceed_selling(self) -> ListingRecord:
        # A "was" price at or below the current price is not a discount; keep the row but
        # null the field so downstream discount maths stays honest.
        if self.listing_price is not None and self.listing_price <= self.selling_price:
            self.listing_price = None
        return self


def _parse_pct(text: Any) -> float | None:
    if not isinstance(text, str):
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", text)
    return float(m.group(1)) if m else None


def _product_to_dict(view: dict[str, Any], meta: dict[str, Any], snapshot_date: date,
                     position: int) -> dict[str, Any]:
    core = view.get("core") or {}
    buybox = view.get("buybox_summary") or {}
    stock = view.get("stock_availability_summary") or {}
    reviews = view.get("review_summary") or {}
    badges = view.get("badges") or {}
    prices = [p for p in (buybox.get("prices") or []) if p is not None]
    dcs = stock.get("distribution_centres") or []
    return {
        "source": meta["source"],
        "snapshot_date": snapshot_date,
        "fetched_at": meta["fetched_at"],
        "search_term": meta["term"],
        "page": meta["page"],
        "position": position,
        "plid": core.get("id"),
        "product_id": buybox.get("product_id"),
        "tsin": buybox.get("tsin"),
        "title": core.get("title"),
        "subtitle": core.get("subtitle"),
        "brand": core.get("brand"),
        "product_url": PRODUCT_URL.format(slug=core.get("slug") or "product", plid=core.get("id")),
        "selling_price": min(prices) if prices else None,
        "selling_price_max": max(prices) if len(prices) > 1 else None,
        "listing_price": buybox.get("listing_price"),
        "claimed_saving_pct": _parse_pct(buybox.get("saving")),
        "promotion_id": badges.get("promotion_id"),
        "is_in_stock": stock.get("is_in_stock"),
        "stock_status": stock.get("status"),
        "distribution_centres": ",".join(sorted(dcs)) or None,
        "is_preorder": buybox.get("is_preorder"),
        "star_rating": reviews.get("star_rating", core.get("star_rating")),
        "review_count": reviews.get("review_count", core.get("reviews")),
    }


def flatten_envelope(
    envelope: dict[str, Any], snapshot_date: date, page_size: int = 36
) -> tuple[list[ListingRecord], list[dict[str, Any]]]:
    """Return (valid records, rejects) for one raw page envelope."""
    meta = envelope["_meta"]
    results = envelope["payload"]["sections"]["products"]["results"]
    offset = (meta["page"] - 1) * page_size
    records: list[ListingRecord] = []
    rejects: list[dict[str, Any]] = []
    for i, item in enumerate(results):
        view = item.get("product_views") or {}
        candidate = _product_to_dict(view, meta, snapshot_date, offset + i)
        try:
            records.append(ListingRecord.model_validate(candidate))
        except ValidationError as exc:
            rejects.append({
                "search_term": meta["term"],
                "page": meta["page"],
                "position": offset + i,
                "plid": candidate.get("plid"),
                "reason": "; ".join(
                    f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()
                ),
            })
    return records, rejects
