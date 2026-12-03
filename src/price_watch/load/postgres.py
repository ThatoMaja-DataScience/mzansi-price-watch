"""Load curated listings into the Postgres `raw` schema.

Loads are idempotent: each (source, snapshot_date) partition is replaced inside a single
transaction (delete + insert), so re-running a day never creates duplicates and a failed run
never leaves a half-loaded day behind.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, date, datetime

import pandas as pd
import psycopg2
from psycopg2.extras import execute_values

log = logging.getLogger(__name__)

DDL = """
create schema if not exists raw;

create table if not exists raw.listings (
    source               text        not null,
    snapshot_date        date        not null,
    fetched_at           timestamptz not null,
    search_term          text        not null,
    page                 integer     not null,
    position             integer     not null,
    plid                 bigint      not null,
    product_id           bigint,
    tsin                 bigint,
    title                text        not null,
    subtitle             text,
    brand                text,
    product_url          text        not null,
    selling_price        numeric(12,2) not null,
    selling_price_max    numeric(12,2),
    listing_price        numeric(12,2),
    claimed_saving_pct   numeric(5,2),
    promotion_id         bigint,
    is_in_stock          boolean,
    stock_status         text,
    distribution_centres text,
    is_preorder          boolean,
    star_rating          numeric(3,2),
    review_count         integer,
    load_id              uuid        not null,
    loaded_at            timestamptz not null default now(),
    primary key (source, snapshot_date, search_term, plid)
);

create index if not exists listings_plid_date_idx on raw.listings (plid, snapshot_date);

create table if not exists raw.load_audit (
    load_id        uuid        primary key,
    source         text        not null,
    snapshot_date  date        not null,
    rows_loaded    integer     not null,
    rows_rejected  integer     not null,
    started_at     timestamptz not null,
    finished_at    timestamptz not null
);
"""

COLUMNS = [
    "source", "snapshot_date", "fetched_at", "search_term", "page", "position", "plid",
    "product_id", "tsin", "title", "subtitle", "brand", "product_url", "selling_price",
    "selling_price_max", "listing_price", "claimed_saving_pct", "promotion_id", "is_in_stock",
    "stock_status", "distribution_centres", "is_preorder", "star_rating", "review_count",
]


class PostgresLoader:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    def ensure_schema(self) -> None:
        with psycopg2.connect(self.dsn) as conn, conn.cursor() as cur:
            cur.execute(DDL)

    def load_partition(self, df: pd.DataFrame, source: str, snapshot_date: date,
                       rows_rejected: int = 0) -> int:
        started = datetime.now(UTC)
        load_id = str(uuid.uuid4())
        # The same product can appear twice for one term if Takealot reshuffles results
        # between pages; keep its best (lowest) position.
        df = (df.sort_values("position")
                .drop_duplicates(subset=["search_term", "plid"], keep="first"))
        df = df.astype(object).where(pd.notna(df), None)
        rows = [tuple(r) + (load_id,) for r in df[COLUMNS].itertuples(index=False, name=None)]

        self.ensure_schema()
        conn = psycopg2.connect(self.dsn)
        try:
            with conn, conn.cursor() as cur:
                cur.execute(
                    "delete from raw.listings where source = %s and snapshot_date = %s",
                    (source, snapshot_date),
                )
                if rows:
                    execute_values(
                        cur,
                        f"insert into raw.listings ({', '.join(COLUMNS)}, load_id) values %s",
                        rows,
                        page_size=1000,
                    )
                cur.execute(
                    "insert into raw.load_audit values (%s, %s, %s, %s, %s, %s, %s)",
                    (load_id, source, snapshot_date, len(rows), rows_rejected, started,
                     datetime.now(UTC)),
                )
        finally:
            conn.close()
        log.info("loaded %d rows for %s %s (load_id=%s)", len(rows), source, snapshot_date,
                 load_id)
        return len(rows)
