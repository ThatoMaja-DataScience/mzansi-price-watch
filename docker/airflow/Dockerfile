FROM apache/airflow:3.1.0-python3.12

USER airflow
# dbt in its own constraint-free install so its pins don't fight Airflow's.
RUN pip install --no-cache-dir "dbt-core>=1.9,<2" "dbt-postgres>=1.9,<2"

COPY --chown=airflow:root pyproject.toml README.md /opt/price_watch/
COPY --chown=airflow:root src /opt/price_watch/src
RUN pip install --no-cache-dir /opt/price_watch
