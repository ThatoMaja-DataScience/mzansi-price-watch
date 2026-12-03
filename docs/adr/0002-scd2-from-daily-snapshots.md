# ADR 0002: Derive SCD2 price history from daily snapshots

**Status:** accepted

## Context
dbt snapshots are the usual way to build a type-2 slowly changing dimension. But a dbt
snapshot records the state *at the moment it runs*. If a day is loaded late, re-loaded after a
fix, or backfilled from the raw zone, the snapshot can't put that change in the right place
in history.

## Decision
Price history (`dim_price_history`) is derived from the daily fact with a gaps-and-islands
query: flag each day where the price differs from the previous observation, take a running sum
of the flags to number "price eras", then collapse each era to `valid_from` / `valid_to`.

A dbt snapshot (`snap_products`) is still used for descriptive attributes (title, brand),
where "as first seen by the pipeline" is good enough.

## Consequences
- History is deterministic: rebuilding from scratch always gives the same eras.
- Backfills and corrections just work.
- A singular test (`assert_price_history_has_no_overlaps`) guards the SCD2 invariants:
  no overlapping eras and exactly one current era per product.
