"""The catalog use cases: keep the read model in step with authoring, and search it."""

import logging

from homebrew.catalog.domain.catalog import MAX_PAGE, PAGE_SIZE, CatalogPage, CatalogQuery
from homebrew.catalog.domain.errors import SignInRequired
from homebrew.catalog.domain.ports import CatalogStore, PublicEntrySource
from homebrew.shared.events import AccountsMerged, EntryArchived, EventBus, SharingChanged, VersionPublished

logger = logging.getLogger("homebrew.catalog")

__all__ = ["MAX_PAGE", "PAGE_SIZE", "CatalogService", "subscribe"]


class CatalogService:
    def __init__(self, store: CatalogStore, source: PublicEntrySource) -> None:
        self._store = store
        self._source = source

    def refresh(self, entry_id: str) -> None:
        """Re-reads the entry through the source and upserts or deletes its row. Idempotent and order-proof: it
        never uses what an event said, only what the source says now."""
        entry = self._source.entry(entry_id)
        if entry is None:
            self._store.delete(entry_id)
        else:
            self._store.upsert(entry)

    def on_accounts_merged(self, event: AccountsMerged) -> None:
        self._store.reassign(event.from_sub, event.to_sub)

    def rebuild_if_empty(self) -> int:
        """Fills an empty catalog from the source; returns the rows written (0 if it already had rows)."""
        if not self._store.is_empty():
            return 0
        entries = self._source.all()
        for entry in entries:
            self._store.upsert(entry)
        return len(entries)

    def search(self, query: CatalogQuery, *, signed_in: bool) -> CatalogPage:
        if query.page > 1 and not signed_in:
            raise SignInRequired
        return self._store.search(query, PAGE_SIZE)


def subscribe(bus: EventBus, catalog: CatalogService) -> None:
    """Every event that can change a row only says "look again"; the account merge moves the author."""
    bus.subscribe(VersionPublished, lambda event: _refresh(catalog, event.entry_id))
    bus.subscribe(SharingChanged, lambda event: _refresh(catalog, event.entry_id))
    bus.subscribe(EntryArchived, lambda event: _refresh(catalog, event.entry_id))
    bus.subscribe(AccountsMerged, catalog.on_accounts_merged)


def _refresh(catalog: CatalogService, entry_id: str) -> None:
    """A failure is logged and swallowed: it must not fail a publish or a visibility change; the next event for the
    entry (or the rebuild) repairs the row."""
    try:
        catalog.refresh(entry_id)
    except Exception:
        logger.exception("catalog row of %s was not refreshed", entry_id)
