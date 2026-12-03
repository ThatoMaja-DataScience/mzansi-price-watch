from __future__ import annotations

import boto3
from botocore.exceptions import ClientError

from price_watch.storage import S3Lake


class FakeS3:
    def __init__(self, exists: bool):
        self.exists = exists
        self.created: list[str] = []

    def head_bucket(self, Bucket):
        if not self.exists:
            raise ClientError({"Error": {"Code": "404"}}, "HeadBucket")

    def create_bucket(self, Bucket):
        self.created.append(Bucket)


def test_creates_missing_bucket(monkeypatch):
    fake = FakeS3(exists=False)
    monkeypatch.setattr(boto3, "client", lambda *a, **k: fake)
    S3Lake("price-watch-lake", "http://minio:9000")
    assert fake.created == ["price-watch-lake"]


def test_leaves_existing_bucket(monkeypatch):
    fake = FakeS3(exists=True)
    monkeypatch.setattr(boto3, "client", lambda *a, **k: fake)
    S3Lake("price-watch-lake", "http://minio:9000")
    assert fake.created == []
