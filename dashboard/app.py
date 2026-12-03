"""Mzansi Price Watch dashboard. Reads only from the dbt marts schema.

    streamlit run dashboard/app.py

Where the data comes from (first match wins):
  PW_WAREHOUSE=postgres     the Docker setup's Postgres (PW_PG_DSN)
  PW_DUCKDB_PATH / data/    a local DuckDB file built by `make dbt`
  PW_DATA_URL               the DuckDB file the daily GitHub Action publishes as a release
                            asset; this is what the hosted Streamlit Cloud app uses
"""

from __future__ import annotations

import os
import re
import tempfile
import urllib.request
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Mzansi Price Watch", page_icon="🛒", layout="wide")

ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = os.getenv("PW_WAREHOUSE", "duckdb")
DSN = os.getenv("PW_PG_DSN", "postgresql://warehouse:warehouse@localhost:5432/warehouse")
DUCKDB_PATH = Path(os.getenv("PW_DUCKDB_PATH", ROOT / "data" / "warehouse.duckdb"))
DATA_URL = os.getenv(
    "PW_DATA_URL",
    "https://github.com/ThatoMaja-DataScience/mzansi-price-watch/releases/download/"
    "data-latest/warehouse.duckdb",
)
VERDICT_LABELS = {
    "genuine_saving": "Genuine saving",
    "no_real_saving": "No real saving",
    "reference_never_charged": "'Was' price never charged",
    "insufficient_history": "Not enough history yet",
}
VERDICT_COLOURS = ["#2a9d8f", "#e9c46a", "#e76f51", "#adb5bd"]


@st.cache_resource(ttl=3600)
def duckdb_file() -> str:
    """Use the local warehouse if it exists, otherwise download the published one
    (re-downloaded at most once an hour, so the hosted app picks up each daily build)."""
    if DUCKDB_PATH.exists():
        return str(DUCKDB_PATH)
    target = Path(tempfile.gettempdir()) / "price_watch" / "warehouse.duckdb"
    target.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(DATA_URL, target)
    return str(target)


@st.cache_data(ttl=600)
def query(sql: str, **params) -> pd.DataFrame:
    if WAREHOUSE == "postgres":
        from sqlalchemy import create_engine, text

        engine = create_engine(DSN.replace("postgresql://", "postgresql+psycopg2://", 1))
        with engine.connect() as conn:
            return pd.read_sql(text(sql), conn, params=params)
    import duckdb

    # Same SQL for both engines: rewrite :name parameters to DuckDB's $name style.
    duck_sql = re.sub(r"(?<!:):(\w+)", r"$\1", sql)
    with duckdb.connect(duckdb_file(), read_only=True) as con:
        return con.execute(duck_sql, params).df()


st.title("🛒 Mzansi Price Watch")
st.caption("Daily Takealot prices, and whether the advertised discounts are real.")

try:
    latest = query("select max(snapshot_date) as d, min(snapshot_date) as first "
                   "from marts.fct_daily_prices")
except Exception as exc:  # warehouse not built yet
    st.error("Can't read the marts yet. Run `price-watch run` and `make dbt` first, or wait "
             f"for the first daily GitHub Action to publish data.\n\n{exc}")
    st.stop()

latest_day, first_day = latest.loc[0, "d"], latest.loc[0, "first"]
if latest_day is None:
    st.info("No data yet: run `price-watch run` then `dbt build`.")
    st.stop()

has_synthetic = query("select coalesce(bool_or(source = 'takealot_synthetic'), false) as s "
                      "from marts.dim_products").loc[0, "s"]
if has_synthetic:
    st.warning("Showing **synthetic demo data** (dbt was run with include_synthetic=true). "
               "Rebuild with `make dbt` to show real Takealot data only.", icon="🧪")

# ---- KPIs ---------------------------------------------------------------------------------
kpi = query(
    """
    select
      (select count(*) from marts.fct_daily_prices where snapshot_date = :d) as products,
      (select count(distinct snapshot_date) from marts.fct_daily_prices)        as days,
      (select count(*) from marts.mart_discount_integrity
        where snapshot_date = :d)                                              as claims,
      (select count(*) from marts.mart_discount_integrity
        where snapshot_date = :d and verdict = 'genuine_saving')               as genuine,
      (select count(*) from marts.mart_discount_integrity
        where snapshot_date = :d and verdict <> 'insufficient_history')        as judged
    """,
    d=latest_day,
).iloc[0]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Products tracked today", f"{kpi.products:,}")
c2.metric("Days of history", f"{kpi.days}", help=f"Since {first_day}")
c3.metric("Advertised discounts today", f"{kpi.claims:,}")
c4.metric("Judged genuine",
          f"{(100 * kpi.genuine / kpi.judged):.0f}%" if kpi.judged else "–",
          help="Share of discounts with at least 7 days of history where today's price is "
               "at least 5% below the product's 30-day median.")

