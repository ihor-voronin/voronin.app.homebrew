"""The catalog use cases: keep the read model in step with authoring, and search it."""

import logging
import threading
from collections.abc import Callable

from homebrew.catalog.domain.catalog import KINDS, MAX_PAGE, PAGE_SIZE, CatalogPage, CatalogQuery
from homebrew.catalog.domain.errors import InvalidPage, SignInRequired
from homebrew.catalog.domain.ports import CatalogStore, PublicEntrySource
from homebrew.shared.events import (
    AccountsMerged,
    EntryArchived,
    EntrySaved,
    EntryUnsaved,
    EventBus,
    SharingChanged,
    VersionPublished,
)

logger = logging.getLogger("homebrew.catalog")

__all__ = ["MAX_PAGE", "PAGE_SIZE", "RECONCILE_BATCH", "CatalogService", "subscribe"]

#: Public entries the reconcile reads and writes at a time.
RECONCILE_BATCH = 200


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

    def recount(self, entry_id: str) -> None:
        """The row's number of players holding the entry, counted again from the library. Under the lock: each count
        starts after the one before it was written, so the last one written has seen every save before it."""
        with self._lock:
            self._store.recount(entry_id)

    def on_library_changed(self, event: EntrySaved | EntryUnsaved) -> None:
        """A player saved or unsaved an entry: `recount`, failing quietly (logged and reported), so a catalog
        problem never fails a save; the startup reconcile counts every row again."""
        try:
            self.recount(event.entry_id)
        except Exception as error:
            logger.exception("catalog row of %s was not recounted", event.entry_id)
            self._report(error)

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
        """Rows of `from_sub` go to `to_sub`; then every count again (the library has merged both accounts' saves
        by now, and a save of one's own entry no longer counts)."""
        with self._lock:
            self._store.reassign(event.from_sub, event.to_sub)
            self._store.recount_all()

    def reconcile(self) -> int:
        """Makes the store equal to the source, lean on memory (the app has 160 MB): upserts every public entry a
        batch of `RECONCILE_BATCH` at a time (nothing but the ids kept between batches; the lock taken per batch,
        so events go on meanwhile), deletes rows the source no longer has and counts every row's players again;
        then refreshes, one entry at a time, the rows not read whole (`unread`; the batches carry no descriptions or
        effect facets: the rows from before migrations 0007 and 0008, a version a batch moved, a row an older
        `READ_REVISION` wrote). A refresh that fails is logged
        and reported, and the others go on. Returns the number of public entries. Run at startup, so any stale row
        is repaired on the next deploy. (The Postgres store's writes check the entries table themselves, so a
        batch read before an event cannot undo it.)"""
        keep: set[str] = set()
        for batch in self._source.batches(RECONCILE_BATCH):
            with self._lock:
                for entry in batch:
                    self._store.upsert(entry)
            keep.update(entry.entry_id for entry in batch)
        with self._lock:
            for entry_id in self._store.ids() - keep:
                self._store.delete(entry_id)
            self._store.recount_all()
            missing = self._store.unread()
        for entry_id in sorted(missing):
            try:
                self.refresh(entry_id)
            except Exception as error:
                logger.exception("catalog row of %s was not read whole", entry_id)
                self._report(error)
        return len(keep)

    def rebuild_if_empty(self) -> int:
        """Fills an empty catalog from the source; returns the rows written (0 if it already had rows)."""
        return self.reconcile() if self._store.is_empty() else 0

    def search(self, query: CatalogQuery, *, signed_in: bool) -> CatalogPage:
        if not 1 <= query.page <= MAX_PAGE:
            raise InvalidPage(query.page)
        if query.page > 1 and not signed_in:
            raise SignInRequired
        return self._store.search(query, PAGE_SIZE)

    def kinds(self) -> list[tuple[str, int]]:
        """Each of `KINDS`, in that order, with the number of entries the catalog lists for it alone to a visitor
        without a session: the `total` of that very `search` (same rows, same count), 0 for a kind with none."""
        return [(kind, self.search(CatalogQuery(kind=kind), signed_in=False).total) for kind in KINDS]


def subscribe(bus: EventBus, catalog: CatalogService) -> None:
    """Every event that can change a row only says "look again"."""
    bus.subscribe(VersionPublished, lambda event: catalog.refresh_or_drop(event.entry_id))
    bus.subscribe(SharingChanged, lambda event: catalog.refresh_or_drop(event.entry_id))
    bus.subscribe(EntryArchived, lambda event: catalog.refresh_or_drop(event.entry_id))
    # «Найчастіше додають»: a save or unsave changes one row's number of players (never fails the save).
    bus.subscribe(EntrySaved, catalog.on_library_changed)
    bus.subscribe(EntryUnsaved, catalog.on_library_changed)
    # Not swallowed on purpose: a failure aborts the merge before identity deletes the old user, as in the other
    # contexts. Do not turn this into a logged failure.
    bus.subscribe(AccountsMerged, catalog.on_accounts_merged)
