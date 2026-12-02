"""The catalog's JSON."""

from typing import Any, Literal

from pydantic import BaseModel


class CatalogCharges(BaseModel):
    max: int | None = None
    #: `short | long | dawn | dusk | special | never` (dnd's `charges.recharge.on`).
    on: str | None = None


class CatalogGives(BaseModel):
    """What a result row shows of an entry's effects (spec 2026-12-02-granted-effects §5.3): the badge, chips and
    the item's base, bonus and charges. The page words them (`features/effects`)."""

    #: «Автоматично на листі» (`full`) or «Частково» (`partial`).
    coverage: Literal["full", "partial"]
    #: The first grants as their chips read them (`effect_facets.CHIP_KEYS`: no texts), in the author's order.
    grants: list[dict[str, Any]]
    #: How many more grants the card has.
    more: int = 0
    charges: CatalogCharges | None = None
    #: An item's base (`armor | shield | weapon | ammunition | other`) and dnd's key of it, and its magic bonus.
    base: str | None = None
    base_key: str | None = None
    magic_bonus: int | None = None


class CatalogItem(BaseModel):
    id: str
    kind: str
    name_uk: str
    name_en: str | None
    line: str
    #: The author's current name; `null` when they hide it or the account is unknown.
    author: str | None
    #: The author's public handle (`authors`: a random token, never the raw `sub` nor made from it), what `?author=`
    #: takes to list their entries; `null` when they hide their name on this entry.
    author_handle: str | None = None
    version: int
    #: Open5e's game system key of an open material (`5e-2014`, `a5e`, `5e-2024`); `null` for a user's entry. The
    #: page marks anything but `5e-2014`.
    game_system: str | None = None
    #: «додали N»: how many players' libraries hold the entry (its author's own not counted); `null` below 5, so
    #: no number points at one player's library.
    added: int | None = None
    #: What the row shows of the effects; `null` when the sheet applies nothing («лише текст»), for a spell, or while
    #: the row has not been read whole yet.
    gives: CatalogGives | None = None


class CatalogKind(BaseModel):
    #: The category (`class`, …, `item`).
    kind: str
    #: How many entries `GET /api/v1/catalog?kind=<kind>` finds (its `total`); 0 is a count too.
    count: int


class CatalogKinds(BaseModel):
    """«Що є в каталозі»: every kind in the home page's order."""

    kinds: list[CatalogKind]


class CatalogResponse(BaseModel):
    items: list[CatalogItem]
    page: int
    pages: int
    total: int


def gives_of(facets: dict[str, Any]) -> CatalogGives | None:
    """`CatalogGives` from a row's facets (`effect_facets`), or `None` when it has none to show."""
    gives = facets.get("gives")
    coverage = facets.get("coverage")
    if not isinstance(gives, dict) or coverage not in {"full", "partial"}:
        return None
    grants = gives.get("grants")
    return CatalogGives(
        coverage=coverage,
        grants=[grant for grant in grants if isinstance(grant, dict)] if isinstance(grants, list) else [],
        more=_int(gives.get("more")) or 0,
        charges=_charges(gives.get("charges")),
        base=_str(facets.get("base")),
        base_key=_str(facets.get("base_key")),
        magic_bonus=_int(facets.get("magic_bonus")),
    )


def _charges(found: Any) -> CatalogCharges | None:
    """Stored charges as the API sends them: a value of the wrong type is left out (a row is never a 500), and
    charges with nothing usable are none."""
    if not isinstance(found, dict):
        return None
    max_, on = _int(found.get("max")), _str(found.get("on"))
    return CatalogCharges(max=max_, on=on) if max_ is not None or on is not None else None


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _str(value: Any) -> str | None:
    return value if isinstance(value, str) else None
