"""Runtime configuration, read from environment variables (12-factor style)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class SearchTerm:
    term: str
    category: str


@dataclass(frozen=True)
class Settings:
    # Data lake: "local" writes to a folder, "s3" writes to any S3-compatible store (MinIO, AWS).
    lake_backend: str
    lake_root: str
    s3_endpoint_url: str | None
    # Warehouse: "duckdb" (default, a single file) or "postgres" (the Docker setup)
    warehouse: str
    duckdb_path: str
    pg_dsn: str
    # Polite scraping
    request_delay_s: float
    request_timeout_s: float
    user_agent: str
    search_terms_file: Path

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            lake_backend=os.getenv("PW_LAKE_BACKEND", "local"),
            lake_root=os.getenv("PW_LAKE_ROOT", str(PROJECT_ROOT / "data" / "lake")),
            s3_endpoint_url=os.getenv("PW_S3_ENDPOINT_URL") or None,
            warehouse=os.getenv("PW_WAREHOUSE", "duckdb"),
            duckdb_path=os.getenv("PW_DUCKDB_PATH",
                                  str(PROJECT_ROOT / "data" / "warehouse.duckdb")),
            pg_dsn=os.getenv(
                "PW_PG_DSN", "postgresql://warehouse:warehouse@localhost:5432/warehouse"
            ),
            request_delay_s=float(os.getenv("PW_REQUEST_DELAY_S", "1.5")),
            request_timeout_s=float(os.getenv("PW_REQUEST_TIMEOUT_S", "20")),
            user_agent=os.getenv(
                "PW_USER_AGENT",
                "MzansiPriceWatch/0.1 (personal portfolio project; low-volume daily run)",
            ),
            search_terms_file=Path(
                os.getenv("PW_SEARCH_TERMS_FILE", str(PROJECT_ROOT / "config" / "search_terms.yml"))
            ),
        )


def load_search_terms(path: Path) -> tuple[list[SearchTerm], int]:
    """Return the configured search terms and the max pages to fetch per term."""
    with open(path, encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    terms = [SearchTerm(term=t["term"], category=t["category"]) for t in cfg["terms"]]
    if len({t.term for t in terms}) != len(terms):
        raise ValueError(f"Duplicate search terms in {path}")
    return terms, int(cfg.get("max_pages_per_term", 3))
