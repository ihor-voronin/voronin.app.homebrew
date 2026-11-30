"""What the catalog needs from outside: its own store and the source of public entries."""

from datetime import datetime
from typing import Protocol

from homebrew.catalog.domain.catalog import CatalogEntry, CatalogPage, CatalogQuery


class CatalogStore(Protocol):
    def upsert(self, entry: CatalogEntry) -> None: ...

    def delete(self, entry_id: str) -> None: ...

    def reassign(self, from_sub: str, to_sub: str) -> None:
        """Gives the rows of `from_sub` to `to_sub` (an account merged into another)."""
        ...

    def is_empty(self) -> bool: ...

    def search(self, query: CatalogQuery, page_size: int) -> CatalogPage: ...

    def sitemap(self, offset: int, limit: int) -> list[tuple[str, datetime]]:
        """`(entry id, published at)`, newest first, a window of `limit` rows from `offset`."""
        ...


class PublicEntrySource(Protocol):
    """The truth about what is public: authoring, seen through an adapter."""

    def entry(self, entry_id: str) -> CatalogEntry | None:
        """The row for one entry; `None` if it is not public, unpublished, archived or unknown."""
        ...

    def all(self) -> list[CatalogEntry]: ...
