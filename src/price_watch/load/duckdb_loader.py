"""Load curated listings into a DuckDB file: the default, server-free warehouse.

Same contract as PostgresLoader: each (source, snapshot_date) partition is replaced inside a
single transaction, so re-running a day is safe.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, date, datetime
from pathlib import Path

import duckdb
import pandas as pd

from price_watch.load.postgres import COLUMNS, DDL

log = logging.getLogger(__name__)


class DuckDBLoader:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def _connect(self) -> duckdb.DuckDBPyConnection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        return duckdb.connect(str(self.path))

    def ensure_schema(self) -> None:
        with self._connect() as con:
            con.execute(DDL)

    def load_partition(self, df: pd.DataFrame, source: str, snapshot_date: date,
                       rows_rejected: int = 0) -> int:
        started = datetime.now(UTC)
        load_id = str(uuid.uuid4())
        df = (df.sort_values("position")
                .drop_duplicates(subset=["search_term", "plid"], keep="first"))
        batch = df[COLUMNS].copy()
        batch["load_id"] = load_id

        with self._connect() as con:
            con.execute(DDL)
            con.execute("begin transaction")
            try:
                con.execute("delete from raw.listings where source = ? and snapshot_date = ?",
                            [source, snapshot_date])
                con.register("batch", batch)
                con.execute(
                    f"insert into raw.listings ({', '.join(COLUMNS)}, load_id) "
                    f"select {', '.join(COLUMNS)}, load_id::uuid from batch"
                )
                con.execute(
                    "insert into raw.load_audit values (?, ?, ?, ?, ?, ?, ?)",
                    [load_id, source, snapshot_date, len(batch), rows_rejected, started,
                     datetime.now(UTC)],
                )
                con.execute("commit")
            except Exception:
                con.execute("rollback")
                raise
        log.info("loaded %d rows for %s %s into %s", len(batch), source, snapshot_date,
                 self.path)
        return len(batch)
