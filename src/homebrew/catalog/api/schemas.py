"""The catalog's JSON."""

from pydantic import BaseModel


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


class CatalogResponse(BaseModel):
    items: list[CatalogItem]
    page: int
    pages: int
    total: int
