"""The authoring use cases: create, edit, publish, share, archive, fork, and the import of open materials."""

import json
import logging
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, time

from homebrew.authoring.application.build_key import build_key
from homebrew.authoring.domain.build import CATEGORIES, ENTRY_ID, ParentSpecies, build_records, dnd_parent
from homebrew.authoring.domain.completeness import HOMEBREW_SPECIES
from homebrew.authoring.domain.contract import FormatContract, Problem
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import (
    NO_BUILD,
    DraftHash,
    EntrySource,
    EntrySummary,
    EntryVersion,
    HomebrewEntry,
    PublicEntry,
    Visibility,
    content_hash,
    source_entry_id,
)
from homebrew.authoring.domain.errors import (
    ArchivedEntry,
    DraftTooLarge,
    ImportRejected,
    LimitReached,
    NotAuthor,
    NotFound,
)
from homebrew.authoring.domain.ports import EntryStore
from homebrew.shared.clock import Clock
from homebrew.shared.events import (
    DraftEdited,
    EntryArchived,
    EntryCreated,
    EntryForked,
    EntrySourceChanged,
    EventBus,
    SharingChanged,
    VersionPublished,
)
from homebrew.shared.ids import new_entry_id
from homebrew.shared.system_authors import OPEN_MATERIALS_SUB, is_system

logger = logging.getLogger("homebrew.authoring")

MAX_ENTRIES_PER_AUTHOR = 200
MAX_ENTRIES_CREATED_PER_DAY = 50  # archived entries count too: create-then-delete cannot grow the database unbounded
MAX_PUBLISHES_PER_DAY = 50
MAX_DRAFT_BYTES = 256 * 1024
#: Version bodies one query of `published_versions` loads: each can be ~0.5 MB (a 256 KB draft's text is both
#: `text_uk` and `text_en`), so a whole library is never in memory at once, and a few streams at a time still fit.
VERSIONS_PER_QUERY = 4
#: Candidate ids an import tries for a new entry (`source_entry_id` with attempts 0, 1, ...) before giving up: with
#: 50-bit ids even the second is all but never needed.
MAX_ID_ATTEMPTS = 16
#: How far `based_on` follows `forked_from` looking for an open material: forks of forks of forks are rare, and
#: the walk is one query either way.
MAX_FORK_HOPS = 20
#: The problem code of a subclass spell ref to a homebrew spell that is not a published, public, live spell.
SPELL_UNAVAILABLE = "subclass-spell-unavailable"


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
class ImportResult:
    """What an import did to one open material: `created`, `updated` (its draft, a new version, its sharing or its
    provenance changed) or `unchanged`; `n` is the entry's latest version after it."""

    status: str
    entry_id: str
    n: int


@dataclass(frozen=True)
class Credit:
    """What an entry must credit: `source` of an open material, `based_on` of a fork of one."""

    source: EntrySource | None
    based_on: EntrySource | None


