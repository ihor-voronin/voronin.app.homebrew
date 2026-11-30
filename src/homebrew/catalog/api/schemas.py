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


class CatalogResponse(BaseModel):
    items: list[CatalogItem]
    page: int
    pages: int
    total: int
