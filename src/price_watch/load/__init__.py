from price_watch.load.duckdb_loader import DuckDBLoader
from price_watch.load.postgres import PostgresLoader


def loader_from_settings(settings):
    """Pick the warehouse: DuckDB (default, no server) or Postgres (Docker setup)."""
    if settings.warehouse == "duckdb":
        return DuckDBLoader(settings.duckdb_path)
    if settings.warehouse == "postgres":
        return PostgresLoader(settings.pg_dsn)
    raise ValueError(f"Unknown PW_WAREHOUSE={settings.warehouse!r}")


__all__ = ["DuckDBLoader", "PostgresLoader", "loader_from_settings"]
