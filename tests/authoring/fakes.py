"""In-memory stand-ins for the authoring service's ports."""

import copy
import json
import threading
from collections import Counter
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime

from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.effects import effects_slice
from homebrew.authoring.domain.entry import (
    DraftHash,
    EntrySource,
    EntrySummary,
    EntryVersion,
    HomebrewEntry,
    PublicEntry,
    Visibility,
)
from homebrew.authoring.domain.errors import StaleDraft, VersionConflict
from homebrew.authoring.infrastructure.postgres_entries import CAST_PREFIX, FACET_KEYS, INT_FACETS, JSON_FACETS
from homebrew.shared.events import DomainEvent, EventBus


class FixedClock:
    def __init__(self, now: datetime) -> None:
        self.current = now

    def now(self) -> datetime:
        return self.current


def at(year: int, month: int, day: int, hour: int = 12, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


class RecordingBus(EventBus):
    """The real bus that also remembers what was published."""

    def __init__(self) -> None:
        super().__init__()
        self.events: list[DomainEvent] = []

    def publish(self, event: DomainEvent) -> None:
        self.events.append(event)
        super().publish(event)

    def of(self, event_type: type) -> list:
        return [event for event in self.events if isinstance(event, event_type)]


class Counting:
    """Wraps a store and counts the calls of its methods by name (`calls`), passing them through: with the
    PostgreSQL stores each call is one query, so this is a list path's query count."""

    def __init__(self, inner: object) -> None:
        self._inner = inner
        self.calls: Counter[str] = Counter()

    def __getattr__(self, name: str):
        attribute = getattr(self._inner, name)
        if not callable(attribute):
            return attribute

        def counted(*args, **kwargs):
            self.calls[name] += 1
            return attribute(*args, **kwargs)

        return counted

    @property
    def total(self) -> int:
        return sum(self.calls.values())


def _picked(category: str, data: dict) -> dict:
    """`PostgresEntryStore`'s facet picks (`FACET_KEYS`) in Python: a `JSON_FACETS` key as its JSON value, any other
    as `->>` gives it (a string as is, another value as its JSON text), an `INT_FACETS` key only as a whole number;
    `prerequisite` whether it is a text `strip()` leaves something of, `casting_time` its first `CAST_PREFIX`
    characters (both computed in `PUBLIC`)."""
    facets: dict = {}
    for facet, path in FACET_KEYS.get(category, {}).items():
        value: object = data
        for key in path.split("."):
            value = value.get(key) if isinstance(value, dict) else None
        if facet == "prerequisite":
            facets[facet] = isinstance(value, str) and bool(value.strip())
            continue
        if value is None:
            continue
        if facet not in JSON_FACETS and not isinstance(value, str):
            value = json.dumps(value, ensure_ascii=False)
        if facet in INT_FACETS:
            if not value.lstrip("-").isdigit():
                continue
            value = int(value)
        facets[facet] = str(value)[:CAST_PREFIX] if facet == "casting_time" else value
    return facets


class InMemoryEntryStore:
    def __init__(self) -> None:
        self.entries: dict[str, HomebrewEntry] = {}
        self.versions: dict[str, list[EntryVersion]] = {}
        #: As the table keeps it: (`draft_hash`, `draft_hash_rev`, `draft_hash_build`).
        self.hashes: dict[str, tuple[str | None, int | None, str | None]] = {}
        #: `entry_sources`: provenance and `imported_at` by entry id.
        self.sources: dict[str, tuple[EntrySource, datetime]] = {}
        #: `name_lock`: one holder at a time (PostgreSQL's advisory lock per category; one for all is stricter).
        self._names = threading.Lock()
        #: The categories whose name lock is held now (for tests to look at).
        self.names_held: list[str] = []

    def hash_of(self, entry_id: str) -> str | None:
        """The stored `draft_hash`, current or not."""
        return self.hashes.get(entry_id, (None, None, None))[0]

    def _keep(self, entry_id: str, draft_hash: DraftHash | None, draft_rev: int) -> None:
        kept = (None, None, None) if draft_hash is None else (draft_hash.value, draft_rev, draft_hash.build)
        self.hashes[entry_id] = kept

    def create(self, entry: HomebrewEntry, draft_hash: DraftHash | None = None) -> None:
        self.entries[entry.id] = copy.deepcopy(entry)
        self.versions[entry.id] = []
        self._keep(entry.id, draft_hash, entry.draft_rev)

    def create_imported(
        self, entry: HomebrewEntry, draft_hash: DraftHash | None, source: EntrySource, imported_at: datetime
    ) -> None:
        if entry.id in self.entries or self.entry_for_source(source.source_key) is not None:
            raise ValueError("duplicate key")  # what the primary key and the UNIQUE source_key refuse
        self.create(entry, draft_hash)
        self.sources[entry.id] = (source, imported_at)

    def entry_for_source(self, source_key: str) -> str | None:
        return next((i for i, (s, _) in self.sources.items() if s.source_key == source_key), None)

    def source_keys_of(self, document_key: str) -> list[str]:
        return sorted(s.source_key for s, _ in self.sources.values() if s.document_key == document_key)

    def source(self, entry_id: str) -> EntrySource | None:
        found = self.sources.get(entry_id)
        return None if found is None else found[0]

    def save_source(self, entry_id: str, source: EntrySource, imported_at: datetime) -> None:
        self.sources[entry_id] = (source, imported_at)

    def origin_source(self, entry_id: str, max_hops: int) -> EntrySource | None:
        entry = self.entries.get(entry_id)
        seen = {entry_id}
        current = None if entry is None else entry.forked_from
        for _ in range(max_hops):
            if current is None or current in seen:
                return None
            if current in self.sources:
                return self.sources[current][0]
            seen.add(current)
            parent = self.entries.get(current)
            current = None if parent is None else parent.forked_from
        return None

    def credits(self, ids: list[str], max_hops: int) -> dict[str, tuple[EntrySource | None, EntrySource | None]]:
        found = {}
        for entry_id in dict.fromkeys(ids):
            credit = (self.source(entry_id), self.origin_source(entry_id, max_hops))
            if credit != (None, None):
                found[entry_id] = credit
        return found

    def get(self, entry_id: str) -> HomebrewEntry | None:
        entry = self.entries.get(entry_id)
        return copy.deepcopy(entry) if entry else None

    def save_draft(self, entry_id: str, draft: Draft, expected_rev: int, draft_hash: DraftHash | None = None) -> int:
        entry = self.entries[entry_id]
        if entry.draft_rev != expected_rev:
            raise StaleDraft(entry_id, expected_rev)
        entry.draft = draft
        entry.draft_rev += 1
        self._keep(entry_id, draft_hash, entry.draft_rev)
        return entry.draft_rev

    def save_draft_without_hash(self, entry_id: str, draft: Draft) -> None:
        """What code that does not know the hash columns does (the previous release, after a rollback)."""
        entry = self.entries[entry_id]
        entry.draft = draft
        entry.draft_rev += 1

    def set_draft_hash(self, entry_id: str, draft_rev: int, draft_hash: DraftHash) -> None:
        if self.entries[entry_id].draft_rev == draft_rev:
            self._keep(entry_id, draft_hash, draft_rev)

    def summaries_by_author(self, sub: str, build: str) -> list[EntrySummary]:
        mine = [e for e in self.entries.values() if e.author_sub == sub and e.archived_at is None]
        ordered = sorted(mine, key=lambda e: (e.created_at is None, e.created_at, e.id))
        return [self._summary(e, build) for e in ordered]

    def summaries(self, ids: list[str], build: str) -> list[EntrySummary]:
        return [self._summary(self.entries[i], build) for i in dict.fromkeys(ids) if i in self.entries]

    def public_entries(self, categories: Collection[str] | None = None) -> list[PublicEntry]:
        found = []
        for entry in self.entries.values():
            if categories is not None and entry.category not in categories:
                continue
            latest = self.version(entry.id, entry.latest_version) if entry.latest_version else None
            if entry.visibility != Visibility.PUBLIC or entry.archived_at is not None or latest is None:
                continue
            facets = _picked(entry.category, latest.compendium.get("data") or {})
            found.append(
                PublicEntry(
                    entry.id,
                    entry.author_sub,
                    entry.category,
                    entry.show_author,
                    entry.latest_version,
                    latest.published_at,
                    latest.compendium["name_uk"],
                    latest.compendium.get("name_en"),
                    facets,
                    source.game_system if (source := self.source(entry.id)) else None,
                )
            )
        return sorted(found, key=lambda p: (-p.published_at.timestamp(), p.id))

    def public_entries_after(self, after: str | None, limit: int) -> list[PublicEntry]:
        return sorted((p for p in self.public_entries() if p.id > (after or "")), key=lambda p: p.id)[:limit]

    def public_entry(self, entry_id: str) -> PublicEntry | None:
        found = next((p for p in self.public_entries() if p.id == entry_id), None)
        if found is None:
            return None
        version = self.version(entry_id, found.latest_version)
        return replace(
            found,
            text_uk=version.compendium.get("text_uk") or "",
            effects_record=effects_slice(version.compendium, version.mechanics),
        )

    def public_names(self, category: str) -> list[tuple[str, str, str | None]]:
        return sorted((p.id, p.name_uk, p.name_en) for p in self.public_entries() if p.category == category)

    @contextmanager
    def name_lock(self, category: str) -> Iterator["InMemoryEntryStore"]:
        """No rollback: checks run before writes. The lock alone, as PostgreSQL's serialises the holders."""
        with self._names:
            self.names_held.append(category)
            try:
                yield self
            finally:
                self.names_held.remove(category)

    def versions_of(self, wanted: list[tuple[str, int]]) -> list[EntryVersion]:
        return [v for entry_id, n in wanted if (v := self.version(entry_id, n)) is not None]

    def _summary(self, entry: HomebrewEntry, build: str) -> EntrySummary:
        latest = self.version(entry.id, entry.latest_version) if entry.latest_version else None
        value, rev, hashed_by = self.hashes.get(entry.id, (None, None, None))
        return EntrySummary(
            id=entry.id,
            author_sub=entry.author_sub,
            category=entry.category,
            visibility=entry.visibility,
            show_author=entry.show_author,
            draft_rev=entry.draft_rev,
            latest_version=entry.latest_version,
            forked_from=entry.forked_from,
            archived_at=entry.archived_at,
            created_at=entry.created_at,
            name_uk=entry.draft.name_uk,
            draft_hash=value if rev == entry.draft_rev and hashed_by == build else None,
            latest_name_uk=None if latest is None else latest.compendium.get("name_uk"),
            latest_hash=None if latest is None else latest.hash,
        )

    def add_version(self, version: EntryVersion) -> None:
        entry = self.entries[version.entry_id]
        if version.n != entry.latest_version + 1:
            raise VersionConflict(version.entry_id, version.n)
        self.versions[version.entry_id].append(version)
        entry.latest_version = version.n

    def latest(self, entry_id: str) -> EntryVersion | None:
        versions = self.versions.get(entry_id) or []
        return versions[-1] if versions else None

    def version(self, entry_id: str, n: int) -> EntryVersion | None:
        return next((v for v in self.versions.get(entry_id, []) if v.n == n), None)

    def set_sharing(self, entry_id: str, visibility: Visibility, show_author: bool) -> None:
        entry = self.entries[entry_id]
        entry.visibility = visibility
        entry.show_author = show_author

    def archive(self, entry_id: str, now: datetime) -> None:
        self.entries[entry_id].archived_at = now

    def by_author(self, sub: str) -> list[HomebrewEntry]:
        """For tests to look at (not a port method)."""
        return [copy.deepcopy(e) for e in self.entries.values() if e.author_sub == sub]

    def count_by_author(self, sub: str) -> int:
        return sum(1 for e in self.entries.values() if e.author_sub == sub and e.archived_at is None)

    def created_since(self, sub: str, since: datetime) -> int:
        return sum(
            1
            for e in self.entries.values()
            if e.author_sub == sub and e.created_at is not None and e.created_at >= since
        )

    def published_since(self, sub: str, since: datetime) -> int:
        return sum(
            1
            for entry_id, versions in self.versions.items()
            if self.entries[entry_id].author_sub == sub
            for version in versions
            if version.published_at >= since
        )

    def reassign(self, from_sub: str, to_sub: str) -> None:
        for entry in self.entries.values():
            if entry.author_sub == from_sub:
                entry.author_sub = to_sub
