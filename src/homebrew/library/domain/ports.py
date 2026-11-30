"""Ports of the library context: its store (implemented in `infrastructure`) and the catalog it reads through."""

from datetime import datetime
from typing import Protocol

from homebrew.library.domain.library import EntryView


class LibraryStore(Protocol):
    def save(self, sub: str, entry_id: str, now: datetime) -> None:
        """Idempotent: saving twice is one row."""
        ...

    def unsave(self, sub: str, entry_id: str) -> None: ...

    def saved(self, sub: str) -> list[str]:
        """Entry ids the player saved, oldest first."""
        ...

    def reassign(self, from_sub: str, to_sub: str) -> None:
        """Moves the saves of `from_sub` to `to_sub` (merged accounts); a save both had stays one."""
        ...


class EntryCatalog(Protocol):
    """Read access to entries, implemented over authoring's application service."""

    def view(self, entry_id: str) -> EntryView | None: ...

    def views_of(self, ids: list[str]) -> dict[str, EntryView]:
        """The entries with these ids by id, in one lookup; unknown ids are left out."""
        ...

    def by_author(self, sub: str) -> list[EntryView]:
        """The author's own entries that are not archived, unpublished ones included (the library filters)."""
        ...
