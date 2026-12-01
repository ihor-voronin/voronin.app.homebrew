"""Ports of the authoring context, implemented in `infrastructure`."""

from collections.abc import Collection
from contextlib import AbstractContextManager
from datetime import datetime
from typing import Protocol

from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import (
    DraftHash,
    EntrySource,
    EntrySummary,
    EntryVersion,
    HomebrewEntry,
    PublicEntry,
    Visibility,
)


class EntryStore(Protocol):
    def create(self, entry: HomebrewEntry, draft_hash: DraftHash | None = None) -> None:
        """`draft_hash`: the draft's hash and build key, kept for `entry.draft_rev`; `None` when not known."""
        ...

    def create_imported(
        self, entry: HomebrewEntry, draft_hash: DraftHash | None, source: EntrySource, imported_at: datetime
    ) -> None:
        """Stores a new imported entry and its provenance together (one transaction), so an import interrupted
        after this finds the entry by `source.source_key` on the next run and never makes a second one."""
        ...

    def entry_for_source(self, source_key: str) -> str | None:
        """The id of the entry imported from `source_key`, or `None`."""
        ...

    def source_keys_of(self, document_key: str) -> list[str]:
        """The `source_key`s imported from the document, sorted."""
        ...

    def source(self, entry_id: str) -> EntrySource | None:
        """The provenance of an imported entry; `None` for a user's entry or an unknown id."""
        ...

    def save_source(self, entry_id: str, source: EntrySource, imported_at: datetime) -> None:
        """Replaces the provenance of an imported entry (its `source_key` stays the same)."""
        ...

    def origin_source(self, entry_id: str, max_hops: int) -> EntrySource | None:
        """The provenance of the nearest imported ancestor of the entry, following `forked_from` (the entry itself
        not included) at most `max_hops` steps, in one query; `None` when there is none in reach. A cycle in
        `forked_from` (never made by the app) ends the walk instead of looping."""
        ...

    def credits(self, ids: list[str], max_hops: int) -> dict[str, tuple[EntrySource | None, EntrySource | None]]:
        """`(source, based_on)` of the entries among `ids` that have either (`source`, `origin_source`), in one
        connection; entries with neither are left out."""
        ...

    def get(self, entry_id: str) -> HomebrewEntry | None: ...

    def save_draft(self, entry_id: str, draft: Draft, expected_rev: int, draft_hash: DraftHash | None = None) -> int:
        """Saves the draft, and its hash for the new revision, if the stored revision is `expected_rev` and returns
        the new one, else `StaleDraft`."""
        ...

    def set_draft_hash(self, entry_id: str, draft_rev: int, draft_hash: DraftHash) -> None:
        """Stores a hash computed late (none stored, or one for another revision or build): only while the draft is
        still at `draft_rev`, so a hash of an older draft never lands on a newer one."""
        ...

    def summaries_by_author(self, sub: str, build: str) -> list[EntrySummary]:
        """The author's entries that are not archived, oldest first, in one query: no draft or version bodies.
        `draft_hash` is the stored one only if it was computed for the current revision under `build`."""
        ...

    def summaries(self, ids: list[str], build: str) -> list[EntrySummary]:
        """The entries with these ids (archived ones too) in one query, as `summaries_by_author`; unknown ids are
        left out."""
        ...

    def public_entries(self, categories: Collection[str] | None = None) -> list[PublicEntry]:
        """The entries that are public, have a published version and are not archived (of `categories` only, when
        given), newest publication first, in one query: names and facets of the latest version, no bodies."""
        ...

    def public_entries_after(self, after: str | None, limit: int) -> list[PublicEntry]:
        """At most `limit` of those entries, by id, the ids after `after` only (from the first when `None`): a list
        read a page at a time, so the whole list is never in memory at once."""
        ...

    def public_entry(self, entry_id: str) -> PublicEntry | None:
        """One of those, its description (`text_uk`, `""` when the record has none) included, or `None`."""
        ...

    def public_names(self, category: str) -> list[tuple[str, str, str | None]]:
        """`(id, name_uk, name_en)` of the latest version of every entry of `category` that is public, has a
        published version and is not archived, in one query: the names a player sees in the catalog and on dnd."""
        ...

    def name_lock(self, category: str) -> AbstractContextManager["EntryStore"]:
        """One transaction holding the category's name lock (one holder at a time per category), as a store whose
        every call runs in it; it commits when the block ends and rolls back when it raises. Checking the public
        names and making an entry public inside the block cannot race another such block of the category: two
        entries never become public under one name. Calls on this store (not the one yielded) inside the block run
        in transactions of their own, and the events of what it writes go out after the block (once committed)."""
        ...

    def versions_of(self, wanted: list[tuple[str, int]]) -> list[EntryVersion]:
        """The versions `(entry id, n)` in one query; missing ones are left out, in no particular order."""
        ...

    def add_version(self, version: EntryVersion) -> None:
        """Stores the version and sets the entry's `latest_version` to it, together; `n` must be the next number."""
        ...

    def latest(self, entry_id: str) -> EntryVersion | None: ...

    def version(self, entry_id: str, n: int) -> EntryVersion | None: ...

    def set_sharing(self, entry_id: str, visibility: Visibility, show_author: bool) -> None: ...

    def archive(self, entry_id: str, now: datetime) -> None: ...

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

    def reassign(self, from_sub: str, to_sub: str) -> None:
        """Moves every entry of `from_sub` to `to_sub` (merged accounts)."""
        ...
