"""Ports of the authoring context, implemented in `infrastructure`."""

from datetime import datetime
from typing import Protocol

from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import EntryVersion, HomebrewEntry, Visibility


class EntryStore(Protocol):
    def create(self, entry: HomebrewEntry) -> None: ...

    def get(self, entry_id: str) -> HomebrewEntry | None: ...

    def save_draft(self, entry_id: str, draft: Draft, expected_rev: int) -> int:
        """Saves the draft if the stored revision is `expected_rev` and returns the new one, else `StaleDraft`."""
        ...

    def add_version(self, version: EntryVersion) -> None:
        """Stores the version and sets the entry's `latest_version` to it, together; `n` must be the next number."""
        ...

    def latest(self, entry_id: str) -> EntryVersion | None: ...

    def version(self, entry_id: str, n: int) -> EntryVersion | None: ...

    def set_sharing(self, entry_id: str, visibility: Visibility, show_author: bool) -> None: ...

    def archive(self, entry_id: str, now: datetime) -> None: ...

    def by_author(self, sub: str) -> list[HomebrewEntry]: ...

    def count_by_author(self, sub: str) -> int:
        """The author's entries that are not archived (archiving is the user's delete and frees room)."""
        ...

    def created_since(self, sub: str, since: datetime) -> int:
        """Entries the author created at or after `since`, archived ones included (archiving does not undo a
        creation, so create-then-delete cannot get round the daily cap)."""
        ...

    def published_since(self, sub: str, since: datetime) -> int:
        """Versions published by the author's entries at or after `since`."""
        ...

    def latest_numbers(self, ids: list[str]) -> dict[str, int]:
        """Latest version number by entry id (0 when nothing is published); unknown ids are left out."""
        ...

    def reassign(self, from_sub: str, to_sub: str) -> None:
        """Moves every entry of `from_sub` to `to_sub` (merged accounts)."""
        ...
