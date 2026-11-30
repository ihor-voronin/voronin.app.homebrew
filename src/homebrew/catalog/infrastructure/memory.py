"""An in-memory `CatalogStore`: tests and the wiring before the Postgres store, and the reference for its semantics
(see the port's docstrings): order `published_at` DESC then `entry_id` DESC, exact `kind`/`level`/`rarity`, `pages`
at least 1, a page past the end is empty with the real `total`. Name matching is a plain substring here; the Postgres
store does the real (lemma) search."""

import math
from dataclasses import replace
from datetime import datetime

from homebrew.catalog.domain.catalog import CatalogEntry, CatalogPage, CatalogQuery


class InMemoryCatalogStore:
    def __init__(self) -> None:
        self._rows: dict[str, CatalogEntry] = {}

    def upsert(self, entry: CatalogEntry) -> None:
        self._rows[entry.entry_id] = entry

    def delete(self, entry_id: str) -> None:
        self._rows.pop(entry_id, None)

    def reassign(self, from_sub: str, to_sub: str) -> None:
        for entry_id, row in list(self._rows.items()):
            if row.author_sub == from_sub:
                self._rows[entry_id] = replace(row, author_sub=to_sub)

    def ids(self) -> set[str]:
        return set(self._rows)

    def is_empty(self) -> bool:
        return not self._rows

    def search(self, query: CatalogQuery, page_size: int) -> CatalogPage:
        needle = query.q.strip().casefold() if query.q else ""
        rows = [
            row
            for row in self._ordered()
            if (not query.kind or row.category == query.kind)
            and (query.level is None or row.facets.get("level") == query.level)
            and (not query.rarity or row.facets.get("rarity") == query.rarity)
            and (not needle or needle in row.name_uk.casefold() or needle in (row.name_en or "").casefold())
        ]
        start = (query.page - 1) * page_size
        return CatalogPage(
            items=rows[start : start + page_size],
            page=query.page,
            pages=max(1, math.ceil(len(rows) / page_size)),
            total=len(rows),
        )

    def sitemap(self, offset: int, limit: int) -> list[tuple[str, datetime]]:
        return [(row.entry_id, row.published_at) for row in self._ordered()][offset : offset + limit]

    def _ordered(self) -> list[CatalogEntry]:
        return sorted(self._rows.values(), key=lambda row: (row.published_at, row.entry_id), reverse=True)