@dataclass(frozen=True)
class _ImportRequest:
    """One `import_entry` call's input, as its steps share it."""

    source: EntrySource
    category: str
    draft: Draft
    now: datetime
    dry_run: bool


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
        unavailable = self._unavailable_spells(entry)
        if unavailable:
            return PublishResult(entry.latest_version, False, unavailable)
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
        self._bus.publish(SharingChanged(entry_id=entry_id, visibility=visibility.value, show_author=show_author))

    def archive(self, sub: str, entry_id: str) -> None:
        entry = self._own(sub, entry_id, writable=False)
        if entry.archived_at is not None:
            return  # already archived: nothing to do, nothing to announce
        self._store.archive(entry_id, self._clock.now())
        self._bus.publish(EntryArchived(entry_id=entry_id))

    def fork(self, sub: str, entry_id: str) -> HomebrewEntry:
        """A copy of the author's own entry, from its current draft (a version keeps only the built records, not
        the draft, so the draft is what there is to copy). Sharing settings are copied too.

        An open material (a shared entry of a system author) can be forked by anyone: after a completed import its
        draft is what it published (`import_entry` never stores a draft that does not build, and publishes every one
        it stores), and in any case it is open-licensed text. The copy is the user's own and private, and keeps the
        credit: `based_on` finds the open material through `forked_from`, and the entry page and the card show it.
        Other users' entries stay unforkable: their drafts may hold unpublished changes."""
        source = self._forkable(sub, entry_id)
        own = source.author_sub == sub
        now = self._check_entry_quota(sub)
        fork = HomebrewEntry(
            id=new_entry_id(),
            author_sub=sub,
            category=source.category,
            draft=source.draft,
            visibility=source.visibility if own else Visibility.PRIVATE,
            show_author=source.show_author if own else True,
            forked_from=source.id,
            created_at=now,
        )
        self._store.create(fork, self._draft_hash(fork))  # the fork's own id is in what it builds
        self._bus.publish(EntryForked(from_id=source.id, to_id=fork.id))
        return fork

    def import_entry(
        self, source: EntrySource, category: str, draft: Draft, *, now: datetime | None = None, dry_run: bool = False
    ) -> ImportResult:
        """Creates or updates the open material `source.source_key` (the import command only; no HTTP route calls
        it). The entry's id is `source_entry_id` (the next attempt while the id is another entry's), its author the
        system author `OPEN_MATERIALS_SUB`, and it is public with the author shown. The draft is saved when it
        differs, and published when what it builds differs from the latest version; the provenance is stored with
        it. No quota applies. The usual events go out, so the catalog and the cards follow.

        A draft that does not build, or a category other than the stored entry's, is `ImportRejected` with nothing
        written; a re-run with the same input writes nothing and is `unchanged`. `now` stamps what is written
        (default: the clock). `dry_run` checks the same and answers what would happen, writing nothing."""
        if category not in CATEGORIES:
            raise ValueError(f"Категорія {category!r} не підтримується: лише {', '.join(CATEGORIES)}")
        _check_size(draft)
        now = now if now is not None else self._clock.now()
        entry_id = self._store.entry_for_source(source.source_key)
        request = _ImportRequest(source, category, draft, now, dry_run)
        if entry_id is None:
            return self._import_new(request)
        return self._import_existing(entry_id, request)

    def withdraw_imported(self, source_key: str, *, now: datetime | None = None, dry_run: bool = False) -> str:
        """Takes an open material off the site (a takedown request): archives it, as a user's delete does, and
        announces it (`EntryArchived`), so its catalog row and stored cards go and its page answers 410. Its
        provenance stays, so the forks users made keep their credit (`based_on`), and a later import of the same
        record is refused (`ArchivedEntry`): a withdrawal sticks. The import command only (no HTTP route).

        Returns `withdrawn`, `unchanged` (already withdrawn) or `unknown` (never imported); `dry_run` writes
        nothing."""
        entry_id = self._store.entry_for_source(source_key)
        entry = None if entry_id is None else self._store.get(entry_id)
        if entry is None:
            return "unknown"
        if not is_system(entry.author_sub):
            raise NotAuthor(entry.id)  # never: an imported entry is always the system author's
        if entry.archived_at is not None:
            return "unchanged"
        if not dry_run:
            self._store.archive(entry.id, now if now is not None else self._clock.now())
            self._bus.publish(EntryArchived(entry_id=entry.id))
        return "withdrawn"

    def imported_from(self, document_key: str) -> list[str]:
        """The `source_key`s of every record imported from the document (withdrawn ones too), sorted."""
        return self._store.source_keys_of(document_key)

    def source_of(self, entry_id: str) -> EntrySource | None:
        """The provenance of an imported entry; `None` for a user's entry or an unknown id. For the entry page: the
        caller has already decided the entry may be read."""
        if not ENTRY_ID.fullmatch(entry_id):
            return None
        return self._store.source(entry_id)

    def based_on(self, entry_id: str) -> EntrySource | None:
        """The provenance of the open material the entry was forked from, directly or through forks of forks (the
        nearest one, `MAX_FORK_HOPS` at most); `None` for an entry that is no such fork, an open material itself
        included (that is `source_of`). OGL 1.0a and CC-BY-4.0 allow derivatives with credit: this is the credit."""
        if not ENTRY_ID.fullmatch(entry_id):
            return None
        return self._store.origin_source(entry_id, MAX_FORK_HOPS)

    def credits(self, ids: Iterable[str]) -> dict[str, Credit]:
        """`source_of` and `based_on` of many entries in one go (one connection), for the entries that have either;
        the others (users' own entries) are left out. For other contexts' read models: the caller decides what to
        reveal."""
        wanted = [entry_id for entry_id in dict.fromkeys(ids) if ENTRY_ID.fullmatch(entry_id)]
        if not wanted:
            return {}
        return {
            entry_id: Credit(source, based_on)
            for entry_id, (source, based_on) in self._store.credits(wanted, MAX_FORK_HOPS).items()
        }

    def _import_new(self, request: _ImportRequest) -> ImportResult:
        source, category, draft, now = request.source, request.category, request.draft, request.now
        entry = HomebrewEntry(
            id=self._free_source_id(source.source_key),
            author_sub=OPEN_MATERIALS_SUB,
            category=category,
            draft=draft,
            visibility=Visibility.PUBLIC,
            show_author=True,
            created_at=now,
        )
        compendium, mechanics = self._build_import(source, entry)
        if request.dry_run:
            return ImportResult("created", entry.id, 1)
        digest = content_hash(compendium, mechanics)
        self._store.create_imported(entry, DraftHash(digest, self._build_key), source, now)
        self._bus.publish(EntryCreated(entry_id=entry.id, author_sub=entry.author_sub, category=category))
        self._store.add_version(EntryVersion(entry.id, 1, compendium, mechanics, digest, now))
        self._bus.publish(VersionPublished(entry_id=entry.id, n=1, author_sub=entry.author_sub))
        return ImportResult("created", entry.id, 1)

    def _import_existing(self, entry_id: str, request: _ImportRequest) -> ImportResult:
        source, category, draft, now = request.source, request.category, request.draft, request.now
        entry = self._store.get(entry_id)
        if entry is None:  # the provenance references the entry: only a broken database gets here
            raise NotFound(entry_id)
        if not is_system(entry.author_sub):
            raise NotAuthor(entry_id)  # never: no route gives a system entry away, identity never merges one
        if entry.archived_at is not None:
            raise ArchivedEntry(entry_id)
        if entry.category != category:
            message = f"Запис {entry_id} має категорію {entry.category}, а не {category}"
            raise ImportRejected(source.source_key, [Problem("category", message)])
        compendium, mechanics = self._build_import(source, replace(entry, draft=draft))
        digest = content_hash(compendium, mechanics)
        latest = self._store.latest(entry_id)
        n = latest.n if latest is not None else 0
        draft_changed = entry.draft.to_json() != draft.to_json()
        sharing_changed = entry.visibility is not Visibility.PUBLIC or not entry.show_author
        source_changed = self._store.source(entry_id) != source
        publish = latest is None or latest.hash != digest
        if not (draft_changed or sharing_changed or source_changed or publish):
            return ImportResult("unchanged", entry_id, n)
        if request.dry_run:
            return ImportResult("updated", entry_id, n + 1 if publish else n)

        if draft_changed:
            rev = self._store.save_draft(entry_id, draft, entry.draft_rev, DraftHash(digest, self._build_key))
            self._bus.publish(DraftEdited(entry_id=entry_id, draft_rev=rev))
        if sharing_changed:
            self._store.set_sharing(entry_id, Visibility.PUBLIC, True)
            self._bus.publish(SharingChanged(entry_id=entry_id, visibility=Visibility.PUBLIC.value, show_author=True))
        # The provenance (and `imported_at`, the last import that changed the entry) before the version: the card
        # drawn for a new version credits the new source, and older cards are dropped when it changed. The event
        # follows the write, so a card drawn on a request in between is dropped too. Accepted gap: a run killed
        # between the two leaves the old cards of a provenance-only change (a re-run sees no change); `cards.forget`
        # of the entry, or its next version, redraws them.
        self._store.save_source(entry_id, source, now)
        if source_changed:
            self._bus.publish(EntrySourceChanged(entry_id=entry_id))
        if publish:
            n += 1
            self._store.add_version(EntryVersion(entry_id, n, compendium, mechanics, digest, now))
            self._bus.publish(VersionPublished(entry_id=entry_id, n=n, author_sub=entry.author_sub))
        return ImportResult("updated", entry_id, n)

    def _build_import(self, source: EntrySource, entry: HomebrewEntry) -> tuple[dict, dict | None]:
        built = self._build(entry)
        if isinstance(built, list):
            raise ImportRejected(source.source_key, built)
        unavailable = self._unavailable_spells(entry)
        if unavailable:
            raise ImportRejected(source.source_key, unavailable)
        return built

    def _unavailable_spells(self, entry: HomebrewEntry) -> list[Problem]:
        """The homebrew spells a subclass's `subclass_spells` names that dnd could not fetch: each must be a published,
        public, not archived spell (dnd reads it with the record endpoint, which serves public entries only). Checked
        when publishing, not in the draft hash: it depends on other entries, which change without this one."""
        spells = entry.draft.data.get("subclass_spells") if entry.category == "subclass" else None
        by_level = spells.get("by_level") if isinstance(spells, dict) else None
        if not isinstance(by_level, dict):
            return []
        found = []
        for level, refs in by_level.items():
            for ref in refs if isinstance(refs, list) else ():
                spell_id = ref.get("homebrew") if isinstance(ref, dict) else None
                if not isinstance(spell_id, str):
                    continue
                public = self.public_entry(spell_id)
                if public is not None and public.category != "spell":
                    message = f"Запис {spell_id} — не закляття: оберіть закляття"
                elif public is None:
                    message = (
                        f"Закляття {spell_id} не опубліковане для всіх: лист персонажа не зможе його взяти. "
                        "Опублікуйте його й відкрийте всім або оберіть інше"
                    )
                else:
                    continue
                found.append(Problem(f"data.subclass_spells.by_level.{level}", message, SPELL_UNAVAILABLE))
        return found

    def _free_source_id(self, source_key: str) -> str:
        """The first `source_entry_id` attempt no entry has. Only for a source never imported: an imported one is
        found by its `source_key`, so its id never moves."""
        for attempt in range(MAX_ID_ATTEMPTS):
            candidate = source_entry_id(source_key, attempt)
            if self._store.get(candidate) is None:
                return candidate
        raise RuntimeError(f"No free id for {source_key} after {MAX_ID_ATTEMPTS} attempts")

    def _forkable(self, sub: str, entry_id: str) -> HomebrewEntry:
        """The entry `fork` copies: one's own (as `_own`), or an open material anyone may read."""
        entry = self._store.get(entry_id)
        if entry is not None and is_system(entry.author_sub) and entry.visibility.shared:
            if entry.archived_at is not None:
                raise ArchivedEntry(entry_id)
            return entry
        return self._own(sub, entry_id)

    def draft_of(self, sub: str, entry_id: str) -> HomebrewEntry:
        """The author's own entry with its draft (`NotAuthor` for anyone else; `ArchivedEntry` once archived)."""
        return self._own(sub, entry_id)

    def readable(self, sub: str | None, entry_id: str) -> HomebrewEntry:
        """The entry for someone who opens its page: a shared entry (`link` or `public`: anyone) or one's own. A
        private entry of another is `NotFound`, the same as an unknown id; an archived one is `ArchivedEntry`."""
        entry = self._visible(sub, entry_id)
        if entry.archived_at is not None:
            raise ArchivedEntry(entry_id)
        return entry

    def published_version(self, sub: str | None, entry_id: str, n: int) -> tuple[HomebrewEntry, EntryVersion]:
        """Version `n`: of a shared (`link` or `public`) entry for anyone, archived ones included (a character may
        have taken it), of a private one for its author only; else `NotFound`."""
        entry = self._visible(sub, entry_id)
        version = self._store.version(entry_id, n)
        if version is None:
            raise NotFound(f"{entry_id}@{n}")
        return entry, version

    def latest_numbers(self, sub: str, ids: Iterable[str]) -> dict[str, int]:
        """The latest version number of each entry `sub` may read, as `published_version` allows: its own, or a
        shared one (archived ones too). Private entries of others, unknown or malformed ids and entries with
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

    def is_shared(self, entry_id: str) -> bool:
        """Whether the entry exists and is shared, by link or in the catalog (so its existence is no secret)."""
        entry = self._store.get(entry_id)
        return entry is not None and entry.visibility.shared

    def public_entries(self) -> list[PublicEntry]:
        """Every public, published, not archived entry, newest publication first, in one query."""
        return self._store.public_entries()

    def public_entry(self, entry_id: str) -> PublicEntry | None:
        """One such entry; `None` if it is unknown, not public, unpublished or archived."""
        if not ENTRY_ID.fullmatch(entry_id):
            return None
        return self._store.public_entry(entry_id)

    def reassign(self, from_sub: str, to_sub: str) -> None:
        """Gives the entries of `from_sub` to `to_sub` (an account merged into another)."""
        self._store.reassign(from_sub, to_sub)

    def _visible(self, sub: str | None, entry_id: str) -> HomebrewEntry:
        entry = self._store.get(entry_id)
        if entry is None or not _may_read(sub, entry.author_sub, entry.visibility):
            raise NotFound(entry_id)
        return entry

    def _build(self, entry: HomebrewEntry) -> tuple[dict, dict | None] | list[Problem]:
        """Both records of the draft, or what stops them (`build_records`, covered by the build key). A subspecies is
        merged with its parent as it is now (`_parent`), so its records, and its draft hash, follow the parent's
        latest version."""
        parent = self._parent(entry.author_sub, entry.draft) if entry.category == "species" else None
        return build_records(entry.id, entry.category, entry.draft, self._contract, parent)

    def _parent(self, sub: str, draft: Draft) -> ParentSpecies | None:
        """The parent the species' `data.subrace_of` names, as `sub` may build on it: a homebrew species
        (`homebrew/species/hb-…`) by its latest published version, when it is not archived and is public or `sub`'s
        own; else dnd's species of that key. None when there is no such parent (or no `subrace_of`): the build then
        refuses the subspecies rather than build it without the parent's numbers."""
        ref = draft.data.get("subrace_of")
        if not isinstance(ref, str):
            return None
        match = HOMEBREW_SPECIES.fullmatch(ref)
        if match is None:
            return dnd_parent(ref)
        parent = self._store.get(match[1])
        if parent is None or parent.category != "species" or parent.archived_at is not None:
            return None
        if parent.visibility is not Visibility.PUBLIC and parent.author_sub != sub:
            return None
        latest = self._store.latest(parent.id) if parent.latest_version else None
        if latest is None or not isinstance(latest.mechanics, dict):
            return None
        return ParentSpecies(ref, latest.mechanics, latest.compendium.get("data") or {}, latest.n)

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
    """Who may read an entry's versions: anyone a shared (`link` or `public`) entry, only its author a private one."""
    return visibility is not Visibility.PRIVATE or author_sub == sub


def _check_size(draft: Draft) -> None:
    size = len(json.dumps(draft.to_json(), ensure_ascii=False).encode())
    if size > MAX_DRAFT_BYTES:
        raise DraftTooLarge(size, MAX_DRAFT_BYTES)


def _utc_midnight(moment: datetime) -> datetime:
    moment = moment.astimezone(UTC)
    return datetime.combine(moment.date(), time.min, tzinfo=UTC)
