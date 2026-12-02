"""The authoring use cases: create, edit, publish, share, archive, fork, and the import of open materials."""

import json
import logging
import re
from collections.abc import Collection, Iterable, Iterator
from contextlib import AbstractContextManager, contextmanager, nullcontext
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, time
from typing import cast

from homebrew.authoring.application.build_key import build_key
from homebrew.authoring.domain.build import (
    CATEGORIES,
    ENTRY_ID,
    ENTRY_ID_PATTERN,
    ParentSpecies,
    build_records,
    dnd_parent,
)
from homebrew.authoring.domain.completeness import HOMEBREW_SPECIES
from homebrew.authoring.domain.contract import FormatContract, Problem
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.effects import homebrew_spell_refs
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
    NameTaken,
    NotAuthor,
    NotFound,
    ParentNotPublic,
)
from homebrew.authoring.domain.names import NAMED_CATEGORIES, name_clash
from homebrew.authoring.domain.ports import EntryStore
from homebrew.shared.clock import Clock
from homebrew.shared.events import (
    DomainEvent,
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
SPELL_UNAVAILABLE = "subclass_spell_unavailable"
#: The problem code of a spell an effect names (`spell`, `choose.from`, `spell_list`) that is a homebrew spell but not
#: a published, public, live one.
EFFECT_SPELL_UNAVAILABLE = "effect_spell_unavailable"
#: The problem code of a species or subclass made public on a homebrew parent that is not public, published and
#: live: dnd reads the parent through the public record endpoint.
PARENT_NOT_PUBLIC = "parent_not_public"
#: The problem code of a name a player already sees for another entry of a `NAMED_CATEGORIES` category (species,
#: subclass, background; `NameTaken`), in an import's reasons.
NAME_TAKEN = "name_taken"
#: Where a category names a homebrew parent (`data.<field>`), and of which category: a subspecies'
#: `homebrew/species/hb-…`, a subclass's `homebrew/class/hb-…`.
PARENT_FIELDS = {"species": ("subrace_of", "species"), "subclass": ("class", "class")}
#: The parent's message by category, with its id.
PARENT_NOT_PUBLIC_MESSAGES = {
    "species": (
        "Батьківський вид {} не відкритий для всіх: лист персонажа не зможе взяти цей підвид. "
        "Відкрийте вид усім або оберіть інший"
    ),
    "subclass": (
        "Клас {} не відкритий для всіх: лист персонажа не зможе взяти цей підклас. "
        "Відкрийте клас усім або оберіть інший"
    ),
}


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


#: What a dry run keeps of an accepted entry, by category (`ImportRun`): only what a later record of the run can
#: read. A species may be a parent (its compendium `data` and mechanics are merged); a class may be a subclass's
#: parent and a spell a subclass's spell (their category is checked); species, subclasses and backgrounds are
#: name-checked (`NAMED_CATEGORIES`). The names of all five (a `PublicEntry` has them). Nothing of any other category:
#: a run of thousands of items keeps nothing.
RUN_KEEPS = {
    "species": ("name_uk", "name_en", "data"),
    "class": ("name_uk", "name_en"),
    "subclass": ("name_uk", "name_en"),
    "spell": ("name_uk", "name_en"),
    "background": ("name_uk", "name_en"),
}
#: The draft of an entry a dry run keeps: a later record never reads another one's draft.
_NO_DRAFT = Draft("", None, "", {}, None)


@dataclass(frozen=True)
class _Pending:
    """An entry as a dry run's import would have left it: the entry (without its draft), its latest version (only
    the parts `RUN_KEEPS` keeps), its game system."""

    entry: HomebrewEntry
    latest: EntryVersion
    game_system: str


@dataclass
class ImportRun:
    """What the records a dry run has accepted so far would have written, by entry id (`import_entry` adds to it). A
    dry run writes nothing, so a later record of the same run (a subspecies of a species of the run, a subclass
    naming a spell of the run, a name the run takes) is checked against these where a writing run's would find them
    in the store: a dry run reports what a writing run would. A writing run does not use it."""

    entries: dict[str, _Pending] = field(default_factory=dict)


class _RunView:
    """`store` as the dry run `run` would have left it: an entry the run has is the run's in what an import reads of
    other entries (`get`, `latest`, `public_entry`, `public_names`, under a name lock too); everything else is
    `store`'s. Nothing is written through it (a dry run writes nothing). The `PublicEntry` of a run's entry carries
    no facets: an import reads only its category."""

    def __init__(self, store: EntryStore, run: ImportRun) -> None:
        self._store = store
        self._run = run

    #: What it reads from `store` as it is: an import reads nothing else (and writes nothing in a dry run).
    READS = frozenset({"entry_for_source", "source"})

    def __getattr__(self, name: str):
        if name not in _RunView.READS:
            raise AttributeError(f"a dry run's view of the store has no {name}: a dry run only reads")
        return getattr(self._store, name)

    def get(self, entry_id: str) -> HomebrewEntry | None:
        pending = self._run.entries.get(entry_id)
        return pending.entry if pending is not None else self._store.get(entry_id)

    def latest(self, entry_id: str) -> EntryVersion | None:
        pending = self._run.entries.get(entry_id)
        return pending.latest if pending is not None else self._store.latest(entry_id)

    def public_entry(self, entry_id: str) -> PublicEntry | None:
        pending = self._run.entries.get(entry_id)
        if pending is None:
            return self._store.public_entry(entry_id)
        entry, latest = pending.entry, pending.latest
        return PublicEntry(
            entry.id,
            entry.author_sub,
            entry.category,
            entry.show_author,
            latest.n,
            latest.published_at,
            latest.compendium.get("name_uk"),
            latest.compendium.get("name_en"),
            {},
            pending.game_system,
        )

    def public_names(self, category: str) -> list[tuple[str, str, str | None]]:
        run = self._run.entries
        names = [row for row in self._store.public_names(category) if row[0] not in run]
        names += [
            (entry_id, found.latest.compendium.get("name_uk"), found.latest.compendium.get("name_en"))
            for entry_id, found in run.items()
            if found.entry.category == category
        ]
        return sorted(names)

    @contextmanager
    def name_lock(self, category: str) -> Iterator["_RunView"]:
        with self._store.name_lock(category) as locked:
            yield _RunView(locked, self._run)


@dataclass(frozen=True)
class _ImportRequest:
    """One `import_entry` call's input, as its steps share it."""

    source: EntrySource
    category: str
    draft: Draft
    now: datetime
    dry_run: bool
    run: ImportRun | None = None

    def would_write(self, entry: HomebrewEntry, latest: EntryVersion) -> None:
        """A dry run's accepted record: what it would have written that the run's later records can read
        (`RUN_KEEPS`)."""
        keeps = RUN_KEEPS.get(entry.category)
        if self.run is None or keeps is None:
            return
        compendium = {key: latest.compendium.get(key) for key in keeps}
        mechanics = latest.mechanics if entry.category == "species" else None
        kept = replace(latest, compendium=compendium, mechanics=mechanics)
        self.run.entries[entry.id] = _Pending(replace(entry, draft=_NO_DRAFT), kept, self.source.game_system)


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
        with self._names(entry.category) as store:
            # Read again under the lock: a `set_sharing` that made the entry public may have committed meanwhile.
            current = store.get(entry.id) if entry.category in NAMED_CATEGORIES else None
            if current is not None and current.visibility is Visibility.PUBLIC:
                problems = self._going_public(store, entry.id, entry.category, compendium)
                if problems:
                    return PublishResult(entry.latest_version, False, problems)
            store.add_version(EntryVersion(entry.id, n, compendium, mechanics, digest, now))
        self._bus.publish(VersionPublished(entry_id=entry.id, n=n, author_sub=sub))
        return PublishResult(n, True)

    def set_sharing(self, sub: str, entry_id: str, visibility: Visibility, show_author: bool) -> None:
        """Sets who may read the entry. A `NAMED_CATEGORIES` entry (species, subclass, background) made public (from
        `link` or `private`) with a published version is checked as a publish while public is: `NameTaken`, or
        `ParentNotPublic` (a background has no parent). One already public keeps its name (until its next
        publish)."""
        entry = self._own(sub, entry_id)
        visibility = Visibility(visibility)
        if visibility is Visibility.PUBLIC and entry.category in NAMED_CATEGORIES:
            with self._store.name_lock(entry.category) as store:
                self._check_made_public(store, entry_id, entry.category)
                store.set_sharing(entry_id, visibility, show_author)
        else:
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

    def import_entry(  # noqa: PLR0913 (the options of the import command, keyword-only)
        self,
        source: EntrySource,
        category: str,
        draft: Draft,
        *,
        now: datetime | None = None,
        dry_run: bool = False,
        run: ImportRun | None = None,
    ) -> ImportResult:
        """Creates or updates the open material `source.source_key` (the import command only; no HTTP route calls
        it). The entry's id is `source_entry_id` (the next attempt while the id is another entry's), its author the
        system author `OPEN_MATERIALS_SUB`, and it is public with the author shown. The draft is saved when it
        differs, and published when what it builds differs from the latest version; the provenance is stored with
        it. No quota applies. The usual events go out, so the catalog and the cards follow.

        A draft that does not build, or a category other than the stored entry's, is `ImportRejected` with nothing
        written; a re-run with the same input writes nothing and is `unchanged`. `now` stamps what is written
        (default: the clock). `dry_run` checks the same and answers what would happen, writing nothing; with `run`
        (one per dry run, the same for all its records) it checks against the entries the run's earlier records
        would have written too, and adds this one's (`ImportRun`)."""
        if category not in CATEGORIES:
            raise ValueError(f"Категорія {category!r} не підтримується: лише {', '.join(CATEGORIES)}")
        _check_size(draft)
        now = now if now is not None else self._clock.now()
        service, run = self, run if dry_run else None
        if run is not None:
            view = cast(EntryStore, _RunView(self._store, run))
            service = AuthoringService(view, self._contract, self._clock, self._bus, build=self._build_key)
        entry_id = service._store.entry_for_source(source.source_key)
        request = _ImportRequest(source, category, draft, now, dry_run, run)
        if entry_id is None:
            return service._import_new(request)
        return service._import_existing(entry_id, request)

    def imported_id(self, source_key: str) -> str | None:
        """The id of the entry imported from `source_key` (withdrawn ones too), or None when it never was."""
        return self._store.entry_for_source(source_key)

    def imported_category(self, source_key: str) -> str | None:
        """The category of the entry imported from `source_key` (withdrawn ones too), or None when it never was."""
        entry_id = self._store.entry_for_source(source_key)
        entry = None if entry_id is None else self._store.get(entry_id)
        return None if entry is None else entry.category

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
        digest = content_hash(compendium, mechanics)
        with self._names(category) as store:
            self._import_made_public(store, source, entry.id, category, compendium)
            if request.dry_run:
                version = EntryVersion(entry.id, 1, compendium, mechanics, digest, now)
                request.would_write(replace(entry, latest_version=1), version)
                return ImportResult("created", entry.id, 1)
            store.create_imported(entry, DraftHash(digest, self._build_key), source, now)
            store.add_version(EntryVersion(entry.id, 1, compendium, mechanics, digest, now))
        self._bus.publish(EntryCreated(entry_id=entry.id, author_sub=entry.author_sub, category=category))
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

        events: list[DomainEvent] = []
        with self._names(category) as store:
            # What becomes public: a new version, or the entry itself (an open material is always public).
            if publish or entry.visibility is not Visibility.PUBLIC:
                self._import_made_public(store, source, entry_id, category, compendium)
            if request.dry_run:
                would = n + 1 if publish else n
                version = EntryVersion(entry_id, would, compendium, mechanics, digest, now) if publish else latest
                public = replace(
                    entry, draft=draft, visibility=Visibility.PUBLIC, show_author=True, latest_version=would
                )
                request.would_write(public, version)
                return ImportResult("updated", entry_id, would)
            if draft_changed:
                rev = store.save_draft(entry_id, draft, entry.draft_rev, DraftHash(digest, self._build_key))
                events.append(DraftEdited(entry_id=entry_id, draft_rev=rev))
            if sharing_changed:
                store.set_sharing(entry_id, Visibility.PUBLIC, True)
                events.append(SharingChanged(entry_id=entry_id, visibility=Visibility.PUBLIC.value, show_author=True))
            # The provenance (and `imported_at`, the last import that changed the entry) before the version: the
            # card drawn for a new version credits the new source, and older cards are dropped when it changed. The
            # events follow the writes (one transaction for a `NAMED_CATEGORIES` entry, under its name lock), in this
            # order, so a card drawn on a request in between is dropped too. Accepted gap: a run killed between the
            # writes and the events leaves the old cards of a provenance-only change (a re-run sees no change);
            # `cards.forget` of the entry, or its next version, redraws them.
            store.save_source(entry_id, source, now)
            if source_changed:
                events.append(EntrySourceChanged(entry_id=entry_id))
            if publish:
                n += 1
                store.add_version(EntryVersion(entry_id, n, compendium, mechanics, digest, now))
                events.append(VersionPublished(entry_id=entry_id, n=n, author_sub=entry.author_sub))
        for event in events:
            self._bus.publish(event)
        return ImportResult("updated", entry_id, n)

    def _build_import(self, source: EntrySource, entry: HomebrewEntry) -> tuple[dict, dict | None]:
        built = self._build(entry)
        if isinstance(built, list):
            raise ImportRejected(source.source_key, built)
        unavailable = self._unavailable_spells(entry)
        if unavailable:
            raise ImportRejected(source.source_key, unavailable)
        return built

    def _names(self, category: str) -> AbstractContextManager[EntryStore]:
        """The store to check names and make an entry public with: a `NAMED_CATEGORIES` entry's (species, subclass,
        background) under the category's name lock (`EntryStore.name_lock`: one transaction), any other category's
        this store as it is. Inside the block only the store it yields is used (another connection would wait on the
        lock holders' pool), and the events of what it writes go out after the block."""
        if category in NAMED_CATEGORIES:
            return self._store.name_lock(category)
        return nullcontext(self._store)

    def _going_public(self, store: EntryStore, entry_id: str, category: str, compendium: dict) -> list[Problem]:
        """What stops the compendium record `compendium` of a `NAMED_CATEGORIES` entry (species, subclass,
        background) from being public: `NameTaken` (raised) when a player already sees either of its names for
        another one of the category (`name_clash`); else its homebrew parent when that is not public
        (`PARENT_NOT_PUBLIC`; a background has none). Called inside `_names(category)` with the store it yields."""
        if category not in NAMED_CATEGORIES:
            return []
        public = store.public_names(category)
        clash = name_clash(category, entry_id, compendium.get("name_uk"), compendium.get("name_en"), public)
        if clash is not None:
            raise clash
        return self._parent_not_public(store, category, compendium)

    def _parent_not_public(self, store: EntryStore, category: str, compendium: dict) -> list[Problem]:
        """The homebrew parent the record names (`PARENT_FIELDS`) when it is not a public, published, live entry of
        the parent's category: dnd fetches parents through the public record endpoint. dnd's own parents (keys)
        and records without a parent pass."""
        if category not in PARENT_FIELDS:
            return []  # a background has no parent
        key, parent_category = PARENT_FIELDS[category]
        data = compendium.get("data")
        ref = data.get(key) if isinstance(data, dict) else None
        pattern = rf"homebrew/{parent_category}/({ENTRY_ID_PATTERN})"
        match = re.fullmatch(pattern, ref) if isinstance(ref, str) else None
        if match is None:
            return []
        parent = store.public_entry(match[1])
        if parent is not None and parent.category == parent_category:
            return []
        return [Problem(f"data.{key}", PARENT_NOT_PUBLIC_MESSAGES[category].format(match[1]), PARENT_NOT_PUBLIC)]

    def _check_made_public(self, store: EntryStore, entry_id: str, category: str) -> None:
        """`set_sharing` → public of a `NAMED_CATEGORIES` entry (species, subclass, background): its latest version is
        checked as `_going_public`, unless it is public already (it keeps its name) or has no version (its first
        publish checks it)."""
        current = store.get(entry_id)
        if current is None or current.visibility is Visibility.PUBLIC or not current.latest_version:
            return
        latest = store.latest(entry_id)
        problems = [] if latest is None else self._going_public(store, entry_id, category, latest.compendium)
        if problems:
            raise ParentNotPublic(entry_id, problems)

    def _import_made_public(
        self, store: EntryStore, source: EntrySource, entry_id: str, category: str, compendium: dict
    ) -> None:
        """`_going_public` for an open material, whose every version is public: `ImportRejected` with the reasons."""
        try:
            problems = self._going_public(store, entry_id, category, compendium)
        except NameTaken as taken:
            problems = [Problem(taken.path, str(taken), NAME_TAKEN)]
        if problems:
            raise ImportRejected(source.source_key, problems)

    def _unavailable_spells(self, entry: HomebrewEntry) -> list[Problem]:
        """The homebrew spells a subclass's `subclass_spells` (`SPELL_UNAVAILABLE`) or the entry's effects
        (`EFFECT_SPELL_UNAVAILABLE`) name that dnd could not fetch: each must be a published, public, not archived
        spell (dnd reads it with the record endpoint, which serves public entries only). Checked
        when publishing, not in the draft hash: it depends on other entries, which change without this one."""
        spells = entry.draft.data.get("subclass_spells") if entry.category == "subclass" else None
        by_level = spells.get("by_level") if isinstance(spells, dict) else None
        named: list[tuple[str, str, str]] = []
        for level, refs in by_level.items() if isinstance(by_level, dict) else ():
            for ref in refs if isinstance(refs, list) else ():
                spell_id = ref.get("homebrew") if isinstance(ref, dict) else None
                if isinstance(spell_id, str):
                    named.append((f"data.subclass_spells.by_level.{level}", spell_id, SPELL_UNAVAILABLE))
        # The spells the entry's effects name (`spell`, `choose.from`, `spell_list`), dnd fetches them the same way.
        refs = homebrew_spell_refs(entry.category, entry.draft.data, entry.draft.features)
        named += [(path, spell_id, EFFECT_SPELL_UNAVAILABLE) for path, spell_id in refs]
        found = []
        for path, spell_id, code in named:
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
            found.append(Problem(path, message, code))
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

    def effect_keys(self) -> dict:
        """The contract's closed key lists for effects (`FormatContract.effect_keys`)."""
        return self._contract.effect_keys()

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

    def public_entries(self, categories: Collection[str] | None = None) -> list[PublicEntry]:
        """Every public, published, not archived entry (of `categories` only, when given), newest publication first,
        in one query."""
        return self._store.public_entries(categories)

    def public_entries_after(self, after: str | None, limit: int) -> list[PublicEntry]:
        """A page of those entries by id (after `after`; `limit` at most), for readers that must not hold all."""
        return self._store.public_entries_after(after, limit)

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
