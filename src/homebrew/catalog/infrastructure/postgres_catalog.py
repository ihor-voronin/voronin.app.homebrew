"""`CatalogStore` on PostgreSQL: the table `catalog_entries` (migration 0004). Each method runs in its own transaction
on a connection from `connection` (a `ConnectionPool.connection` or any callable returning a committing context).

Search (see the spec, «Search»): with a query, a row matches when
  - its lemmas match: `search_lemmas @@` a `simple` tsquery of the query's lemmas, all of them, the last one also as a
    prefix (typing), lemma or word as typed — word forms («іскрою» → «іскра»);
  - or its words are similar: `q <% search_text` (pg_trgm word similarity ≥ `WORD_SIMILARITY`) — typos («іскар»);
  - or it contains the query: `search_text ILIKE '%q%'`, with `%`, `_` and `\\` escaped — substrings.
Filters: `kind` exactly, `source` and `system` on the row's columns (`OPEN`; a NULL `game_system` is the 2014 rules),
`author` through `catalog_author_handles` (migration 0009: the handle's UNIQUE index gives the sub, then
`author_sub = … AND show_author`), and every other one as
`facets @> {…}` (the spell level, the rarity, the effect and kind facets: `CatalogQuery.facets`), served by the GIN
index `catalog_entries_facets_idx` (migration 0008).
With `in_text` a row also matches when its description's lemmas match the same tsquery (`text_lemmas`; no trigrams:
a description is long), and every name match comes before every description-only match.
Order (`sort`): `new` is `ts_rank` (word-form hits first), then `word_similarity`, then newest first (without a
query: newest first, `published_at` DESC, then `entry_id` DESC); `name` is the Ukrainian alphabet (`NAME_ORDER`), then
`entry_id`; `popular` is `POPULAR` DESC (fewer than 5 players: 0), then newest first. Every search is two statements
(the page, then a count capped at `MAX_PAGE` pages) after `SET LOCAL statement_timeout`, so no query can hold a
connection for long. `in_text` without a query changes nothing.

`library_count` is counted from the library's table `library_saves` (read only, as the guard reads `entries`): its
rows of anyone but the entry's author. The library never saves an author's own entry, but an account merge can leave
an author holding a save of their own entry: it does not count.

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

from homebrew.catalog.domain.authors import new_handle as random_handle
from homebrew.catalog.domain.catalog import (
    ADDED_SHOWN_FROM,
    MAX_PAGE,
    READ_REVISION,
    CatalogEntry,
    CatalogPage,
    CatalogQuery,
)
from homebrew.catalog.domain.effect_facets import READ_KEYS
from homebrew.catalog.domain.kind_facets import USER_SYSTEM
from homebrew.catalog.infrastructure.lemmas import normalize
from homebrew.shared.system_authors import OPEN_MATERIALS_SUB

Lemmas = Callable[[str], list[str]]

#: The abuse guard of every catalog query (and the word-similarity threshold of `<%`, which defaults to 0.6: too
#: strict for one typo in a short Ukrainian word, «іскар» ~ «іскра» is 0.5).
WORD_SIMILARITY = 0.5
SEARCH_SETTINGS = (
    f"SET LOCAL statement_timeout = '2s'; SET LOCAL pg_trgm.word_similarity_threshold = {WORD_SIMILARITY}"
)
#: The last one is the author's handle while the row shows its author (else NULL).
COLUMNS = (
    "entry_id, category, name_uk, name_en, facets, author_sub, show_author, latest_version, published_at, "
    "game_system, library_count, CASE WHEN show_author THEN "
    "(SELECT h.handle FROM catalog_author_handles h WHERE h.sub = catalog_entries.author_sub) END"
)
#: The Ukrainian alphabet on the database's code-point collation (`C.UTF-8`, where «ґ», «є», «і», «ї» come after
#: «я»): apostrophes dropped, lowercased, and «ґ», «є», «і», «ї» put right after «г», «е», «и», «і» as that letter
#: followed by U+04FF, the last Cyrillic code point (so «гя» < «ґа» < «да»). The in-memory store's `name_key` is the
#: same key.
NAME_ORDER = (
    "replace(replace(replace(replace(translate(lower(name_uk), 'ʼ’''', ''), "
    "'ґ', 'гӿ'), 'є', 'еӿ'), 'ї', 'иӿӿ'), 'і', 'иӿ'), entry_id"
)
#: «Найчастіше додають»: the number of players, a number below `ADDED_SHOWN_FROM` as 0 (the order must not tell one
#: player's save). Migration 0007's index `catalog_entries_popular_idx` is on this very expression (a test keeps
#: them equal).
POPULAR = f"(CASE WHEN library_count >= {ADDED_SHOWN_FROM} THEN library_count ELSE 0 END)"
#: An open material (`kind_facets.source_of`): its author is the system author, or it has a game system (only an
#: import sets one). `source=players` is its negation; neither column is NULL-ambiguous (`author_sub` is NOT NULL).
OPEN = "(game_system IS NOT NULL OR author_sub = %(open_author)s)"
#: How many players other than the author hold an entry: `{id}` and `{author}` are its id and author's columns.
COUNT = "(SELECT count(*) FROM library_saves s WHERE s.entry_id = {id} AND s.sub <> {author})"

#: An author's handle (decision D3): made by the first upsert of a row of theirs that shows the author (`handle`
#: below: the author and the choice come from `entries`, the token from the app's `new_handle`), kept for good: an
#: author who has one keeps it, and a token someone has already is dropped (`ON CONFLICT DO NOTHING` on either key),
#: so a handle never names two authors; the next write draws another. `reassign` gives the merge's target one the
#: same way (`ENSURE_HANDLE`).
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
#: What a full read makes (the description's lemmas, the effect facets, `read_rev`): written when the caller read the
#: version whole (`has_text`); else kept while the version stays (of the facets: the row's `READ_KEYS`, under the
#: caller's own keys, which win),
#: and none for another version (NULL lemmas and revision: not searchable, no effect facets until a refresh, see
#: `unread`). The library count is the library's now, whatever the caller passed.
UPSERT = f"""
WITH live AS (
    SELECT e.latest_version, e.author_sub, e.show_author, e.category FROM entries e
    WHERE e.id = %(id)s AND e.visibility = 'public' AND e.latest_version >= 1 AND e.archived_at IS NULL
    FOR SHARE
), gone AS (
    DELETE FROM catalog_entries WHERE entry_id = %(id)s AND NOT EXISTS (SELECT FROM live)
), handle AS (
    INSERT INTO catalog_author_handles (sub, handle)
    SELECT live.author_sub, %(handle)s FROM live WHERE live.show_author
    ON CONFLICT DO NOTHING
)
INSERT INTO catalog_entries (
    entry_id, category, name_uk, name_en, facets, author_sub, show_author, latest_version, published_at,
    game_system, search_text, search_lemmas, text_lemmas, read_rev, library_count, updated_at
)
SELECT %(id)s, live.category, %(name_uk)s, %(name_en)s, %(facets)s, live.author_sub, live.show_author,
       %(latest_version)s, %(published_at)s, %(game_system)s, %(search_text)s,
       setweight(to_tsvector('simple', %(lemmas)s), 'A') || setweight(to_tsvector('english', %(english)s), 'B'),
       CASE WHEN %(has_text)s THEN strip(to_tsvector('simple', %(text_lemmas)s)) END,
       CASE WHEN %(has_text)s THEN %(read_rev)s::smallint END,
       {COUNT.format(id="%(id)s", author="live.author_sub")},
       now()
