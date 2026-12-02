"""The public catalog's read model: one row per public, published, not archived entry."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from homebrew.catalog.domain.authors import author_handle
from homebrew.catalog.domain.kind_facets import source_of, system_of

PAGE_SIZE = 24
MAX_PAGE = 1000
#: «додали N» is shown from this many players up: a smaller number could point at one player's library (spec
#: 2026-12-02-granted-effects §5.4). «Найчастіше додають» orders a smaller number as 0 too, so the order cannot
#: tell one player's save either: below it, ties go newest first.
ADDED_SHOWN_FROM = 5
#: The orders a visitor can pick: «Нові» (with a query: the best matches first, then the newest), «За назвою»,
#: «Найчастіше додають» (ties: the newest first).
SORTS = ("new", "name", "popular")
#: The categories a catalog row can have, in the home page's order (`GET /api/v1/catalog/kinds` counts each).
KINDS = ("class", "subclass", "species", "background", "feat", "optionalfeature", "spell", "item")
#: The revision of what a row's full read makes (the description's lemmas, `effect_facets`): a row written by an
#: older one is read again by the next reconcile (`CatalogStore.unread`). Bump it when `effect_facets` changes.
#: 3: a background's `skills`, a feat's `abilities`, a species' `darkvision` (plan 2026-12-02-catalog-facets).
READ_REVISION = 3


@dataclass(frozen=True)
class CatalogEntry:
    """A catalog row. Names and `facets` come from the latest published version; `facets` holds only the keys the
    category has (`kind_facets`: spell `level`, `school`, `classes`…; item `rarity`, `type`…) and, once the version
    was read whole, its effect facets (`effect_facets`)."""

    entry_id: str
    category: str
    name_uk: str
    name_en: str | None
    facets: dict[str, Any]
    author_sub: str
    show_author: bool
    latest_version: int
    published_at: datetime
    #: The game system of an open material (Open5e's key: `5e-2014`, `a5e`, `5e-2024`); `None` for a user's entry.
    game_system: str | None = None
    #: The latest published version's description, when the source read the version whole (one entry: yes, and
    #: `facets` has its effect facets; the reconcile's batches: `None`, so no batch holds descriptions or bodies).
    #: Searched with `in_text`.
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
    #: The effect filters (`effect_facets.FILTERS` says which a kind takes; the API checks): a grant type, a tag, a
    #: spell (`spell_key`), `coverage`; an item's `attunement`, `charges`, `magic_bonus`, `base`. `None`: any.
    effect: str | None = None
    coverage: str | None = None
    tag: str | None = None
    spell: str | None = None
    attunement: bool | None = None
    charges: bool | None = None
    magic_bonus: int | None = None
    base: str | None = None
    #: The kind filters (`kind_facets.KIND_FILTERS`; the API checks the kind and the value): a spell's `school`, one
    #: class of its lists (`classes`), `ritual`, `concentration`; an item's `item_type`; a subclass's
    #: `parent_class`; a species' `subrace`, `size`, `speed`; a feat's `prerequisite`; an optional feature's
    #: `feature_type`; and the derived ones (Task 2): a spell's `cast`, one `skill` of a background's `skills`, one
    #: `ability` of a feat's `abilities`, a species' `darkvision`. `None`: any.
    school: str | None = None
    classes: str | None = None
    ritual: bool | None = None
    concentration: bool | None = None
    item_type: str | None = None
    parent_class: str | None = None
    subrace: str | None = None
    size: str | None = None
    speed: int | None = None
    prerequisite: bool | None = None
    feature_type: str | None = None
    cast: str | None = None
    skill: str | None = None
    ability: str | None = None
    darkvision: bool | None = None
    #: Any kind's: `kind_facets.SOURCES` and `SYSTEMS`, matched on the row's columns (`admits`), not its facets.
    source: str | None = None
    system: str | None = None
    #: Any kind's: an author's public handle (`authors.author_handle`, decision D3): the rows of that author that show
    #: their author (`admits`; Postgres: the row's generated `author_handle`). A hidden author's rows never match.
    author: str | None = None

    def facets(self) -> dict[str, Any]:
        """What a matching row's `facets` contain (`@>`): the spell level, the rarity, the effect filters and the
        kind filters."""
        found: dict[str, Any] = {}
        scalars = {
            "level": self.level,
            "rarity": self.rarity,
            "coverage": self.coverage,
            "attunement": self.attunement,
            "charges": self.charges,
            "magic_bonus": self.magic_bonus,
            "base": self.base,
            "school": self.school,
            "ritual": self.ritual,
            "concentration": self.concentration,
            "type": self.item_type,
            "class": self.parent_class,
            "subrace": self.subrace,
            "size": self.size,
            "speed": self.speed,
            "prerequisite": self.prerequisite,
            "cast": self.cast,
            "darkvision": self.darkvision,
        }
        found |= {key: value for key, value in scalars.items() if value is not None}
        lists = {
            "effects": self.effect,
            "tags": self.tag,
            "spells": self.spell,
            "classes": self.classes,
            "feature_type": self.feature_type,
            "skills": self.skill,
            "abilities": self.ability,
        }
        found |= {key: [value] for key, value in lists.items() if value is not None}
        return found

    def admits(self, author_sub: str, game_system: str | None, show_author: bool) -> bool:
        """Whether a row of this author, game system and choice to show the author passes `source`, `system` and
        `author` (`kind_facets.source_of`, `system_of`, `authors.author_handle`; the Postgres store says the same in
        SQL)."""
        return (
            (self.source is None or source_of(author_sub, game_system) == self.source)
            and (self.system is None or system_of(game_system) == self.system)
            and (self.author is None or (show_author and author_handle(author_sub) == self.author))
        )


@dataclass(frozen=True)
class CatalogPage:
    items: list[CatalogEntry] = field(default_factory=list)
    page: int = 1
    pages: int = 1
    total: int = 0
