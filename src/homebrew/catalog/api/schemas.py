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
    charges = gives.get("charges")
    return CatalogGives(
        coverage=coverage,
        grants=[grant for grant in gives.get("grants", []) if isinstance(grant, dict)],
        more=gives.get("more") if isinstance(gives.get("more"), int) else 0,
        charges=CatalogCharges(**charges) if isinstance(charges, dict) else None,
        base=facets.get("base"),
        base_key=facets.get("base_key"),
        magic_bonus=facets.get("magic_bonus"),
    )
