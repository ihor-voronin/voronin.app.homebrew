"""`CatalogStore` on PostgreSQL: the table `catalog_entries` (migration 0004). Each method runs in its own transaction
on a connection from `connection` (a `ConnectionPool.connection` or any callable returning a committing context).

Search (see the spec, «Search»): with a query, a row matches when
  - its lemmas match: `search_lemmas @@` a `simple` tsquery of the query's lemmas, all of them, the last one also as a
    prefix (typing), lemma or word as typed — word forms («іскрою» → «іскра»);
  - or its words are similar: `q <% search_text` (pg_trgm word similarity ≥ `WORD_SIMILARITY`) — typos («іскар»);
  - or it contains the query: `search_text ILIKE '%q%'`, with `%`, `_` and `\\` escaped — substrings.
Order: `ts_rank` (word-form hits first), then `word_similarity`, then newest first. Without a query: newest first
(`published_at` DESC, then `entry_id` DESC). Every search is two statements (the page, then a count capped at
`MAX_PAGE` pages) after `SET LOCAL statement_timeout`, so no query can hold a connection for long.

Lemmas come from the app (`lemmas`, pymorphy3): the database needs no Ukrainian dictionary. Inside the tsvector and
tsquery a lemma's apostrophe is dropped («в'язень» → «вязень»: PostgreSQL's parser would split the word there); the
same on both sides, so it still matches.
"""

import math
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from homebrew.catalog.domain.catalog import MAX_PAGE, CatalogEntry, CatalogPage, CatalogQuery
from homebrew.catalog.infrastructure.lemmas import normalize

Lemmas = Callable[[str], list[str]]

#: The abuse guard of every catalog query (and the word-similarity threshold of `<%`, which defaults to 0.6: too
#: strict for one typo in a short Ukrainian word, «іскар» ~ «іскра» is 0.5).
WORD_SIMILARITY = 0.5
SEARCH_SETTINGS = (
    f"SET LOCAL statement_timeout = '2s'; SET LOCAL pg_trgm.word_similarity_threshold = {WORD_SIMILARITY}"
)
COLUMNS = (
    "entry_id, category, name_uk, name_en, facets, author_sub, show_author, latest_version, published_at, game_system"
)

#: Guarded: the row is written only while the entry is public, published at exactly this version and not archived
#: (a stale read never lists a non-public entry, nor rolls a row back to an older version); while it is not public,
#: any row it still has is deleted in the same statement. The entry's row is locked (FOR SHARE) for the statement, so
#: a visibility change committing alongside waits or is seen, even from another process; the author, the author's
#: choice to show their name and the kind come from it too, never from the caller's possibly older read.
#: A row goes only while its entry is not public, published and live (checked in the same statement, as the upsert
#: is): another process's reconcile, working from an older snapshot, never drops a row the app has just listed.
DELETE = """
DELETE FROM catalog_entries c WHERE c.entry_id = %s AND NOT EXISTS (
    SELECT FROM entries e
    WHERE e.id = c.entry_id AND e.visibility = 'public' AND e.latest_version >= 1 AND e.archived_at IS NULL
)
"""
UPSERT = """
WITH live AS (
    SELECT e.latest_version, e.author_sub, e.show_author, e.category FROM entries e
    WHERE e.id = %(id)s AND e.visibility = 'public' AND e.latest_version >= 1 AND e.archived_at IS NULL
    FOR SHARE
), gone AS (
    DELETE FROM catalog_entries WHERE entry_id = %(id)s AND NOT EXISTS (SELECT FROM live)
)
INSERT INTO catalog_entries (
    entry_id, category, name_uk, name_en, facets, author_sub, show_author, latest_version, published_at,
    game_system, search_text, search_lemmas, updated_at
)
SELECT %(id)s, live.category, %(name_uk)s, %(name_en)s, %(facets)s, live.author_sub, live.show_author,
       %(latest_version)s, %(published_at)s, %(game_system)s, %(search_text)s,
       setweight(to_tsvector('simple', %(lemmas)s), 'A') || setweight(to_tsvector('english', %(english)s), 'B'),
       now()
FROM live WHERE live.latest_version = %(latest_version)s
ON CONFLICT (entry_id) DO UPDATE SET
    category = EXCLUDED.category, name_uk = EXCLUDED.name_uk, name_en = EXCLUDED.name_en, facets = EXCLUDED.facets,
    author_sub = EXCLUDED.author_sub, show_author = EXCLUDED.show_author, latest_version = EXCLUDED.latest_version,
    published_at = EXCLUDED.published_at, game_system = EXCLUDED.game_system, search_text = EXCLUDED.search_text,
    search_lemmas = EXCLUDED.search_lemmas, updated_at = now()
WHERE catalog_entries.latest_version <= EXCLUDED.latest_version
"""


