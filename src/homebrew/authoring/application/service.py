"""The authoring use cases: create, edit, publish, share, archive, fork."""

import json
import logging
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, time

from homebrew.authoring.application.build_key import build_key
from homebrew.authoring.domain.build import CATEGORIES, ENTRY_ID, build_compendium, build_mechanics, normalize_data
from homebrew.authoring.domain.completeness import completeness_problems
from homebrew.authoring.domain.contract import FormatContract, Problem
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import (
    NO_BUILD,
    DraftHash,
    EntrySummary,
    EntryVersion,
    HomebrewEntry,
    Visibility,
    content_hash,
)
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

logger = logging.getLogger("homebrew.authoring")

MAX_ENTRIES_PER_AUTHOR = 200
MAX_ENTRIES_CREATED_PER_DAY = 50  # archived entries count too: create-then-delete cannot grow the database unbounded
MAX_PUBLISHES_PER_DAY = 50
MAX_DRAFT_BYTES = 256 * 1024
#: Version bodies one query of `published_versions` loads: each can be ~0.5 MB (a 256 KB draft's text is both
#: `text_uk` and `text_en`), so a whole library is never in memory at once, and a few streams at a time still fit.
VERSIONS_PER_QUERY = 4


@dataclass(frozen=True)
class MineRow:
    """One of the author's entries for the list: `state` is `unpublished` (no version), `published` (the draft builds
    exactly the latest version) or `changed` (it differs from it, or no longer builds)."""

    entry: EntrySummary
    state: str


@dataclass(frozen=True)
class PublishResult:
    """`n` is the entry's latest version after the call (0 when nothing is published)."""

    n: int
    changed: bool
    problems: list[Problem] = field(default_factory=list)


@dataclass(frozen=True)
class EntryRecord:
    """An entry with its latest published version (`None` when nothing is published), for other contexts to read."""

    entry: HomebrewEntry
    latest: EntryVersion | None


