"""The aggregate: `HomebrewEntry` (root) with its published `EntryVersion`s, and its value objects."""

import base64
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

from homebrew.authoring.domain.build import ENTRY_ID
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.errors import CategoryLocked, NotAuthor


class Visibility(StrEnum):
    PRIVATE = "private"
    LINK = "link"
    PUBLIC = "public"

    @property
    def shared(self) -> bool:
        """Whether anyone with the link may read and save the entry: `link` and `public` (which also lists it in
        the catalog)."""
        return self is not Visibility.PRIVATE


class EntryId(str):
    """An entry id: `hb-` and 10 characters of `[a-z2-7]`."""

    def __new__(cls, value: str) -> "EntryId":
        if not isinstance(value, str) or not ENTRY_ID.fullmatch(value):
            raise ValueError(f"Неправильний id запису {value!r}: очікується hb- і 10 символів [a-z2-7]")
        return super().__new__(cls, value)


@dataclass
class HomebrewEntry:
    id: str
    author_sub: str
    category: str
    draft: Draft
    visibility: Visibility = Visibility.LINK
    show_author: bool = True
    draft_rev: int = 1
    latest_version: int = 0
    forked_from: str | None = None
    archived_at: datetime | None = None
    created_at: datetime | None = None  # set by the service from its clock; counts towards the daily creation cap

    def __post_init__(self) -> None:
        EntryId(self.id)
        self.visibility = Visibility(self.visibility)

    def __setattr__(self, name: str, value: object) -> None:
        # The category is the entry's kind (dnd-sheet reads a class and a spell differently): fixed once published.
        if name == "category" and getattr(self, "latest_version", 0) >= 1 and value != self.__dict__.get("category"):
            raise CategoryLocked(self.id)
        super().__setattr__(name, value)

    def ensure_author(self, sub: str) -> None:
        if self.author_sub != sub:
            raise NotAuthor(self.id)


@dataclass(frozen=True)
class EntryVersion:
    """One published version `<entry id>@<n>`: both records as they were published, and their hash."""

    entry_id: str
    n: int
    compendium: dict
    mechanics: dict | None
    hash: str
    published_at: datetime


#: `DraftHash.value` of a draft that does not build (incomplete): never equal to a version's hash. Told apart from
#: "not known" (`None`), so a draft that does not build is not rebuilt on every list.
NO_BUILD = ""


@dataclass(frozen=True)
class DraftHash:
    """What publishing a draft would hash to (`content_hash`, or `NO_BUILD`), and the build key of the code and
    contract that computed it. The store keeps it with the draft revision it was computed for; it counts only while
    both the revision and the build key are still current."""

    value: str
    build: str


@dataclass(frozen=True)
class EntrySummary:
    """An entry for the lists, without its draft or version bodies: the draft's name and hash, and the latest
    version's name and hash (`None` while nothing is published). Read in one query for many entries."""

    id: str
    author_sub: str
    category: str
    visibility: Visibility
    show_author: bool
    draft_rev: int
    latest_version: int
    forked_from: str | None
    archived_at: datetime | None
    created_at: datetime | None
    name_uk: str  # the draft's
    draft_hash: str | None  # the stored hash if it is for this revision and the running build, else None; `NO_BUILD`
    latest_name_uk: str | None
    latest_hash: str | None

    def __post_init__(self) -> None:
        object.__setattr__(self, "visibility", Visibility(self.visibility))


@dataclass(frozen=True)
class PublicEntry:
    """A public, published, not archived entry as the catalog shows it: names and facets of the latest version,
    picked out of its jsonb in SQL (never a whole body). `facets` has only the keys the category has, as the record
    has them (`postgres_entries.FACET_KEYS`): spell `level`, `school`, `classes`, `ritual`, `concentration`; item
    `rarity`, `type`; species `subrace_of`, `format`, `size`, `speed`; subclass `class`, `format`; feat
    `prerequisite` (a bool: whether it has one); optional feature `feature_type`; a spell's `casting_time` (its first
    characters: `postgres_entries.CAST_PREFIX`). One entry (`public_entry`) also carries its description and the
    slice of its record the catalog's effect facets are made of."""

    id: str
    author_sub: str
    category: str
    show_author: bool
    latest_version: int
    published_at: datetime
    name_uk: str
    name_en: str | None
    facets: dict[str, Any]
    #: Open5e's game system of an open material (`5e-2014`, `a5e`, `5e-2024`...); `None` for a user's entry.
    game_system: str | None = None
    #: The latest version's description (`text_uk`): read for one entry (`public_entry`, the catalog searches it),
    #: `None` in the list of all of them (`public_entries` loads no bodies).
    text_uk: str | None = None
    #: The latest version's record cut down to what the catalog's effect facets read (`effects.effects_slice`):
    #: `{"data": {effects, item_base, magic_bonus, attunement, homebrew: {features: [{effects}]}}, "mechanics"?:
    #: {skill_proficiencies, darkvision}}`, each key only when the record (or its mechanics record) has it. Read for
    #: one entry like `text_uk`; `None` in the lists.
    effects_record: dict[str, Any] | None = None


