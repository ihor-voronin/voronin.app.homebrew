"""The catalog use cases: keep the read model in step with authoring, and search it."""

import logging
import threading
from collections.abc import Callable

from homebrew.catalog.domain.catalog import MAX_PAGE, PAGE_SIZE, CatalogPage, CatalogQuery
from homebrew.catalog.domain.errors import InvalidPage, SignInRequired
from homebrew.catalog.domain.ports import CatalogStore, PublicEntrySource
from homebrew.shared.events import AccountsMerged, EntryArchived, EventBus, SharingChanged, VersionPublished

logger = logging.getLogger("homebrew.catalog")

__all__ = ["MAX_PAGE", "PAGE_SIZE", "CatalogService", "subscribe"]


class CatalogService:
    def __init__(
        self,
        store: CatalogStore,
        source: PublicEntrySource,
        report: Callable[[BaseException], None] | None = None,
    ) -> None:
        """`report`: where an unexpected failure of an event handler goes (Sentry in production)."""
        self._store = store
        self._source = source
        self._report = report or (lambda _: None)
        # Handlers run in the request threadpool: one lock keeps "read the source, then write" atomic, so a stale
        # read can never overwrite a newer delete. (Rows are tiny and writes rare; one lock is enough.)
        self._lock = threading.Lock()

    def refresh(self, entry_id: str) -> None:
        """Re-reads the entry through the source and upserts or deletes its row. Idempotent and order-proof: it
        never uses what an event said, only what the source says now."""
        with self._lock:
            entry = self._source.entry(entry_id)
            if entry is None:
                self._store.delete(entry_id)
            else:
                self._store.upsert(entry)

    def refresh_or_drop(self, entry_id: str) -> None:
        """`refresh` for event handlers, failing closed: if it fails, the row is dropped (a missing row is a lesser
        harm than a listed private one; the next event or the startup reconcile brings it back) and the failure is
        reported. Never raises, so a catalog problem cannot fail a publish or a visibility change."""
        try:
            self.refresh(entry_id)
        except Exception as error:
            logger.exception("catalog row of %s was not refreshed", entry_id)
            try:
                self._store.delete(entry_id)
            except Exception:
                logger.exception("catalog row of %s could not be dropped", entry_id)
            self._report(error)

    def on_accounts_merged(self, event: AccountsMerged) -> None:
        self._store.reassign(event.from_sub, event.to_sub)

    def reconcile(self) -> int:
        """Makes the store equal to the source: upserts every public entry and deletes rows the source no longer
        has. Returns the number of rows written. Run at startup, so any stale row is repaired on the next deploy."""
        with self._lock:
            entries = self._source.all()
            for entry in entries:
                self._store.upsert(entry)
            keep = {entry.entry_id for entry in entries}
            for entry_id in self._store.ids() - keep:
                self._store.delete(entry_id)
            return len(entries)

    def rebuild_if_empty(self) -> int:
        """Fills an empty catalog from the source; returns the rows written (0 if it already had rows)."""
        return self.reconcile() if self._store.is_empty() else 0

    def search(self, query: CatalogQuery, *, signed_in: bool) -> CatalogPage:
        if not 1 <= query.page <= MAX_PAGE:
            raise InvalidPage(query.page)
        if query.page > 1 and not signed_in:
            raise SignInRequired
        return self._store.search(query, PAGE_SIZE)


def subscribe(bus: EventBus, catalog: CatalogService) -> None:
    """Every event that can change a row only says "look again"."""
    bus.subscribe(VersionPublished, lambda event: catalog.refresh_or_drop(event.entry_id))
    bus.subscribe(SharingChanged, lambda event: catalog.refresh_or_drop(event.entry_id))
    bus.subscribe(EntryArchived, lambda event: catalog.refresh_or_drop(event.entry_id))
    # Not swallowed on purpose: a failure aborts the merge before identity deletes the old user, as in the other
    # contexts. Do not turn this into a logged failure.
    bus.subscribe(AccountsMerged, catalog.on_accounts_merged)
