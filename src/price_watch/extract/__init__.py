"""Source connectors. Each connector yields RawPage objects; adding a new retailer
(e.g. Bash) means writing one class with the same `search_pages` interface."""

from price_watch.extract.base import RawPage, Source
from price_watch.extract.takealot import TakealotClient

__all__ = ["RawPage", "Source", "TakealotClient"]
