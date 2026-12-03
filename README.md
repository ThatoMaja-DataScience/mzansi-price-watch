# 🛒 Mzansi Price Watch

**Are South African online discounts real?** An end-to-end data engineering pipeline that
collects Takealot prices every day, builds a tested dimensional warehouse with dbt, and checks
every advertised "was R1,499, now R999" claim against the product's actual price history.

[![CI](https://github.com/ThatoMaja-DataScience/mzansi-price-watch/actions/workflows/ci.yml/badge.svg)](https://github.com/ThatoMaja-DataScience/mzansi-price-watch/actions/workflows/ci.yml)
[![Daily pipeline](https://github.com/ThatoMaja-DataScience/mzansi-price-watch/actions/workflows/daily.yml/badge.svg)](https://github.com/ThatoMaja-DataScience/mzansi-price-watch/actions/workflows/daily.yml)
![Python](https://img.shields.io/badge/python-3.12-blue) ![dbt](https://img.shields.io/badge/dbt-1.x-orange)
![DuckDB](https://img.shields.io/badge/duckdb-warehouse-yellow) ![Postgres](https://img.shields.io/badge/postgres-optional-336791)

**▶ Live dashboard:** _add your Streamlit link here after deploying (see [Deploy the dashboard](#deploy-the-dashboard))_

![Dashboard](docs/img/dashboard.png)
<sub>The screenshot shows the built-in synthetic demo data. The live dashboard shows real Takealot products.</sub>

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

It runs in production on GitHub Actions with no servers, and every part can also run locally.

```mermaid
flowchart LR
    T[Takealot public<br/>search JSON]
    subgraph GHA["GitHub Actions · daily 05:30 SAST"]
        E[extract<br/>cursor paging, retries,<br/>rate limiting]
        X[transform<br/>pydantic validation,<br/>reject tracking]
        L[load<br/>idempotent<br/>partition replace]
        B[dbt build<br/>models + 30+ tests]
    end
    D[(data branch<br/>curated Parquet<br/>= full history)]
    W[(warehouse.duckdb<br/>published as a<br/>release asset)]
    S[Streamlit Cloud<br/>live dashboard]

    T --> E --> X --> D --> L --> B --> W --> S
```

| Layer | Tooling | What it shows an employer |
|---|---|---|
| Ingestion | `requests`, `tenacity`, `pydantic` | API pagination, retries with back-off, polite rate limiting, schema-change detection, validation with reject tracking |
| Lake | Parquet, Hive-style partitions, raw/curated zones | Replayable history, cloud-portable layout |
| Load | DuckDB (default) or Postgres | Idempotent loads (delete + insert in one transaction), load auditing |
| Transform | dbt Core | Staging → intermediate → marts, incremental fact, SCD type 2, snapshots, 30+ data tests, exposures, docs and lineage |
| Orchestration | GitHub Actions (default) or Airflow 3 | Scheduling, quality gates (no publish if a test fails), re-runnable steps |
| Quality | pytest, dbt tests, ruff, CI on two warehouses | The same dbt project passes on DuckDB **and** Postgres |
| Serving | Streamlit + Altair on Streamlit Community Cloud | A public product someone can actually use |

## Quick start (no Docker)

You only need Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev,dbt,dashboard]"

price-watch run                    # scrape today's prices -> data/lake -> data/warehouse.duckdb
cd dbt/price_watch && dbt build --profiles-dir . && cd ../..
streamlit run dashboard/app.py     # http://localhost:8501
```

On macOS or Linux, the Makefile shortens this to `make install`, `make pipeline` and `make dashboard`.

**See a month of history straight away:** real history builds one day at a time, so
`price-watch demo --days 35` followed by `dbt build --vars '{include_synthetic: true}'` loads
35 days of *synthetic* data covering every pricing scenario. Synthetic rows use their own
source name and are excluded unless you opt in, so they never mix with real data.

**Use the real history locally:** `make download` fetches the warehouse the daily pipeline
published. `make pull-data` copies every curated day from the `data` branch and reloads it.

## Run it in production (free)

1. **Push the repo to GitHub.** The [Daily pipeline](.github/workflows/daily.yml) workflow runs
   every morning. Trigger the first run by hand from **Actions → Daily pipeline → Run workflow**.
2. Each run scrapes today's prices and appends the curated Parquet file to the `data` branch.
   It then rebuilds the warehouse from all history and runs every dbt test. Only if they all
   pass does it publish `warehouse.duckdb` to the `data-latest` release. Each run's summary page
   shows the day's verdict counts.

### Deploy the dashboard
1. Sign in at [share.streamlit.io](https://share.streamlit.io) with GitHub.
2. **Create app**, then choose this repo, branch `main`, and main file `dashboard/app.py`.
3. Deploy. The app downloads the latest published warehouse, refreshing hourly, so it updates every day by itself.
4. Paste the app's URL at the top of this README and on your CV.

## Optional: the full Docker stack

The same pipeline also runs as a classic platform with Postgres, MinIO (S3-compatible storage),
Airflow 3 and Streamlit:

```bash
cp .env.example .env               # on Linux: set AIRFLOW_UID=$(id -u)
docker compose up -d --build
# Airflow http://localhost:8080 · MinIO http://localhost:9001 · Dashboard http://localhost:8501
```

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
5. [Serverless by default, Docker stack optional](docs/adr/0005-serverless-by-default.md)

## Project layout

```
├── src/price_watch/     extract/ storage/ transform/ load/ pipeline.py cli.py synthetic.py
├── dbt/price_watch/     models/{staging,intermediate,marts} snapshots/ seeds/ tests/ macros/
├── dashboard/           Streamlit app (+ requirements.txt for Streamlit Cloud)
├── .github/workflows/   daily.yml (production pipeline), ci.yml (tests on DuckDB + Postgres)
├── dags/                Airflow DAG (Docker stack)
├── tests/               unit/ integration/ fixtures/
├── config/              search_terms.yml (what to track)
└── docs/                ADRs, data dictionary, extension guide
```

## Testing

```bash
pytest -q        # 19 tests; Postgres integration tests run when PW_PG_DSN is set
ruff check .
make demo        # full dbt build + 30+ data tests on 35 days of synthetic data
```

CI runs everything on both DuckDB and Postgres, builds dbt twice to prove idempotency, checks the
verdicts on the synthetic scenarios, and parses the Airflow DAG.

## Extending it

- **Add Bash (TFG) as a second retailer**: implement one connector class; see [`docs/extending.md`](docs/extending.md)
- **Move to a cloud warehouse**: point dbt at MotherDuck, Postgres, Snowflake or BigQuery; the models are standard SQL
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
