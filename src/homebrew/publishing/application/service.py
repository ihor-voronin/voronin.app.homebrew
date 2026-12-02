"""What dnd-sheet reads, server to server: a player's library as published versions, the latest version numbers, and
the catalog of public species and subclasses with any public entry's published version (`api/dnd-catalog.md`).

Composed from the library's and authoring's application services; the caller is identified only by dnd-sheet's
token (`DndTokenVerifier`), never by a browser session.
"""

import hashlib
import json
import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field

from homebrew.authoring.application.service import PARENT_FIELDS, AuthoringService, Credit
from homebrew.authoring.domain.build import ENTRY_ID_PATTERN, FORMAT
from homebrew.authoring.domain.entry import EntrySource, PublicEntry, Visibility, source_json
from homebrew.library.application.service import LibraryItem, LibraryService
from homebrew.publishing.domain.errors import DndKeysUnavailable, InvalidDndQuery, NotServed, TooManyIds
from homebrew.publishing.domain.ports import DndTokenVerifier

#: Ids one `latest_versions` call may ask about.
MAX_IDS = 200
#: What dnd's catalog lists, and the categories each kind reads: the kind's own and its homebrew parents'.
CATALOG_KINDS = {"species": ("species",), "subclass": ("subclass", "class"), "background": ("background",)}
#: The `class` of a subclass query: one of dnd's class keys (lowercase, as dnd's own content writes them), or a
#: homebrew class's compendium id.
DND_CLASS_KEY = re.compile(r"[a-z][a-z0-9_-]{0,63}")
HOMEBREW_CLASS = re.compile(rf"homebrew/class/{ENTRY_ID_PATTERN}")
#: The largest version number the database can hold (PostgreSQL `integer`): a larger one is no version.
MAX_VERSION = 2**31 - 1


@dataclass(frozen=True)
class DndEntry:
    """The latest published version of one library entry, as dnd-sheet takes it."""

    id: str
    category: str
    version: int
    compendium: dict
    mechanics: dict | None
    #: The credit open licenses ask for: `source` of an open material, `based_on` of a fork of one (else `None`).
    source: EntrySource | None = None
    based_on: EntrySource | None = None


@dataclass(frozen=True)
class LibraryState:
    """The available items of a player's library and their tag: the SHA-256 hex of the sorted `<id>@<n>` list.
    Versions never change once published, so equal tags mean equal content; the tag is known before any version
    is loaded, which lets an unchanged library be answered with 304 cheaply."""

    sub: str
    items: tuple[LibraryItem, ...]
    tag: str
    #: The credits of the items that have one (open materials and forks of them).
    credits: Mapping[str, Credit] = field(default_factory=dict)


@dataclass(frozen=True)
class CatalogItem:
    """One species or subclass in dnd's catalog: names and parent of its latest version, no text or mechanics."""

    id: str
    category: str
    version: int
    name_uk: str
    name_en: str | None
    #: A subclass's class (dnd's key or `homebrew/class/hb-…`); `None` for a species.
    dnd_class: str | None
    #: A subspecies' parent (dnd's key or `homebrew/species/hb-…`); `None` for a base species and a subclass.
    subrace_of: str | None
    #: Open5e's game system of an open material; `None` for a user's entry (dnd reads it as 5e-2014).
    game_system: str | None
    source: EntrySource | None = None
    based_on: EntrySource | None = None


@dataclass(frozen=True)
class CatalogList:
    """dnd's catalog for one query, and its tag: as `library_tag`, of the listed `<id>@<n>` and their credits (every
    listed field is fixed per version or part of the credit, so equal tags mean equal lists)."""

    items: tuple[CatalogItem, ...]
    tag: str


