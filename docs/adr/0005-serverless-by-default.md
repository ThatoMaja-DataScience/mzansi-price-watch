# ADR 0005: Serverless by default, Docker stack optional

**Status:** accepted

## Context
The first version needed Docker running Postgres, MinIO and Airflow. That's a realistic
production shape, but it means the pipeline only runs while a laptop is on, and a recruiter
can't see results without cloning the repo and starting four containers.

## Decision
The default deployment needs no servers at all:

| Concern | Default | Optional Docker stack |
|---|---|---|
| Orchestration | GitHub Actions cron (`daily.yml`) | Airflow 3 |
| Lake | Parquet on the `data` branch (append-only) | MinIO (S3 API) |
| Warehouse | DuckDB file | Postgres 16 |
| Serving | Streamlit Community Cloud reading the published DuckDB file | Streamlit container |

The Python package and the dbt project are identical in both modes. Only environment variables
change (`PW_WAREHOUSE`, `PW_LAKE_BACKEND`), and CI builds the same dbt project on both
DuckDB and Postgres to prove it.

The daily workflow rebuilds the whole warehouse from the curated history every run, and only
publishes it if every dbt test passes. The built file is uploaded as a release asset rather than
committed, so the repository doesn't grow by a binary file every day.

## Consequences
- Free to run, always on, and there's a public dashboard link for the CV.
- Raw JSON from GitHub Actions runs is not kept (only curated Parquet is committed). The
  Docker stack keeps the full raw zone if that's needed.
- A full rebuild each day is fine at this size (thousands of rows a day). At millions of rows
  it would switch to loading only new days into a persisted warehouse.
- GitHub may pause scheduled workflows in a repository with no activity for 60 days. A push,
  or re-enabling the workflow, resumes it.