if kpi.days < 7:
    st.warning(f"Only {kpi.days} day(s) of history so far. Discount verdicts appear once a "
               "product has 7 days of prices, so leave the daily schedule running.")

# ---- Verdicts by category ----------------------------------------------------------------
st.subheader(f"Are the discounts real? ({latest_day})")
verdicts = query(
    """
    select category, verdict, count(*) as n
    from marts.mart_discount_integrity
    where snapshot_date = :d
    group by 1, 2
    """,
    d=latest_day,
)
if verdicts.empty:
    st.write("No advertised discounts today.")
else:
    verdicts["Verdict"] = verdicts["verdict"].map(VERDICT_LABELS)
    st.altair_chart(
        alt.Chart(verdicts).mark_bar().encode(
            y=alt.Y("category:N", title=None, sort="-x"),
            x=alt.X("n:Q", title="Advertised discounts",
                    axis=alt.Axis(tickMinStep=1, format="d")),
            color=alt.Color("Verdict:N", scale=alt.Scale(domain=list(VERDICT_LABELS.values()),
                                                         range=VERDICT_COLOURS)),
            tooltip=["category", "Verdict", "n"],
        ),
        width="stretch",
    )

suspect = query(
    """
    select p.title, p.brand, m.category, m.selling_price, m.listing_price,
           m.claimed_discount_pct, m.effective_discount_pct, m.max_price_window,
           m.history_days, m.verdict, p.product_url
    from marts.mart_discount_integrity m
    join marts.dim_products p using (product_key)
    where m.snapshot_date = :d and m.verdict in ('reference_never_charged', 'no_real_saving')
    order by m.claimed_discount_pct desc
    """,
    d=latest_day,
)
with st.expander(f"Discounts that aren't what they seem ({len(suspect)})", expanded=True):
    suspect["verdict"] = suspect["verdict"].map(VERDICT_LABELS)
    st.dataframe(
        suspect,
        hide_index=True,
        width="stretch",
        column_config={
            "product_url": st.column_config.LinkColumn("Link", display_text="open"),
            "selling_price": st.column_config.NumberColumn("Price (R)", format="%.0f"),
            "listing_price": st.column_config.NumberColumn("'Was' (R)", format="%.0f"),
            "max_price_window": st.column_config.NumberColumn("Highest in 30d (R)",
                                                               format="%.0f"),
            "claimed_discount_pct": st.column_config.NumberColumn("Claimed %", format="%.0f%%"),
            "effective_discount_pct": st.column_config.NumberColumn("Real %", format="%.0f%%"),
        },
    )

# ---- Product explorer --------------------------------------------------------------------
st.subheader("Price history explorer")
products = query("select product_key, title, brand, category, days_observed "
                 "from marts.dim_products order by days_observed desc, title")
choice = st.selectbox(
    "Product",
    products["product_key"],
    format_func=lambda k: products.set_index("product_key").loc[k, "title"],
)
if choice:
    hist = query(
        """
        select snapshot_date, selling_price as "Price", listing_price as "'Was' price"
        from marts.fct_daily_prices where product_key = :k order by snapshot_date
        """,
        k=choice,
    ).melt("snapshot_date", var_name="Series", value_name="Rand").dropna()
    st.altair_chart(
        alt.Chart(hist).mark_line(point=True, interpolate="step-after").encode(
            x=alt.X("snapshot_date:T", title=None),
            y=alt.Y("Rand:Q", scale=alt.Scale(zero=False)),
            color=alt.Color("Series:N", scale=alt.Scale(range=["#264653", "#e76f51"])),
            tooltip=["snapshot_date:T", "Series", "Rand"],
        ),
        width="stretch",
    )
    eras = query("select selling_price, valid_from, valid_to, days_observed, is_current "
                 "from marts.dim_price_history where product_key = :k order by valid_from",
                 k=choice)
    st.caption("Price eras (SCD type 2)")
    st.dataframe(eras, hide_index=True, width="stretch")

# ---- Category trends ---------------------------------------------------------------------
st.subheader("Category trends")
cat = query("select category, snapshot_date, avg_selling_price, pct_claiming_discount, "
            "pct_in_stock from marts.mart_category_daily order by snapshot_date")
metric = st.radio("Metric", ["pct_claiming_discount", "avg_selling_price", "pct_in_stock"],
                  horizontal=True,
                  format_func={"pct_claiming_discount": "% advertising a discount",
                               "avg_selling_price": "Average price (R)",
                               "pct_in_stock": "% in stock"}.get)
st.altair_chart(
    alt.Chart(cat).mark_line().encode(
        x=alt.X("snapshot_date:T", title=None),
        y=alt.Y(f"{metric}:Q", title=None),
        color="category:N",
        tooltip=["category", "snapshot_date:T", metric],
    ),
    width="stretch",
)

st.caption("Data: public Takealot search listings, collected once a day at low volume for a "
           "personal portfolio project. Not affiliated with Takealot.")
