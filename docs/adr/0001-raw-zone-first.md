# ADR 0001: Land raw responses in a lake before loading

**Status:** accepted

## Context
The pipeline could parse the API response in memory and insert straight into Postgres. That is
simpler, but if the parsing logic has a bug, or the business wants a new field next month,
the original data is gone. Takealot only ever shows *today's* prices, so a lost day can't
be fetched again.

## Decision
Every response is written, untouched, to `raw/` (gzipped JSON with request metadata) before
any parsing. Parsing produces `curated/` Parquet. Loading reads from `curated/`.

```
raw/source=takealot/snapshot_date=2026-12-03/term=air-fryer/page=001.json.gz
curated/source=takealot/snapshot_date=2026-12-03/listings.parquet
```

## Consequences
- Any day can be re-transformed and re-loaded without touching the source (`price-watch transform --date …`).
- New fields can be backfilled from the raw zone.
- Hive-style partitions mean DuckDB, Spark or Athena can query the lake directly.
- Costs a little storage (about 1 MB a day compressed).
