"""A tiny data-lake abstraction with two zones.

    raw/      untouched API responses, gzipped JSON (the source of truth; lets you re-run
              any transform without re-scraping)
    curated/  one validated, flattened Parquet file per source per day

Keys use Hive-style partitions so the same layout works on a laptop folder, MinIO or AWS S3,
and can be queried directly by DuckDB, Spark or Athena later.
"""

from __future__ import annotations

import gzip
import json
import re
from abc import ABC, abstractmethod
from datetime import date
from pathlib import Path
from typing import Any


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def raw_key(source: str, snapshot_date: date, term: str, page: int) -> str:
    return (
        f"raw/source={source}/snapshot_date={snapshot_date.isoformat()}/"
        f"term={_slug(term)}/page={page:03d}.json.gz"
    )


def raw_prefix(source: str, snapshot_date: date) -> str:
    return f"raw/source={source}/snapshot_date={snapshot_date.isoformat()}/"


def curated_key(source: str, snapshot_date: date) -> str:
    return f"curated/source={source}/snapshot_date={snapshot_date.isoformat()}/listings.parquet"


class Lake(ABC):
    @abstractmethod
    def put_bytes(self, key: str, data: bytes) -> str: ...

    @abstractmethod
    def get_bytes(self, key: str) -> bytes: ...

    @abstractmethod
    def list_keys(self, prefix: str) -> list[str]: ...

    def put_json_gz(self, key: str, doc: dict[str, Any]) -> str:
        return self.put_bytes(key, gzip.compress(json.dumps(doc).encode("utf-8")))

    def get_json_gz(self, key: str) -> dict[str, Any]:
        return json.loads(gzip.decompress(self.get_bytes(key)))

    def list_dates(self, zone: str, source: str) -> list[date]:
        found = set()
        for key in self.list_keys(f"{zone}/source={source}/"):
            m = re.search(r"snapshot_date=(\d{4}-\d{2}-\d{2})/", key)
            if m:
                found.add(date.fromisoformat(m.group(1)))
        return sorted(found)


class LocalLake(Lake):
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def put_bytes(self, key: str, data: bytes) -> str:
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)  # atomic rename: readers never see half-written files
        return str(path)

    def get_bytes(self, key: str) -> bytes:
        return (self.root / key).read_bytes()

    def list_keys(self, prefix: str) -> list[str]:
        base = self.root / prefix
        if not base.exists():
            return []
        return sorted(
            str(p.relative_to(self.root)).replace("\\", "/")
            for p in base.rglob("*")
            if p.is_file() and not p.name.endswith(".tmp")
        )


class S3Lake(Lake):
    """Works with AWS S3 or MinIO (set PW_S3_ENDPOINT_URL for MinIO)."""

    def __init__(self, bucket: str, endpoint_url: str | None = None) -> None:
        import boto3  # imported lazily so local runs don't need AWS config

        self.bucket = bucket
        self.s3 = boto3.client("s3", endpoint_url=endpoint_url)
        self._ensure_bucket()

    def _ensure_bucket(self) -> None:
        """Create the bucket on first use, so no separate init container is needed."""
        from botocore.exceptions import ClientError

        try:
            self.s3.head_bucket(Bucket=self.bucket)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") not in ("404", "NoSuchBucket"):
                raise
            self.s3.create_bucket(Bucket=self.bucket)

    def put_bytes(self, key: str, data: bytes) -> str:
        self.s3.put_object(Bucket=self.bucket, Key=key, Body=data)
        return f"s3://{self.bucket}/{key}"

    def get_bytes(self, key: str) -> bytes:
        return self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read()

    def list_keys(self, prefix: str) -> list[str]:
        keys: list[str] = []
        paginator = self.s3.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            keys.extend(obj["Key"] for obj in page.get("Contents", []))
        return sorted(keys)


def lake_from_settings(settings) -> Lake:
    if settings.lake_backend == "s3":
        return S3Lake(settings.lake_root, settings.s3_endpoint_url)
    if settings.lake_backend == "local":
        return LocalLake(settings.lake_root)
    raise ValueError(f"Unknown PW_LAKE_BACKEND={settings.lake_backend!r}")