#: The licenses an open material may be under (the card names it; `/licenses` has the texts).
LICENSES = ("CC-BY-4.0", "OGL-1.0a", "ORC")
#: A link to the original: http(s), no spaces (the card renders it as a link, so no `javascript:` and the like).
SOURCE_URL = re.compile(r"https?://[^\s/?#]+[^\s]*")


@dataclass(frozen=True)
class EntrySource:
    """Where an imported entry comes from (its provenance): the record `source_key` in an open-licensed document,
    the document's title, publisher and authors, its game system (Open5e's key: `5e-2014`, `5e-2024`, `a5e`...),
    the license the card states and a link to the original. User entries have none."""

    source_key: str
    document_key: str
    document_title: str
    publisher: str
    authors: str
    game_system: str
    license: str
    url: str

    def __post_init__(self) -> None:
        for name in ("source_key", "document_key", "document_title", "game_system"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"source.{name}: має бути непорожнім рядком")
        for name in ("publisher", "authors"):
            if not isinstance(getattr(self, name), str):
                raise ValueError(f"source.{name}: має бути рядком")
        if self.license not in LICENSES:
            raise ValueError(f"source.license: одна з {', '.join(LICENSES)}, а не {self.license!r}")
        if not isinstance(self.url, str) or not SOURCE_URL.fullmatch(self.url):
            raise ValueError(f"source.url: посилання http(s) на оригінал, а не {self.url!r}")


#: The short book label of dnd's chip, by `document_key`; any other document shows its `document_title`.
DOCUMENT_SHORT: dict[str, str] = {
    "toh": "Tome of Heroes",
    "tdcs": "Tal'dorei",
    "vom": "Vault of Magic",
    "deepm": "Deep Magic",
    "a5e-ag": "A5E · Adventurer's Guide",
    "a5e-ddg": "A5E · Dungeon Delver's Guide",
    "a5e-gpg": "A5E · Gate Pass Gazette",
    "spells-that-dont-suck": "Spells That Don't Suck",
    "open5e": "Open5e",
    "deepmx": "Deep Magic Extended",
    "wz": "Warlock",
    "kp": "Kobold Press",
    "a5e-tt": "A5E · Trials & Treasures",
}


def source_json(source: EntrySource) -> dict[str, str]:
    """A provenance as the APIs give it (the entry page's `source` / `based_on`, dnd-sheet's library): the
    `document_key` anchors `/licenses`; the `source_key` stays internal."""
    return {
        "document_key": source.document_key,
        "document_title": source.document_title,
        "document_short": DOCUMENT_SHORT.get(source.document_key, source.document_title),
        "publisher": source.publisher,
        "authors": source.authors,
        "game_system": source.game_system,
        "license": source.license,
        "url": source.url,
    }


def source_entry_id(source_key: str, attempt: int = 0) -> str:
    """The id of an imported entry, the same on every run: `hb-` and the first 10 characters of the base32 SHA-256
    of `open5e:<source_key>`, lowercased (base32's alphabet is the id's `[a-z2-7]`). `attempt` n >= 1 hashes
    `open5e:<source_key>#n` instead: the next candidate when the id is already another entry's."""
    seed = f"open5e:{source_key}" + (f"#{attempt}" if attempt else "")
    digest = base64.b32encode(hashlib.sha256(seed.encode("utf-8")).digest()).decode("ascii")
    return "hb-" + digest[:10].lower()


def content_hash(compendium: dict, mechanics: dict | None) -> str:
    """SHA-256 of the canonical JSON of both records: the same content always gives the same hash."""
    canonical = json.dumps(
        {"compendium": compendium, "mechanics": mechanics},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
