# ADR 0003: Idempotent partition-replace loads

**Status:** accepted

## Context
Airflow retries failed tasks, and people re-run days by hand. An append-only load would
duplicate rows on every retry.

## Decision
Each load replaces one `(source, snapshot_date)` partition inside a single transaction:
`DELETE` the partition, `INSERT` the new rows, write a `raw.load_audit` row, `COMMIT`.
The table also has a primary key on `(source, snapshot_date, search_term, plid)`.

Downstream, `fct_daily_prices` is an incremental model using `delete+insert` on
`(product_key, snapshot_date)` with a 3-day look-back, so corrected days flow through without
a full refresh.

## Consequences
- Running the same day 1 or 10 times gives the same result (tested in
  `tests/integration/test_postgres_loader.py`, and CI runs `dbt build` twice).
- A failed load rolls back completely, so there are no half-loaded days.
- Delete + insert locks the partition briefly. That's fine at this scale; at very large scale
  a staging-table swap or `MERGE` would be better.
