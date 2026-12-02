"""An in-memory `CatalogStore`: tests, and the reference for its semantics
(see the port's docstrings): order `published_at` DESC then `entry_id` DESC, exact `kind`, facets as `@>`, `pages`
at least 1, a page past the end is empty with the real `total`, `source`, `system` and `author` on the row's author,
game system and `show_author` (`CatalogQuery.admits`). Name matching is a plain substring here (with
`in_text`, of the description too, name matches first); the Postgres store does the real (lemma) search.
`holders` says who holds an entry in their library (`library_count`: all of them but the author)."""

import math
from collections.abc import Callable, Iterable
from dataclasses import replace
from datetime import datetime
from typing import Any

from homebrew.catalog.domain.catalog import (
    ADDED_SHOWN_FROM,
    READ_REVISION,
    CatalogEntry,
    CatalogPage,
    CatalogQuery,
)
from homebrew.catalog.domain.effect_facets import READ_KEYS

#: «ґ», «є», «і», «ї» right after «г», «е», «и», «і» on a code-point order (the Postgres store's `NAME_ORDER`).
_ALPHABET = str.maketrans({"ʼ": "", "’": "", "'": "", "ґ": "гӿ", "є": "еӿ", "і": "иӿ", "ї": "иӿӿ"})


def name_key(name: str) -> str:
    """The Ukrainian alphabetical key of a name."""
    return name.lower().translate(_ALPHABET)


def contains(facets: dict[str, Any], wanted: dict[str, Any]) -> bool:
    """jsonb's `@>` on facets: each wanted scalar equal (a bool is not a number), each wanted list's items in the
    row's list."""
    for key, value in wanted.items():
        have = facets.get(key)
        if isinstance(value, list):
            if not isinstance(have, list) or any(item not in have for item in value):
                return False
        elif have != value or isinstance(have, bool) != isinstance(value, bool):
            return False
    return True


def popular(row: CatalogEntry) -> int:
    """The «Найчастіше додають» key: the number of players, below `ADDED_SHOWN_FROM` 0 (the Postgres `POPULAR`)."""
    return row.library_count if row.library_count >= ADDED_SHOWN_FROM else 0


class InMemoryCatalogStore:
    def __init__(self, holders: Callable[[str], Iterable[str]] | None = None) -> None:
        """`holders(entry_id)`: the subs whose library holds the entry (none when not given)."""
        self._rows: dict[str, CatalogEntry] = {}
        #: The `READ_REVISION` each row was read whole at (`None`: not read whole for its version).
        self._read: dict[str, int | None] = {}
        self._holders = holders or (lambda _: ())

    def upsert(self, entry: CatalogEntry) -> None:
        current = self._rows.get(entry.entry_id)
        text, facets, read = entry.text_uk, entry.facets, READ_REVISION
        if text is None:
            same = current is not None and current.latest_version == entry.latest_version
            text = current.text_uk if same else None
            kept = {key: value for key, value in current.facets.items() if key in READ_KEYS} if same else {}
            facets = kept | entry.facets  # the batch's own keys win
            read = self._read.get(entry.entry_id) if same else None
        self._read[entry.entry_id] = read
        self._rows[entry.entry_id] = replace(entry, text_uk=text, facets=facets, library_count=self._count(entry))

    def delete(self, entry_id: str) -> None:
        self._rows.pop(entry_id, None)
        self._read.pop(entry_id, None)

    def recount(self, entry_id: str) -> None:
        if row := self._rows.get(entry_id):
            self._rows[entry_id] = replace(row, library_count=self._count(row))

    def recount_all(self) -> None:
        for entry_id in list(self._rows):
            self.recount(entry_id)

    def unread(self) -> set[str]:
        return {
            entry_id
            for entry_id, row in self._rows.items()
            if row.text_uk is None or self._read.get(entry_id) != READ_REVISION
        }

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

        def by_name(row: CatalogEntry) -> bool:
            return needle in row.name_uk.casefold() or needle in (row.name_en or "").casefold()

        def found(row: CatalogEntry) -> bool:
            return not needle or by_name(row) or (query.in_text and needle in (row.text_uk or "").casefold())

        wanted = query.facets()
        rows = [
            row
            for row in self._ordered(query.sort)
            if (not query.kind or row.category == query.kind)
            and contains(row.facets, wanted)
            and query.admits(row.author_sub, row.game_system, row.show_author)
            and found(row)
        ]
        if needle and query.in_text:
            rows.sort(key=lambda row: not by_name(row))  # stable: name matches first, each group in its order
        start = (query.page - 1) * page_size
        return CatalogPage(
            items=rows[start : start + page_size],
            page=query.page,
            pages=max(1, math.ceil(len(rows) / page_size)),
            total=len(rows),
        )

    def sitemap(self, offset: int, limit: int) -> list[tuple[str, datetime]]:
        return [(row.entry_id, row.published_at) for row in self._ordered()][offset : offset + limit]

    def _ordered(self, sort: str = "new") -> list[CatalogEntry]:
        rows = sorted(self._rows.values(), key=lambda row: (row.published_at, row.entry_id), reverse=True)
        if sort == "name":
            rows.sort(key=lambda row: (name_key(row.name_uk), row.entry_id))
        elif sort == "popular":
            rows.sort(key=popular, reverse=True)  # stable: ties stay newest first
        return rows

    def _count(self, row: CatalogEntry) -> int:
        return len(set(self._holders(row.entry_id)) - {row.author_sub})