class AuthoringService:
    def __init__(
        self, store: EntryStore, contract: FormatContract, clock: Clock, bus: EventBus, *, build: str | None = None
    ) -> None:
        """`build`: the build key stored hashes must carry to count (`build_key`); computed once here by default."""
        self._store = store
        self._contract = contract
        self._clock = clock
        self._bus = bus
        self._build_key = build if build is not None else build_key(contract)

    def create(self, sub: str, category: str, draft: Draft) -> HomebrewEntry:
        if category not in CATEGORIES:
            raise ValueError(f"Категорія {category!r} не підтримується: лише {', '.join(CATEGORIES)}")
        _check_size(draft)
        now = self._check_entry_quota(sub)
        entry = HomebrewEntry(id=new_entry_id(), author_sub=sub, category=category, draft=draft, created_at=now)
        self._store.create(entry, self._draft_hash(entry))
        self._bus.publish(EntryCreated(entry_id=entry.id, author_sub=sub, category=category))
        return entry

    def edit(self, sub: str, entry_id: str, draft: Draft, expected_rev: int) -> int:
        entry = self._own(sub, entry_id)
        _check_size(draft)
        rev = self._store.save_draft(entry_id, draft, expected_rev, self._draft_hash(replace(entry, draft=draft)))
        self._bus.publish(DraftEdited(entry_id=entry_id, draft_rev=rev))
        return rev

    def publish(self, sub: str, entry_id: str) -> PublishResult:
        entry = self._own(sub, entry_id)
        built = self._build(entry)
        if isinstance(built, list):
            return PublishResult(entry.latest_version, False, built)
        compendium, mechanics = built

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
        now = self._check_entry_quota(sub)
        fork = HomebrewEntry(
            id=new_entry_id(),
            author_sub=sub,
            category=source.category,
            draft=source.draft,
            visibility=source.visibility,
            show_author=source.show_author,
            forked_from=source.id,
            created_at=now,
        )
        self._store.create(fork, self._draft_hash(fork))  # the fork's own id is in what it builds
        self._bus.publish(EntryForked(from_id=source.id, to_id=fork.id))
        return fork

    def draft_of(self, sub: str, entry_id: str) -> HomebrewEntry:
        """The author's own entry with its draft (`NotAuthor` for anyone else; `ArchivedEntry` once archived)."""
        return self._own(sub, entry_id)

    def readable(self, sub: str | None, entry_id: str) -> HomebrewEntry:
        """The entry for someone who opens its page: a `link` entry (anyone) or one's own. A private entry of
        another is `NotFound`, the same as an unknown id; an archived one is `ArchivedEntry`."""
        entry = self._visible(sub, entry_id)
        if entry.archived_at is not None:
            raise ArchivedEntry(entry_id)
        return entry

    def published_version(self, sub: str | None, entry_id: str, n: int) -> tuple[HomebrewEntry, EntryVersion]:
        """Version `n`: of a `link` entry for anyone, archived ones included (a character may have taken it),
        of a private one for its author only; else `NotFound`."""
        entry = self._visible(sub, entry_id)
        version = self._store.version(entry_id, n)
        if version is None:
            raise NotFound(f"{entry_id}@{n}")
        return entry, version

    def latest_numbers(self, sub: str, ids: Iterable[str]) -> dict[str, int]:
        """The latest version number of each entry `sub` may read, as `published_version` allows: its own, or a
        `link` one (archived ones too). Private entries of others, unknown or malformed ids and entries with
        nothing published are left out, so the answer reveals nothing about them."""
        numbers: dict[str, int] = {}
        for summary in self.summaries(ids):  # one query; the same access rule as `published_version`
            if _may_read(sub, summary.author_sub, summary.visibility) and summary.latest_version >= 1:
                numbers[summary.id] = summary.latest_version
        return numbers

    def published_versions(
        self, sub: str | None, wanted: Iterable[tuple[str, int]]
    ) -> Iterator[tuple[EntrySummary, EntryVersion]]:
        """The versions `(entry id, n)` as `published_version` allows them, in the order asked, without the ones
        that may not be read or do not exist. Who may read what is settled by one query before this returns; the
        bodies are then loaded `VERSIONS_PER_QUERY` at a time as the iterator is consumed, so a whole library is
        never in memory at once."""
        pairs = list(dict.fromkeys(wanted))
        readable = {
            summary.id: summary
            for summary in self.summaries(entry_id for entry_id, _ in pairs)
            if _may_read(sub, summary.author_sub, summary.visibility)
        }
        return self._versions(readable, [(entry_id, n) for entry_id, n in pairs if entry_id in readable])

    def _versions(
        self, readable: dict[str, EntrySummary], allowed: list[tuple[str, int]]
    ) -> Iterator[tuple[EntrySummary, EntryVersion]]:
        for start in range(0, len(allowed), VERSIONS_PER_QUERY):
            chunk = allowed[start : start + VERSIONS_PER_QUERY]
            loaded = {(version.entry_id, version.n): version for version in self._store.versions_of(chunk)}
            for key in chunk:
                version = loaded.pop(key, None)
                if version is not None:
                    yield readable[key[0]], version

    def mine(self, sub: str) -> list[MineRow]:
        """The author's live entries with their states, from summaries: one query, no draft is loaded (except once
        per published entry whose stored hash does not count, see `_backfill`)."""
        summaries = self._store.summaries_by_author(sub, self._build_key)
        return [MineRow(summary, self._state(summary)) for summary in summaries]

    def summaries_of(self, sub: str) -> list[EntrySummary]:
        """The author's entries that are not archived, oldest first, without drafts or version bodies (one query).
        For other contexts' read models: the caller decides what to reveal."""
        return self._store.summaries_by_author(sub, self._build_key)

    def summaries(self, ids: Iterable[str]) -> list[EntrySummary]:
        """The entries with these ids whatever their visibility or archived state, in the order asked, without
        drafts or version bodies (one query); unknown and malformed ids are left out. For other contexts' read
        models: the caller decides what to reveal."""
        wanted = [entry_id for entry_id in dict.fromkeys(ids) if ENTRY_ID.fullmatch(entry_id)]
        if not wanted:
            return []
        found = {summary.id: summary for summary in self._store.summaries(wanted, self._build_key)}
        return [found[entry_id] for entry_id in wanted if entry_id in found]

    def record(self, entry_id: str) -> EntryRecord | None:
        """The entry whatever its visibility or archived state, with its latest version; `None` for an unknown id.
        For other contexts' read models: the caller decides what to reveal."""
        entry = self._store.get(entry_id)
        return None if entry is None else self._record(entry)

    def _record(self, entry: HomebrewEntry) -> EntryRecord:
        return EntryRecord(entry, self._store.latest(entry.id) if entry.latest_version else None)

    def is_link(self, entry_id: str) -> bool:
        """Whether the entry exists and is shared by link (so its existence is no secret)."""
        entry = self._store.get(entry_id)
        return entry is not None and entry.visibility is Visibility.LINK

    def reassign(self, from_sub: str, to_sub: str) -> None:
        """Gives the entries of `from_sub` to `to_sub` (an account merged into another)."""
        self._store.reassign(from_sub, to_sub)

    def _visible(self, sub: str | None, entry_id: str) -> HomebrewEntry:
        entry = self._store.get(entry_id)
        if entry is None or not _may_read(sub, entry.author_sub, entry.visibility):
            raise NotFound(entry_id)
        return entry

    def _build(self, entry: HomebrewEntry) -> tuple[dict, dict | None] | list[Problem]:
        """Both records of the draft, or what stops them."""
        try:
            compendium = build_compendium(entry.id, entry.category, entry.draft)
            mechanics = build_mechanics(entry.id, entry.category, entry.draft)
        except ValueError as error:
            return [Problem("draft", str(error))]
        compendium["data"] = normalize_data(compendium["data"], self._contract.data_keys(entry.category))
        problems = completeness_problems(entry.category, entry.draft)
        named = {problem.path for problem in problems}  # the contract would only say the same again
        problems += [
            problem
            for problem in self._contract.problems(entry.category, compendium, mechanics)
            if problem.path not in named
        ]
        return problems if problems else (compendium, mechanics)

    def _draft_hash(self, entry: HomebrewEntry) -> DraftHash | None:
        """What `publish` would hash now (`content_hash` of both built records), or `NO_BUILD` when the draft does not
        build, with this release's build key. Stored with every draft write, so the lists compare it with the latest
        version's hash without loading or building any draft; it stops counting once the draft is saved without it
        or another build runs (see `0002_entries_draft_hash.sql`). `None` (not known) if the builder fails in a way
        it should not: saving a draft never depends on it."""
        try:
            built = self._build(entry)
        except Exception:
            logger.exception("Could not hash the draft of %s", entry.id)
            return None
        return DraftHash(NO_BUILD if isinstance(built, list) else content_hash(*built), self._build_key)

    def _state(self, summary: EntrySummary) -> str:
        """Compared by content hash: the published hash is stored with the version, and the draft's is the hash of
        what publishing it now would build, stored with the draft, so no flag has to be kept in step with every
        edit (and an edit that is undone reads `published` again). A draft that does not build is `changed`."""
        if summary.latest_hash is None:
            return "unpublished"
        draft_hash = summary.draft_hash if summary.draft_hash is not None else self._backfill(summary)
        return "published" if draft_hash == summary.latest_hash else "changed"

    def _backfill(self, summary: EntrySummary) -> str | None:
        """The hash of a draft whose stored one does not count (none stored, saved without it, or another build):
        computed from that one draft and stored for the revision read, so the entry converges to the one-query path.
        The write is guarded by that revision, so an edit in between is never overwritten with an older hash."""
        entry = self._store.get(summary.id)
        if entry is None:
            return None
        digest = self._draft_hash(entry)
        if digest is None:
            return None  # the builder failed (logged): `changed`, and tried again next time
        self._store.set_draft_hash(entry.id, entry.draft_rev, digest)
        return digest.value

    def _own(self, sub: str, entry_id: str, *, writable: bool = True) -> HomebrewEntry:
        entry = self._store.get(entry_id)
        if entry is None:
            raise NotFound(entry_id)
        entry.ensure_author(sub)
        if writable and entry.archived_at is not None:
            raise ArchivedEntry(entry_id)
        return entry

    def _check_entry_quota(self, sub: str) -> datetime:
        """Both caps on new entries (create and fork): the total of live ones and the new ones of this UTC day.
        Returns the moment to stamp the new entry with."""
        if self._store.count_by_author(sub) >= MAX_ENTRIES_PER_AUTHOR:
            raise LimitReached(f"Не більше {MAX_ENTRIES_PER_AUTHOR} записів на автора")
        now = self._clock.now()
        if self._store.created_since(sub, _utc_midnight(now)) >= MAX_ENTRIES_CREATED_PER_DAY:
            raise LimitReached(f"Не більше {MAX_ENTRIES_CREATED_PER_DAY} нових записів на добу")
        return now


def _may_read(sub: str | None, author_sub: str, visibility: Visibility) -> bool:
    """Who may read an entry's versions: anyone a `link` entry, only its author a private one."""
    return visibility is not Visibility.PRIVATE or author_sub == sub


def _check_size(draft: Draft) -> None:
    size = len(json.dumps(draft.to_json(), ensure_ascii=False).encode())
    if size > MAX_DRAFT_BYTES:
        raise DraftTooLarge(size, MAX_DRAFT_BYTES)


def _utc_midnight(moment: datetime) -> datetime:
    moment = moment.astimezone(UTC)
    return datetime.combine(moment.date(), time.min, tzinfo=UTC)