class PublishingService:
    def __init__(
        self, library: LibraryService, authoring: AuthoringService, verifier: DndTokenVerifier | None
    ) -> None:
        self._library = library
        self._authoring = authoring
        #: `None` when `HOMEBREW_DND_JWKS_URL` is not set: nothing can be verified.
        self._verifier = verifier

    def reader(self, token: str) -> str:
        """The player's `sub` dnd-sheet's token speaks for (`InvalidDndToken`, `DndKeysUnavailable`)."""
        if self._verifier is None:
            raise DndKeysUnavailable("HOMEBREW_DND_JWKS_URL не задано")
        return self._verifier.verify(token)

    def library_state(self, sub: str) -> LibraryState:
        """Created and saved entries that are available: a saved entry that turned private or was archived is
        left out (dnd-sheet's characters keep their own snapshot of what they took)."""
        items = tuple(item for item in self._library.items(sub) if item.available)
        credits = self._authoring.credits(item.entry_id for item in items)
        tag = library_tag(((item.entry_id, item.latest_version) for item in items), credits)
        return LibraryState(sub, items, tag, credits)

    def library_entries(self, state: LibraryState) -> Iterator[DndEntry]:
        """The versions behind `state`, in its order. Authoring checks the reader may read each one (an entry that
        turned private a moment ago is left out) before this returns; the bodies come lazily, a few per query, so
        the caller can stream them instead of holding a whole library (up to ~0.5 MB a version) in memory."""
        versions = self._authoring.published_versions(
            state.sub, ((item.entry_id, item.latest_version) for item in state.items)
        )
        return (
            DndEntry(
                summary.id,
                summary.category,
                version.n,
                version.compendium,
                version.mechanics,
                *_credit(state.credits.get(summary.id)),
            )
            for summary, version in versions
        )

    def catalog(self, kind: str, dnd_class: str | None) -> CatalogList:
        """The public, published, not archived species (base and subspecies together), subclasses of `dnd_class` or
        backgrounds, by id. Species and subclasses are built in the builder's current format
        (`data.homebrew.format == 2`; older versions stay readable through `entry` but are not offered to new
        picks); a background has no features and is listed whatever its format. An entry on a homebrew parent is
        listed only while that parent is public, published and not archived too. Names and parents are picked out
        of the versions in SQL: no version body is loaded. `InvalidDndQuery` for an unknown `kind`, a
        subclass query without a class or with a malformed one, and a class on any other query."""
        categories = CATALOG_KINDS.get(kind)
        if categories is None:
            raise InvalidDndQuery("kind", "kind має бути species, subclass або background")
        if kind != "subclass" and dnd_class is not None:
            raise InvalidDndQuery("class", "class можна вказати лише для subclass")
        if kind == "subclass":
            if not dnd_class:
                raise InvalidDndQuery("class", "Для subclass потрібен class")
            if not (DND_CLASS_KEY.fullmatch(dnd_class) or HOMEBREW_CLASS.fullmatch(dnd_class)):
                raise InvalidDndQuery("class", "class має бути ключем класу dnd або homebrew/class/hb-…")
        public = self._authoring.public_entries(categories)
        live = {entry.id: entry.category for entry in public}
        listed = sorted(
            (entry for entry in public if _listed(entry, kind, dnd_class, live)), key=lambda entry: entry.id
        )
        credits = self._authoring.credits(entry.id for entry in listed)
        items = tuple(
            CatalogItem(
                entry.id,
                entry.category,
                entry.latest_version,
                entry.name_uk,
                entry.name_en,
                _text(entry.facets.get("class")) if kind == "subclass" else None,
                _text(entry.facets.get("subrace_of")) if kind == "species" else None,
                entry.game_system,
                *_credit(credits.get(entry.id)),
            )
            for entry in listed
        )
        tag = library_tag(((item.id, item.version) for item in items), credits)
        return CatalogList(items, tag)

    def entry(self, sub: str, entry_id: str, n: int) -> DndEntry:
        """Version `n` of an entry that is public now and not archived, whatever its category (dnd reads subspecies'
        parents, picked species and subclasses, and the homebrew spells subclasses name). Every published version is
        served, not only the latest, so a pinned pick stays readable; `NotServed` when the entry is unknown, not
        public, archived, or has no version `n`. `sub` (a player or dnd's catalog subject) reads public entries
        only, the same for everyone. One summary read and one version read (`published_versions`), then the
        credit."""
        found = next(self._authoring.published_versions(sub, [(entry_id, n)]), None) if 1 <= n <= MAX_VERSION else None
        summary, version = found if found is not None else (None, None)
        if summary is None or summary.visibility is not Visibility.PUBLIC or summary.archived_at is not None:
            raise NotServed(entry_id, n)
        credit = self._authoring.credits([entry_id]).get(entry_id)
        return DndEntry(
            summary.id, summary.category, version.n, version.compendium, version.mechanics, *_credit(credit)
        )

    def latest_versions(self, sub: str, ids: list[str]) -> dict[str, int]:
        """`{id: n}` for the entries `sub` may read (its own, or shared: `link` or `public`);
        private entries of others, unknown and malformed ids are left out alike. One query whatever the number of
        ids."""
        if len(ids) > MAX_IDS:
            raise TooManyIds(len(ids), MAX_IDS)
        return self._authoring.latest_numbers(sub, ids)


def library_tag(pairs: Iterable[tuple[str, int]], credits: Mapping[str, Credit] | None = None) -> str:
    """The SHA-256 of the sorted `<id>@<n>` list. An entry with a credit is `<id>@<n>#<hash of its credit>`: its
    provenance can change without a new version, and the body says it. Without credits the tag is what it always
    was."""
    credits = credits or {}
    listed = sorted(f"{entry_id}@{n}{_credit_mark(credits.get(entry_id))}" for entry_id, n in pairs)
    return hashlib.sha256("\n".join(listed).encode("utf-8")).hexdigest()


def _listed(entry: PublicEntry, kind: str, dnd_class: str | None, live: Mapping[str, str]) -> bool:
    """Whether a public entry belongs in the catalog for `kind` (and `dnd_class`): of the kind, in the current
    format, of the class asked for, and on a parent dnd can read (its own key, or a homebrew entry in `live`)."""
    if entry.category != kind:
        return False
    if kind == "background":  # no features and no parent: its built record is format 1
        return True
    if entry.facets.get("format") != FORMAT:
        return False
    if kind == "subclass" and entry.facets.get("class") != dnd_class:
        return False
    key, parent_category = PARENT_FIELDS[kind]
    ref = entry.facets.get(key)
    match = re.fullmatch(rf"homebrew/{parent_category}/({ENTRY_ID_PATTERN})", ref) if isinstance(ref, str) else None
    return match is None or live.get(match[1]) == parent_category


def _text(value: str | int | None) -> str | None:
    return value if isinstance(value, str) else None


def _credit(credit: Credit | None) -> tuple[EntrySource | None, EntrySource | None]:
    return (None, None) if credit is None else (credit.source, credit.based_on)


def _credit_mark(credit: Credit | None) -> str:
    if credit is None:
        return ""
    shown = {name: None if value is None else source_json(value) for name, value in vars(credit).items()}
    canonical = json.dumps(shown, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return "#" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
