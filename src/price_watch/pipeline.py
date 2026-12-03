"""The three pipeline steps (extract -> transform -> load), callable from the CLI or Airflow.

Each step reads its input from the lake and writes its output to the lake or warehouse, so
steps can be retried or re-run for any past date independently.
"""

from __future__ import annotations

import io
import json
import logging
from dataclasses import dataclass, field
from datetime import date

import pandas as pd

from price_watch.config import Settings, load_search_terms
from price_watch.extract import Source, TakealotClient
from price_watch.load import PostgresLoader
from price_watch.storage import Lake, curated_key, lake_from_settings, raw_key
from price_watch.storage.lake import raw_prefix
from price_watch.transform import flatten_envelope

log = logging.getLogger(__name__)

MAX_FAILED_TERM_SHARE = 0.5


class ExtractFailed(RuntimeError):
    pass


@dataclass
class StepResult:
    step: str
    snapshot_date: date
    counts: dict[str, int] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def _source(settings: Settings) -> Source:
    return TakealotClient(
        delay_s=settings.request_delay_s,
        timeout_s=settings.request_timeout_s,
        user_agent=settings.user_agent,
    )


def extract(settings: Settings, snapshot_date: date, source: Source | None = None,
            lake: Lake | None = None) -> StepResult:
    source = source or _source(settings)
    lake = lake or lake_from_settings(settings)
    terms, max_pages = load_search_terms(settings.search_terms_file)
    result = StepResult("extract", snapshot_date, {"pages": 0, "terms_ok": 0, "terms_failed": 0})
    for t in terms:
        try:
            for raw_page in source.search_pages(t.term, max_pages):
                lake.put_json_gz(
                    raw_key(source.name, snapshot_date, t.term, raw_page.page),
                    raw_page.envelope(),
                )
                result.counts["pages"] += 1
            result.counts["terms_ok"] += 1
        except Exception as exc:  # one bad term must not sink the whole day
            log.exception("extract failed for term %r", t.term)
            result.counts["terms_failed"] += 1
            result.notes.append(f"{t.term}: {exc}")
    if result.counts["terms_failed"] > MAX_FAILED_TERM_SHARE * len(terms):
        raise ExtractFailed(f"{result.counts['terms_failed']}/{len(terms)} terms failed: "
                            f"{result.notes}")
    return result


def transform(settings: Settings, snapshot_date: date, source_name: str = "takealot",
              lake: Lake | None = None) -> StepResult:
    lake = lake or lake_from_settings(settings)
    keys = [k for k in lake.list_keys(raw_prefix(source_name, snapshot_date))
            if k.endswith(".json.gz")]
    if not keys:
        raise FileNotFoundError(f"No raw pages for {source_name} on {snapshot_date}")
    records, rejects = [], []
    for key in keys:
        recs, rej = flatten_envelope(lake.get_json_gz(key), snapshot_date)
        records.extend(r.model_dump() for r in recs)
        rejects.extend(rej)
    df = pd.DataFrame.from_records(records)
    buf = io.BytesIO()
    df.to_parquet(buf, index=False)
    out_key = curated_key(source_name, snapshot_date)
    lake.put_bytes(out_key, buf.getvalue())
    lake.put_bytes(out_key.replace("listings.parquet", "rejects.json"),
                   json.dumps(rejects, indent=1).encode())
    log.info("transform %s %s: %d records, %d rejects", source_name, snapshot_date,
             len(df), len(rejects))
    return StepResult("transform", snapshot_date,
                      {"raw_pages": len(keys), "records": len(df), "rejects": len(rejects)})


def load(settings: Settings, snapshot_date: date, source_name: str = "takealot",
         lake: Lake | None = None, loader: PostgresLoader | None = None) -> StepResult:
    lake = lake or lake_from_settings(settings)
    loader = loader or PostgresLoader(settings.pg_dsn)
    key = curated_key(source_name, snapshot_date)
    df = pd.read_parquet(io.BytesIO(lake.get_bytes(key)))
    rejects_key = key.replace("listings.parquet", "rejects.json")
    try:
        n_rejects = len(json.loads(lake.get_bytes(rejects_key)))
    except FileNotFoundError:
        n_rejects = 0
    n = loader.load_partition(df, source_name, snapshot_date, rows_rejected=n_rejects)
    return StepResult("load", snapshot_date, {"rows_loaded": n, "rows_rejected": n_rejects})


def run(settings: Settings, snapshot_date: date) -> list[StepResult]:
    return [
        extract(settings, snapshot_date),
        transform(settings, snapshot_date),
        load(settings, snapshot_date),
    ]
