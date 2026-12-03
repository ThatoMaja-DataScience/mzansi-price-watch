"""
### Mzansi Price Watch: daily pipeline

Every morning (05:30 SAST):

1. **extract**: page through Takealot search results per tracked term; land raw JSON in the lake
2. **transform**: validate and flatten the raw pages into one Parquet file for the day
3. **load**: replace the day's partition in `raw.listings` (idempotent)
4. **dbt_source_freshness**: fail fast if today's data didn't arrive
5. **dbt_build**: run every model, snapshot and data test

Any step can be re-run for a past day with *Clear task*, because each step reads its input from
the lake or warehouse rather than from the previous task's memory.
"""

from __future__ import annotations

from datetime import date, timedelta

import pendulum
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import dag, get_current_context, task

SAST = "Africa/Johannesburg"
DBT = "dbt --no-use-colors {cmd} --project-dir /opt/airflow/dbt/price_watch " \
      "--profiles-dir /opt/airflow/dbt/price_watch"


def _snapshot_date() -> date:
    ctx = get_current_context()
    return pendulum.instance(ctx["logical_date"]).in_timezone(SAST).date()


@dag(
    dag_id="price_watch_daily",
    schedule="30 5 * * *",
    start_date=pendulum.datetime(2026, 12, 1, tz=SAST),
    catchup=False,
    max_active_runs=1,
    default_args={"owner": "thato", "retries": 2, "retry_delay": timedelta(minutes=10)},
    tags=["takealot", "elt", "dbt"],
    doc_md=__doc__,
)
def price_watch_daily():
    @task(execution_timeout=timedelta(minutes=45))
    def extract() -> dict:
        from price_watch import pipeline
        from price_watch.config import Settings

        res = pipeline.extract(Settings.from_env(), _snapshot_date())
        return {**res.counts, "notes": res.notes}

    @task
    def transform(_upstream: dict) -> dict:
        from price_watch import pipeline
        from price_watch.config import Settings

        return pipeline.transform(Settings.from_env(), _snapshot_date()).counts

    @task
    def load(_upstream: dict) -> dict:
        from price_watch import pipeline
        from price_watch.config import Settings

        return pipeline.load(Settings.from_env(), _snapshot_date()).counts

    freshness = BashOperator(task_id="dbt_source_freshness",
                             bash_command=DBT.format(cmd="source freshness"))
    build = BashOperator(task_id="dbt_build", bash_command=DBT.format(cmd="build"))

    load(transform(extract())) >> freshness >> build


price_watch_daily()
