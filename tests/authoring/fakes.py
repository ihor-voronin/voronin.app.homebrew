"""In-memory stand-ins for the authoring service's ports."""

import copy
from datetime import UTC, datetime

from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import EntryVersion, HomebrewEntry, Visibility
from homebrew.authoring.domain.errors import StaleDraft, VersionConflict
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


class InMemoryEntryStore:
    def __init__(self) -> None:
        self.entries: dict[str, HomebrewEntry] = {}
        self.versions: dict[str, list[EntryVersion]] = {}

    def create(self, entry: HomebrewEntry) -> None:
        self.entries[entry.id] = copy.deepcopy(entry)
        self.versions[entry.id] = []

    def get(self, entry_id: str) -> HomebrewEntry | None:
        entry = self.entries.get(entry_id)
        return copy.deepcopy(entry) if entry else None

    def save_draft(self, entry_id: str, draft: Draft, expected_rev: int) -> int:
        entry = self.entries[entry_id]
        if entry.draft_rev != expected_rev:
            raise StaleDraft(entry_id, expected_rev)
        entry.draft = draft
        entry.draft_rev += 1
        return entry.draft_rev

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

    def latest_numbers(self, ids: list[str]) -> dict[str, int]:
        return {i: self.entries[i].latest_version for i in ids if i in self.entries}

    def reassign(self, from_sub: str, to_sub: str) -> None:
        for entry in self.entries.values():
            if entry.author_sub == from_sub:
                entry.author_sub = to_sub