class PostgresCatalogStore:
    def __init__(self, connection: Callable[[], AbstractContextManager[psycopg.Connection]], lemmas: Lemmas) -> None:
        """`lemmas`: `homebrew.catalog.infrastructure.lemmas.lemmas` in production."""
        self._connection = connection
        self._lemmas = lemmas

    def upsert(self, entry: CatalogEntry) -> None:
        names = [entry.name_uk]
        if entry.name_en and normalize(entry.name_en) != normalize(entry.name_uk):
            names.append(entry.name_en)
        params = {
            "id": entry.entry_id,
            "name_uk": entry.name_uk,
            "name_en": entry.name_en,
            "facets": Jsonb(entry.facets),
            "latest_version": entry.latest_version,
            "published_at": entry.published_at,
            "game_system": entry.game_system,
            "search_text": " ".join(normalize(" ".join(names)).split()),
            "lemmas": " ".join(_lexeme(lemma) for lemma in self._lemmas(" ".join(names))),
            "english": entry.name_en or "",
        }
        with self._connection() as conn:
            conn.execute(UPSERT, params)

    def delete(self, entry_id: str) -> None:
        with self._connection() as conn:
            conn.execute(DELETE, (entry_id,))

    def ids(self) -> set[str]:
        with self._connection() as conn:
            return {row[0] for row in conn.execute("SELECT entry_id FROM catalog_entries").fetchall()}

    def reassign(self, from_sub: str, to_sub: str) -> None:
        with self._connection() as conn:
            conn.execute(
                "UPDATE catalog_entries SET author_sub = %s, updated_at = now() WHERE author_sub = %s",
                (to_sub, from_sub),
            )

    def is_empty(self) -> bool:
        with self._connection() as conn:
            return conn.execute("SELECT NOT EXISTS (SELECT FROM catalog_entries)").fetchone()[0]

    def search(self, query: CatalogQuery, page_size: int) -> CatalogPage:
        sql, count, params = search_sql(query, page_size, self._lemmas)
        with self._connection() as conn:
            conn.execute(SEARCH_SETTINGS)
            rows = conn.execute(sql, params).fetchall()
            total = conn.execute(count, params).fetchone()[0]
        return CatalogPage(
            items=[_entry(row) for row in rows],
            page=query.page,
            pages=max(1, math.ceil(total / page_size)),
            total=total,
        )

    def sitemap(self, offset: int, limit: int) -> list[tuple[str, datetime]]:
        with self._connection() as conn:
            conn.execute(SEARCH_SETTINGS)
            return [
                (row[0], row[1])
                for row in conn.execute(
                    "SELECT entry_id, published_at FROM catalog_entries "
                    "ORDER BY published_at DESC, entry_id DESC OFFSET %s LIMIT %s",
                    (offset, limit),
                ).fetchall()
            ]


def search_sql(query: CatalogQuery, page_size: int, lemmas: Lemmas) -> tuple[str, str, dict[str, Any]]:
    """The page's statement, the count's (matches counted up to `MAX_PAGE` pages: no page past that can be asked
    for) and their shared parameters; the query is lemmatized once. Public for the `EXPLAIN` test."""
    where, rank, params = _match(query, lemmas)
    page = (
        f"SELECT {COLUMNS} FROM catalog_entries WHERE {where} "
        f"ORDER BY {rank}published_at DESC, entry_id DESC LIMIT %(limit)s OFFSET %(offset)s"
    )
    count = f"SELECT count(*) FROM (SELECT FROM catalog_entries WHERE {where} LIMIT %(cap)s) AS hits"
    params |= {"limit": page_size, "offset": (query.page - 1) * page_size, "cap": MAX_PAGE * page_size}
    return page, count, params


def _match(query: CatalogQuery, lemmas: Lemmas) -> tuple[str, str, dict[str, Any]]:
    """`WHERE` conditions, the relevance part of `ORDER BY` (empty without a query) and their parameters."""
    conditions: list[str] = []
    params: dict[str, Any] = {}
    if query.kind:
        conditions.append("category = %(kind)s")
        params["kind"] = query.kind
    facets: dict[str, str | int] = {}
    if query.level is not None:
        facets["level"] = query.level
    if query.rarity:
        facets["rarity"] = query.rarity
    if facets:
        conditions.append("facets @> %(facets)s")
        params["facets"] = Jsonb(facets)

    text = " ".join(normalize(query.q or "").split())
    rank = ""
    if text:
        params["q"] = text
        params["like"] = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        found = ["%(q)s <%% search_text", "search_text ILIKE %(like)s ESCAPE '\\'"]
        rank = "word_similarity(%(q)s, search_text) DESC, "
        tsquery = _tsquery(lemmas(text), text)
        if tsquery:
            params["tsquery"] = tsquery
            found.insert(0, "search_lemmas @@ to_tsquery('simple', %(tsquery)s)")
            rank = "ts_rank(search_lemmas, to_tsquery('simple', %(tsquery)s)) DESC, " + rank
        conditions.append("(" + " OR ".join(found) + ")")
    return " AND ".join(conditions) or "TRUE", rank, params


def _tsquery(query_lemmas: list[str], text: str) -> str:
    """Every lemma (AND); the last word also as a prefix, as its lemma or as typed («вогн» → `'вогн':*`)."""
    words = [_lexeme(lemma) for lemma in query_lemmas]
    words = [word for word in words if word]
    if not words:
        return ""
    typed = _lexeme(text.rsplit(maxsplit=1)[-1])
    last = {words[-1], typed} - {""}
    prefix = " | ".join(f"{_quoted(word)}:*" for word in sorted(last))
    return " & ".join([*(_quoted(word) for word in words[:-1]), f"({prefix})"])


def _lexeme(word: str) -> str:
    """A lemma as stored in the tsvector: letters and digits only (the apostrophe dropped)."""
    return "".join(ch for ch in word if ch.isalnum())


def _quoted(lexeme: str) -> str:
    return "'" + lexeme.replace("\\", "\\\\").replace("'", "''") + "'"


def _entry(row: tuple) -> CatalogEntry:
    entry_id, category, name_uk, name_en, facets, author_sub, show_author, latest_version, published_at, system = row
    return CatalogEntry(
        entry_id=entry_id,
        category=category,
        name_uk=name_uk,
        name_en=name_en,
        facets=dict(facets),
        author_sub=author_sub,
        show_author=show_author,
        latest_version=latest_version,
        published_at=published_at,
        game_system=system,
    )
