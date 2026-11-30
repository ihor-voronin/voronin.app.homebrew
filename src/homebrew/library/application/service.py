"""The library use cases: save, unsave, list, and follow an account merge."""

from dataclasses import dataclass
from typing import Literal

from homebrew.library.domain.errors import NotSaveable
from homebrew.library.domain.library import EntryView, Library
from homebrew.library.domain.ports import EntryCatalog, LibraryStore
from homebrew.shared.clock import Clock, SystemClock
from homebrew.shared.events import AccountsMerged, EntrySaved, EntryUnsaved, EventBus


@dataclass(frozen=True)
class LibraryItem:
    entry_id: str
    category: str
    name_uk: str
    author_name: str | None
    latest_version: int
    origin: Literal["created", "saved"]
    #: `False` for a saved entry that turned private or was archived: it stays in the list, greyed out.
    available: bool


class LibraryService:
    def __init__(
        self, library: LibraryStore, entries: EntryCatalog, bus: EventBus, clock: Clock | None = None
    ) -> None:
        self._library = library
        self._entries = entries
        self._bus = bus
        self._clock = clock or SystemClock()

    def save(self, sub: str, entry_id: str) -> None:
        """Raises `NotSaveable` for anything but a shared, unarchived, published entry (or one's own: a no-op)."""
        view = self._entries.view(entry_id)
        if view is None:
            raise NotSaveable(entry_id)
        if Library(sub, self._library.saved(sub)).save(view):
            self._library.save(sub, entry_id, self._clock.now())
            self._bus.publish(EntrySaved(sub=sub, entry_id=entry_id))

    def unsave(self, sub: str, entry_id: str) -> None:
        if Library(sub, self._library.saved(sub)).unsave(entry_id):
            self._library.unsave(sub, entry_id)
            self._bus.publish(EntryUnsaved(sub=sub, entry_id=entry_id))

    def items(self, sub: str) -> list[LibraryItem]:
        created = [
            _item(view, "created", available=True)
            for view in self._entries.by_author(sub)
            if view.latest_version >= 1 and not view.archived
        ]
        own = {item.entry_id for item in created}
        saved_ids = [entry_id for entry_id in self._library.saved(sub) if entry_id not in own]
        views = self._entries.views_of(saved_ids) if saved_ids else {}  # one lookup for all of them, not one each
        saved: list[LibraryItem] = []
        for entry_id in saved_ids:
            view = views.get(entry_id)
            if view is None or view.author_sub == sub:
                continue
            saved.append(_item(view, "saved", available=view.shared and not view.archived))
        return created + saved

    def on_accounts_merged(self, event: AccountsMerged) -> None:
        self._library.reassign(event.from_sub, event.to_sub)


def _item(view: EntryView, origin: Literal["created", "saved"], *, available: bool) -> LibraryItem:
    return LibraryItem(
        entry_id=view.entry_id,
        category=view.category,
        name_uk=view.name_uk,
        author_name=view.author_name,
        latest_version=view.latest_version,
        origin=origin,
        available=available,
    )
