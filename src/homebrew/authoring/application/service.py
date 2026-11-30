"""The authoring use cases: create, edit, publish, share, archive, fork."""

import json
from dataclasses import dataclass, field
from datetime import datetime, time

from homebrew.authoring.domain.build import CATEGORIES, build_compendium, build_mechanics, normalize_data
from homebrew.authoring.domain.contract import FormatContract, Problem
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import EntryVersion, HomebrewEntry, Visibility, content_hash
from homebrew.authoring.domain.errors import ArchivedEntry, DraftTooLarge, LimitReached, NotFound
from homebrew.authoring.domain.ports import EntryStore
from homebrew.shared.clock import Clock
from homebrew.shared.events import (
    DraftEdited,
    EntryArchived,
    EntryCreated,
    EntryForked,
    EventBus,
    VersionPublished,
    VisibilityChanged,
)
from homebrew.shared.ids import new_entry_id

MAX_ENTRIES_PER_AUTHOR = 200
MAX_PUBLISHES_PER_DAY = 50
MAX_DRAFT_BYTES = 256 * 1024


@dataclass(frozen=True)
class PublishResult:
    """`n` is the entry's latest version after the call (0 when nothing is published)."""

    n: int
    changed: bool
    problems: list[Problem] = field(default_factory=list)


class AuthoringService:
    def __init__(self, store: EntryStore, contract: FormatContract, clock: Clock, bus: EventBus) -> None:
        self._store = store
        self._contract = contract
        self._clock = clock
        self._bus = bus

    def create(self, sub: str, category: str, draft: Draft) -> HomebrewEntry:
        if category not in CATEGORIES:
            raise ValueError(f"Категорія {category!r} не підтримується: лише {', '.join(CATEGORIES)}")
        _check_size(draft)
        self._check_entry_quota(sub)
        entry = HomebrewEntry(id=new_entry_id(), author_sub=sub, category=category, draft=draft)
        self._store.create(entry)
        self._bus.publish(EntryCreated(entry_id=entry.id, author_sub=sub, category=category))
        return entry

    def edit(self, sub: str, entry_id: str, draft: Draft, expected_rev: int) -> int:
        self._own(sub, entry_id)
        _check_size(draft)
        rev = self._store.save_draft(entry_id, draft, expected_rev)
        self._bus.publish(DraftEdited(entry_id=entry_id, draft_rev=rev))
        return rev

    def publish(self, sub: str, entry_id: str) -> PublishResult:
        entry = self._own(sub, entry_id)
        try:
            compendium = build_compendium(entry.id, entry.category, entry.draft)
            mechanics = build_mechanics(entry.id, entry.category, entry.draft)
        except ValueError as error:
            return PublishResult(entry.latest_version, False, [Problem("draft", str(error))])
        compendium["data"] = normalize_data(compendium["data"], self._contract.data_keys(entry.category))
        problems = self._contract.problems(entry.category, compendium, mechanics)
        if problems:
            return PublishResult(entry.latest_version, False, problems)

        digest = content_hash(compendium, mechanics)
        latest = self._store.latest(entry.id)
        if latest is not None and latest.hash == digest:
            return PublishResult(latest.n, False)

        now = self._clock.now()
        if self._store.published_since(sub, _utc_midnight(now)) >= MAX_PUBLISHES_PER_DAY:
            raise LimitReached(f"Не більше {MAX_PUBLISHES_PER_DAY} публікацій на добу")
        n = (latest.n if latest else 0) + 1
        self._store.add_version(EntryVersion(entry.id, n, compendium, mechanics, digest, now))
        self._bus.publish(VersionPublished(entry_id=entry.id, n=n, author_sub=sub))
        return PublishResult(n, True)

    def set_sharing(self, sub: str, entry_id: str, visibility: Visibility, show_author: bool) -> None:
        self._own(sub, entry_id)
        visibility = Visibility(visibility)
        self._store.set_sharing(entry_id, visibility, show_author)
        self._bus.publish(VisibilityChanged(entry_id=entry_id, visibility=visibility.value))

    def archive(self, sub: str, entry_id: str) -> None:
        entry = self._own(sub, entry_id, writable=False)
        if entry.archived_at is not None:
            return  # already archived: nothing to do, nothing to announce
        self._store.archive(entry_id, self._clock.now())
        self._bus.publish(EntryArchived(entry_id=entry_id))

    def fork(self, sub: str, entry_id: str) -> HomebrewEntry:
        """A copy of the author's own entry, from its current draft (a version keeps only the built records, not
        the draft, so the draft is what there is to copy). Sharing settings are copied too."""
        source = self._own(sub, entry_id)
        self._check_entry_quota(sub)
        fork = HomebrewEntry(
            id=new_entry_id(),
            author_sub=sub,
            category=source.category,
            draft=source.draft,
            visibility=source.visibility,
            show_author=source.show_author,
            forked_from=source.id,
        )
        self._store.create(fork)
        self._bus.publish(EntryForked(from_id=source.id, to_id=fork.id))
        return fork

    def reassign(self, from_sub: str, to_sub: str) -> None:
        """Gives the entries of `from_sub` to `to_sub` (an account merged into another)."""
        self._store.reassign(from_sub, to_sub)

    def _own(self, sub: str, entry_id: str, *, writable: bool = True) -> HomebrewEntry:
        entry = self._store.get(entry_id)
        if entry is None:
            raise NotFound(entry_id)
        entry.ensure_author(sub)
        if writable and entry.archived_at is not None:
            raise ArchivedEntry(entry_id)
        return entry

    def _check_entry_quota(self, sub: str) -> None:
        if self._store.count_by_author(sub) >= MAX_ENTRIES_PER_AUTHOR:
            raise LimitReached(f"Не більше {MAX_ENTRIES_PER_AUTHOR} записів на автора")


def _check_size(draft: Draft) -> None:
    size = len(json.dumps(draft.to_json(), ensure_ascii=False).encode())
    if size > MAX_DRAFT_BYTES:
        raise DraftTooLarge(size, MAX_DRAFT_BYTES)


def _utc_midnight(moment: datetime) -> datetime:
    return datetime.combine(moment.date(), time.min, tzinfo=moment.tzinfo)