FROM live WHERE live.latest_version = %(latest_version)s
ON CONFLICT (entry_id) DO UPDATE SET
    category = EXCLUDED.category, name_uk = EXCLUDED.name_uk, name_en = EXCLUDED.name_en,
    facets = CASE
        WHEN NOT %(has_text)s AND catalog_entries.latest_version = EXCLUDED.latest_version
        THEN (
            SELECT coalesce(jsonb_object_agg(f.key, f.value), '{{}}') FROM jsonb_each(catalog_entries.facets) AS f
            WHERE f.key = ANY(%(read_keys)s)
        ) || EXCLUDED.facets
        ELSE EXCLUDED.facets
    END,
    author_sub = EXCLUDED.author_sub, show_author = EXCLUDED.show_author, latest_version = EXCLUDED.latest_version,
    published_at = EXCLUDED.published_at, game_system = EXCLUDED.game_system, search_text = EXCLUDED.search_text,
    search_lemmas = EXCLUDED.search_lemmas,
    text_lemmas = CASE
        WHEN %(has_text)s THEN EXCLUDED.text_lemmas
        WHEN catalog_entries.latest_version = EXCLUDED.latest_version THEN catalog_entries.text_lemmas
    END,
    read_rev = CASE
        WHEN %(has_text)s THEN EXCLUDED.read_rev
        WHEN catalog_entries.latest_version = EXCLUDED.latest_version THEN catalog_entries.read_rev
    END,
    library_count = EXCLUDED.library_count, updated_at = now()
