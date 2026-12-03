"""Common types shared by all source connectors."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol


@dataclass(frozen=True)
class RawPage:
    """One API response, kept exactly as received plus metadata about the request."""

    source: str
    term: str
    page: int
    fetched_at: datetime
    request_params: dict[str, Any]
    api_version: str
    payload: dict[str, Any] = field(repr=False)

    def envelope(self) -> dict[str, Any]:
        """The JSON document written to the raw zone of the lake."""
        return {
            "_meta": {
                "source": self.source,
                "term": self.term,
                "page": self.page,
                "fetched_at": self.fetched_at.isoformat(),
                "request_params": self.request_params,
                "api_version": self.api_version,
            },
            "payload": self.payload,
        }


class Source(Protocol):
    name: str

    def search_pages(self, term: str, max_pages: int) -> Iterator[RawPage]: ...
