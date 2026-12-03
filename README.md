# 🛒 Mzansi Price Watch

**Are South African online discounts real?** An end-to-end data engineering pipeline that
collects Takealot prices every day, builds a tested dimensional warehouse with dbt, and checks
every advertised "was R1,499, now R999" claim against the product's actual price history.

[![CI](https://github.com/ThatoMaja-DataScience/mzansi-price-watch/actions/workflows/ci.yml/badge.svg)](https://github.com/ThatoMaja-DataScience/mzansi-price-watch/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue) ![dbt](https://img.shields.io/badge/dbt-1.x-orange)
![Airflow](https://img.shields.io/badge/airflow-3.1-017CEE) ![Postgres](https://img.shields.io/badge/postgres-16-336791)

![Dashboard](docs/img/dashboard.png)
<sub>The screenshot shows the built-in synthetic demo data. Real runs show live Takealot products.</sub>

---

## Why this project

Retailers show a crossed-out reference price next to the selling price. That is only a real
saving if the product actually sold at the reference price recently. You can't see that
from one page visit, but you can from a daily time series. This pipeline builds that series
and judges each claim:

| Verdict | Rule (30-day look-back, configurable) |
|---|---|
| ✅ **Genuine saving** | Today's price is at least 5% below the product's 30-day median |
| 🟡 **No real saving** | A discount is advertised, but today's price is about normal (e.g. the price was raised before the "sale") |
| 🔴 **'Was' price never charged** | The reference price is higher than any price seen in the window |
| ⚪ **Insufficient history** | Fewer than 7 days observed. No verdict yet |

## Architecture

```mermaid
flowchart LR
    subgraph Source
        T[Takealot public<br/>search JSON]
    end
    subgraph Ingestion["Python (src/price_watch)"]
        E[extract<br/>cursor paging, retries,<br/>rate limiting]
        X[transform<br/>pydantic validation,<br/>reject tracking]
        L[load<br/>idempotent<br/>partition replace]
    end
    subgraph Lake["Data lake: MinIO / S3 / local"]
        R[(raw/<br/>gzipped JSON)]
        C[(curated/<br/>Parquet)]
    end
    subgraph Warehouse["Postgres + dbt"]
        RAW[(raw.listings)]
        STG[staging]
        INT[intermediate]
        M[marts<br/>fct / dim / SCD2 /<br/>discount integrity]
    end
    D[Streamlit<br/>dashboard]
    A{{Airflow 3<br/>daily 05:30 SAST}}

    T --> E --> R --> X --> C --> L --> RAW --> STG --> INT --> M --> D
    A -.orchestrates.-> E & X & L & M
```

| Layer | Tooling | What it shows an employer |
|---|---|---|
| Ingestion | `requests`, `tenacity`, `pydantic` | API pagination, retries with back-off, polite rate limiting, schema-change detection, validation with reject tracking |
| Lake | MinIO-compatible S3 (pgsty/minio), Parquet, Hive partitions | Raw/curated zones, replayability, cloud-portable storage |
| Load | Postgres, `psycopg2` | Idempotent loads (delete + insert in one transaction), load auditing |
| Transform | dbt Core | Staging → intermediate → marts, incremental fact, SCD type 2, snapshots, 30+ data tests, source freshness, exposures, docs and lineage |
| Orchestration | Airflow 3 (TaskFlow API) | Scheduling, retries, task isolation, re-runnable steps |
| Quality | pytest, dbt tests, ruff, GitHub Actions | Unit and integration tests against a real Postgres, CI on every push |
| Serving | Streamlit + Altair | A product someone can actually use |

## Quick start

**Option A: everything in Docker** (Postgres, MinIO, Airflow, dashboard)

```bash
cp .env.example .env            # on Linux: set AIRFLOW_UID=$(id -u)
make up
# Airflow   http://localhost:8080  -> trigger "price_watch_daily"
# MinIO     http://localhost:9001  (minio / minio-secret) -> see raw and curated zones
# Dashboard http://localhost:8501
```

**Option B: just Python + a Postgres** (fastest way to see it work)

```bash
python -m venv .venv && source .venv/bin/activate
make install
docker compose up -d postgres          # or point PW_PG_DSN at any Postgres
price-watch run                        # scrape today's prices -> lake -> warehouse
make dbt                               # build models + run all data tests
make dashboard
```

**See a month of history straight away:** real history builds one day at a time, so
`make demo` loads 35 days of *synthetic* data with every pricing scenario (genuine sale,
inflated reference, hike-then-sale, stock-out, stable). Synthetic rows use their own source
name and are excluded from the marts unless you opt in, so they never mix with real data.

**Collect real data while your laptop is off:** enable `.github/workflows/collect.yml`.
It runs daily on GitHub Actions and commits that day's Parquet file (about 100 KB) to a
`data` branch. `make pull-data` loads it all into your warehouse.

## Data model

```mermaid
erDiagram
    dim_products ||--o{ fct_daily_prices : "product_key"
    dim_products ||--o{ dim_price_history : "product_key"
    fct_daily_prices ||--o| mart_discount_integrity : "product_key + date"
    fct_daily_prices }o--|| mart_category_daily : "category + date"
```

- **`fct_daily_prices`**: one row per product per day (incremental, 3-day look-back for late or re-loaded data)
- **`dim_products`**: latest attributes, first/last seen, lowest/highest price
- **`dim_price_history`**: SCD type 2 price eras (`valid_from` / `valid_to` / `is_current`), built with gaps-and-islands so backfills replay correctly
- **`mart_discount_integrity`**: every advertised discount, with its 30-day min/median/max and a verdict
- **`mart_category_daily`**: KPIs per category per day
- **`snap_products`**: dbt snapshot of descriptive attributes (title, brand) over time

Full column descriptions: [`docs/data_dictionary.md`](docs/data_dictionary.md), or run `make docs`
for the dbt docs site with the lineage graph.

## Engineering decisions

Short write-ups of the trade-offs are in [`docs/adr/`](docs/adr):

1. [Keep raw responses in a lake before loading](docs/adr/0001-raw-zone-first.md)
2. [Derive SCD2 price history from daily snapshots, not dbt snapshots](docs/adr/0002-scd2-from-daily-snapshots.md)
3. [Idempotent partition-replace loads](docs/adr/0003-idempotent-loads.md)
4. [Responsible collection](docs/adr/0004-responsible-collection.md)

## Project layout

```
├── src/price_watch/     extract/ storage/ transform/ load/ pipeline.py cli.py synthetic.py
├── dbt/price_watch/     models/{staging,intermediate,marts} snapshots/ seeds/ tests/ macros/
├── dags/                Airflow DAG
├── dashboard/           Streamlit app
├── tests/               unit/ integration/ fixtures/
├── config/              search_terms.yml (what to track)
├── docker/ docker-compose.yml Makefile
└── docs/                ADRs, data dictionary, extension guide
```

## Testing

```bash
make test     # 17 pytest tests; integration tests run when PW_PG_DSN is set
make lint
make demo     # full dbt build + 30+ data tests on 35 days of synthetic data
```

CI runs all of this on every push against a Postgres service container, builds dbt twice
to prove idempotency, checks the verdicts on the synthetic scenarios, and parses the Airflow DAG.

## Extending it

- **Add Bash (TFG) as a second retailer**: implement one connector class; see [`docs/extending.md`](docs/extending.md)
- **Move to the cloud**: swap MinIO for S3 or Azure Blob (ADLS) and Postgres for a managed warehouse; the lake layout and dbt models are unchanged
- **Alerting**: post a daily Slack or email digest of new "never charged" claims

## Responsible use

This project reads the same public search JSON that takealot.com's own pages load, once a day,
at about 60 requests a run, one at a time, with a delay between requests and an honest
User-Agent. It collects no personal data. It is a personal, non-commercial portfolio
project and is not affiliated with Takealot. Check the site's current terms before running it,
and don't increase the volume. See [ADR 0004](docs/adr/0004-responsible-collection.md).

---

Built by **Thato Maja** · [LinkedIn](https://www.linkedin.com/in/thato-maja-2b7326212) ·
[Portfolio](https://thatomaja-datascience.github.io)