WHERE catalog_entries.latest_version <= EXCLUDED.latest_version
"""
ENSURE_HANDLE = """
INSERT INTO catalog_author_handles (sub, handle)
SELECT %(sub)s, %(handle)s WHERE EXISTS (SELECT FROM catalog_entries WHERE author_sub = %(sub)s AND show_author)
ON CONFLICT DO NOTHING
"""
#: The rows not read whole at this `READ_REVISION` (`text_lemmas` and `read_rev` are written together).
UNREAD = "SELECT entry_id FROM catalog_entries WHERE text_lemmas IS NULL OR read_rev IS DISTINCT FROM %s"
RECOUNT = (
    f"UPDATE catalog_entries c SET library_count = {COUNT.format(id='c.entry_id', author='c.author_sub')} "
    "WHERE c.entry_id = %s"
)
#: Every row at once, writing only the rows whose number changed (it runs at every start).
RECOUNT_ALL = """
UPDATE catalog_entries c SET library_count = counted.n
FROM (
    SELECT e.entry_id, count(s.sub) AS n FROM catalog_entries e
    LEFT JOIN library_saves s ON s.entry_id = e.entry_id AND s.sub <> e.author_sub
    GROUP BY e.entry_id
) AS counted
WHERE counted.entry_id = c.entry_id AND c.library_count <> counted.n
"""


class PostgresCatalogStore:
    def __init__(
        self,
        connection: Callable[[], AbstractContextManager[psycopg.Connection]],
        lemmas: Lemmas,
        new_handle: Callable[[], str] = random_handle,
    ) -> None:
        """`lemmas`: `homebrew.catalog.infrastructure.lemmas.lemmas` in production. `new_handle`: where authors'
        handles come from (tests may force a collision)."""
        self._connection = connection
        self._lemmas = lemmas
        self._new_handle = new_handle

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
            "has_text": entry.text_uk is not None,
            "read_rev": READ_REVISION,
            "read_keys": list(READ_KEYS),
            "text_lemmas": self._text_lemmas(entry.text_uk or ""),
            "handle": self._new_handle(),
        }
        with self._connection() as conn:
            conn.execute(UPSERT, params)

    def delete(self, entry_id: str) -> None:
        with self._connection() as conn:
            conn.execute(DELETE, (entry_id,))

    def recount(self, entry_id: str) -> None:
        with self._connection() as conn:
            conn.execute(RECOUNT, (entry_id,))

    def recount_all(self) -> None:
        with self._connection() as conn:
            conn.execute(RECOUNT_ALL)

    def unread(self) -> set[str]:
        with self._connection() as conn:
            return {row[0] for row in conn.execute(UNREAD, (READ_REVISION,))}

    def _text_lemmas(self, text: str) -> str:
        """Each lemma of the description once (a tsvector without positions needs no repeats). The words are made
        unique before the analyzer sees them, so a long description costs its vocabulary, not its length."""
        words = " ".join(dict.fromkeys(normalize(text).split()))
        return " ".join(sorted({_lexeme(lemma) for lemma in self._lemmas(words)} - {""}))

    def ids(self) -> set[str]:
        with self._connection() as conn:
            return {row[0] for row in conn.execute("SELECT entry_id FROM catalog_entries").fetchall()}

    def reassign(self, from_sub: str, to_sub: str) -> None:
        with self._connection() as conn:
            conn.execute(
                "UPDATE catalog_entries SET author_sub = %s, updated_at = now() WHERE author_sub = %s",
                (to_sub, from_sub),
            )
            conn.execute(ENSURE_HANDLE, {"sub": to_sub, "handle": self._new_handle()})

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
    where, by_name, relevance, params = _match(query, lemmas)
    order = [f"({by_name}) DESC"] if by_name else []
    if query.sort == "name":
        order.append(NAME_ORDER)
    elif query.sort == "popular":
        order += [f"{POPULAR} DESC", "published_at DESC", "entry_id DESC"]
    else:
        order += [*relevance, "published_at DESC", "entry_id DESC"]
    page = (
        f"SELECT {COLUMNS} FROM catalog_entries WHERE {where} "
        f"ORDER BY {', '.join(order)} LIMIT %(limit)s OFFSET %(offset)s"
    )
    count = f"SELECT count(*) FROM (SELECT FROM catalog_entries WHERE {where} LIMIT %(cap)s) AS hits"
    params |= {"limit": page_size, "offset": (query.page - 1) * page_size, "cap": MAX_PAGE * page_size}
    return page, count, params


def _match(query: CatalogQuery, lemmas: Lemmas) -> tuple[str, str | None, list[str], dict[str, Any]]:
    """`WHERE` conditions; the name match when descriptions are searched too (to put name matches first; else
    `None`); the relevance terms of `ORDER BY` (none without a query); their parameters."""
    conditions: list[str] = []
    params: dict[str, Any] = {}
    if query.kind:
        conditions.append("category = %(kind)s")
        params["kind"] = query.kind
    facets = query.facets()
    if facets:
        conditions.append("facets @> %(facets)s")
        params["facets"] = Jsonb(facets)
    if query.system is not None:
        conditions.append("coalesce(game_system, %(user_system)s) = %(system)s")
        params |= {"system": query.system, "user_system": USER_SYSTEM}
    if query.source is not None:  # a source neither store knows matches nothing, as `CatalogQuery.admits` says
        conditions.append({"open": OPEN, "players": f"NOT {OPEN}"}.get(query.source, "false"))
        params["open_author"] = OPEN_MATERIALS_SUB
    if query.author is not None:  # an unknown handle gives NULL: nothing matches
        conditions.append(
            "author_sub = (SELECT h.sub FROM catalog_author_handles h WHERE h.handle = %(author)s) AND show_author"
        )
        params["author"] = query.author

    text = " ".join(normalize(query.q or "").split())
    by_name: str | None = None
    rank: list[str] = []
    if text:
        params["q"] = text
        params["like"] = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        found = ["%(q)s <%% search_text", "search_text ILIKE %(like)s ESCAPE '\\'"]
        rank = ["word_similarity(%(q)s, search_text) DESC"]
        tsquery = _tsquery(lemmas(text), text)
        if tsquery:
            params["tsquery"] = tsquery
            found.insert(0, "search_lemmas @@ to_tsquery('simple', %(tsquery)s)")
            rank.insert(0, "ts_rank(search_lemmas, to_tsquery('simple', %(tsquery)s)) DESC")
            if query.in_text:
                by_name = " OR ".join(found)
                found.append("text_lemmas @@ to_tsquery('simple', %(tsquery)s)")
        conditions.append("(" + " OR ".join(found) + ")")
    return " AND ".join(conditions) or "TRUE", by_name, rank, params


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
    entry_id, category, name_uk, name_en, facets, author_sub, show_author, latest_version, published_at = row[:9]
    system, library_count, handle = row[9:]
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
        library_count=library_count,
        author_handle=handle,
    )
