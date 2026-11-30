"""The aggregate: `HomebrewEntry` (root) with its published `EntryVersion`s, and its value objects."""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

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
    picked out of its jsonb in SQL (never a whole body). `facets` has only the keys the category has: spell
    `level` and `school`, item `rarity` and `type`."""

    id: str
    author_sub: str
    category: str
    show_author: bool
    latest_version: int
    published_at: datetime
    name_uk: str
    name_en: str | None
    facets: dict[str, str | int]


def content_hash(compendium: dict, mechanics: dict | None) -> str:
    """SHA-256 of the canonical JSON of both records: the same content always gives the same hash."""
    canonical = json.dumps(
        {"compendium": compendium, "mechanics": mechanics},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
