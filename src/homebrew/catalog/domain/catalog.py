"""The public catalog's read model: one row per public, published, not archived entry."""

from dataclasses import dataclass, field
from datetime import datetime

PAGE_SIZE = 24
MAX_PAGE = 1000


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


@dataclass(frozen=True)
class CatalogQuery:
    q: str | None = None
    kind: str | None = None
    level: int | None = None
    rarity: str | None = None
    page: int = 1


@dataclass(frozen=True)
class CatalogPage:
    items: list[CatalogEntry] = field(default_factory=list)
    page: int = 1
    pages: int = 1
    total: int = 0
