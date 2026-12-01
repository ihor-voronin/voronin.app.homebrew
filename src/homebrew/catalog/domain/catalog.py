"""The public catalog's read model: one row per public, published, not archived entry."""

from dataclasses import dataclass, field
from datetime import datetime

PAGE_SIZE = 24
MAX_PAGE = 1000
#: «додали N» is shown from this many players up: a smaller number could point at one player's library (spec
#: 2026-12-02-granted-effects §5.4). «Найчастіше додають» orders a smaller number as 0 too, so the order cannot
#: tell one player's save either: below it, ties go newest first.
ADDED_SHOWN_FROM = 5
#: The orders a visitor can pick: «Нові» (with a query: the best matches first, then the newest), «За назвою»,
#: «Найчастіше додають» (ties: the newest first).
SORTS = ("new", "name", "popular")


@dataclass(frozen=True)
class CatalogEntry:
    """A catalog row. Names and `facets` come from the latest published version; `facets` holds only the keys the
    category has (spell `level`, `school`; item `rarity`, `type`)."""

    entry_id: str
    category: str
    name_uk: str
    name_en: str | None
    facets: dict[str, str | int]
    author_sub: str
    show_author: bool
    latest_version: int
    published_at: datetime
    #: The game system of an open material (Open5e's key: `5e-2014`, `a5e`, `5e-2024`); `None` for a user's entry.
    game_system: str | None = None
    #: The latest published version's description, when the source read it (one entry: yes; the reconcile's
    #: batches: `None`, so no batch holds descriptions). Searched with `in_text`.
    text_uk: str | None = None
    #: How many players' libraries hold the entry now, its author's own not counted. The store keeps it from the
    #: library (`recount`); what an upsert passes is ignored.
    library_count: int = 0


@dataclass(frozen=True)
class CatalogQuery:
    q: str | None = None
    kind: str | None = None
    level: int | None = None
    rarity: str | None = None
    page: int = 1
    #: Search the descriptions too; a name match still comes first. Without `q` it changes nothing.
    in_text: bool = False
    #: One of `SORTS`.
    sort: str = "new"


@dataclass(frozen=True)
class CatalogPage:
    items: list[CatalogEntry] = field(default_factory=list)
    page: int = 1
    pages: int = 1
    total: int = 0
