"""`EntryStore` on PostgreSQL (psycopg 3). Each method runs in its own transaction on a connection from
`connection`: a `ConnectionPool.connection` or any callable returning a connection context manager that commits
on exit (`lambda: psycopg.connect(url)`)."""

from collections.abc import Callable, Collection, Iterator
from contextlib import AbstractContextManager, contextmanager, nullcontext
from dataclasses import replace
from datetime import datetime
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.effects import MECHANICS_SLICE_KEYS, SLICE_KEYS
from homebrew.authoring.domain.entry import (
    DraftHash,
    EntrySource,
    EntrySummary,
    EntryVersion,
    HomebrewEntry,
    PublicEntry,
    Visibility,
)
from homebrew.authoring.domain.errors import StaleDraft, VersionConflict

ENTRY_COLUMNS = (
    "id, author_sub, category, visibility, show_author, draft, draft_rev, latest_version, forked_from, archived_at, "
    "created_at"
)
VERSION_COLUMNS = "entry_id, n, compendium, mechanics, hash, published_at"
#: `EntrySource` in its field order (`entry_sources`, with `entry_id` and `imported_at` besides).
SOURCE_COLUMNS = "source_key, document_key, document_title, publisher, authors, game_system, license, url"
#: `EntrySummary` in its field order: names are picked out of the jsonb in SQL, so no draft or version body leaves
#: the database. The latest version is the row `n = latest_version` (`add_version` moves both together). The stored
#: draft hash counts only for the current draft revision and the running build (the first parameter); else NULL.
SUMMARY = (
    "SELECT e.id, e.author_sub, e.category, e.visibility, e.show_author, e.draft_rev, e.latest_version, "
    "e.forked_from, e.archived_at, e.created_at, e.draft->>'name_uk', "
    "CASE WHEN e.draft_hash_rev = e.draft_rev AND e.draft_hash_build = %s THEN e.draft_hash END, "
    "v.compendium->>'name_uk', v.hash "
    "FROM entries e LEFT JOIN entry_versions v ON v.entry_id = e.id AND v.n = e.latest_version "
)
#: Every character Python's `str.isspace()` counts, so what `str.strip()` removes (`effects_slice`'s blank text):
#: PostgreSQL's `btrim` trims only spaces and its `[:space:]` misses U+001C-U+001F (and follows the locale), so
#: the class is spelled out.
BLANK = (
    "\t\n\x0b\x0c\r\x1c\x1d\x1e\x1f \x85\xa0\u1680"
    + "".join(map(chr, range(0x2000, 0x200B)))
    + "\u2028\u2029\u202f\u205f\u3000"
)
#: A character that is not `BLANK`, as a regex both PostgreSQL and Python's `re` read (`\uXXXX` escapes).
NOT_BLANK = "[^" + "".join(f"\\u{ord(char):04x}" for char in BLANK) + "]"
#: How much of a spell's `casting_time` `PUBLIC` picks: the catalog reads it by its prefix (decision D4), so a
#: reaction's trigger stays in the database.
CAST_PREFIX = 32
#: `PublicEntry`: the latest version's names and facet fields picked out of its jsonb in SQL (never a body). A
#: public entry is listed only with a published version and while not archived. A feat's `prerequisite` is whether
#: its text is not blank (`NOT_BLANK`, as Python's `strip()` says), never the text.
PUBLIC = (
    "SELECT e.id, e.author_sub, e.category, e.show_author, e.latest_version, v.published_at, "
    "v.compendium->>'name_uk', v.compendium->>'name_en', "
    "v.compendium->'data'->>'level', v.compendium->'data'->>'school', "
    "v.compendium->'data'->>'rarity', v.compendium->'data'->>'item_type', s.game_system, "
    "v.compendium->'data'->>'class', v.compendium->'data'->>'subrace_of', "
    "v.compendium->'data'->'homebrew'->>'format', "
    "v.compendium->'data'->'classes', v.compendium->'data'->'ritual', v.compendium->'data'->'concentration', "
    "v.compendium->'data'->>'size', v.compendium->'data'->>'speed', "
    "coalesce(jsonb_typeof(v.compendium->'data'->'prerequisite') = 'string' "
    f"AND v.compendium->'data'->>'prerequisite' ~ '{NOT_BLANK}', false), "
    "v.compendium->'data'->'feature_type', "
    f"left(v.compendium->'data'->>'casting_time', {CAST_PREFIX}) "
    "FROM entries e JOIN entry_versions v ON v.entry_id = e.id AND v.n = e.latest_version "
    "LEFT JOIN entry_sources s ON s.entry_id = e.id "
    "WHERE e.visibility = 'public' AND e.latest_version >= 1 AND e.archived_at IS NULL "
)
#: What the catalog's effect facets read of a record (`effects.effects_slice`, built here in SQL): the `data` keys
#: `SLICE_KEYS` (JSON null when missing), per feature in order, its block and whether its text is not blank
#: (`features`), never the features' texts themselves, and the version's mechanics keys `MECHANICS_SLICE_KEYS`
#: (`mechanics`, JSON null when missing).
FEATURES = "v.compendium->'data'->'homebrew'->'features'"
EFFECTS_SLICE = (
    "jsonb_build_object("
    + ", ".join(f"'{key}', v.compendium->'data'->'{key}'" for key in SLICE_KEYS)
    + ", 'features', (SELECT coalesce(jsonb_agg(jsonb_build_object('effects', f.value->'effects', 'has_text', "
    f"coalesce(jsonb_typeof(f.value->'text') = 'string' AND f.value->>'text' ~ '{NOT_BLANK}', false)) "
    "ORDER BY f.n), '[]') "
    f"FROM jsonb_array_elements(CASE WHEN jsonb_typeof({FEATURES}) = 'array' THEN {FEATURES} ELSE '[]' END) "
    "WITH ORDINALITY AS f (value, n)), 'mechanics', jsonb_build_object("
    + ", ".join(f"'{key}', v.mechanics->'{key}'" for key in MECHANICS_SLICE_KEYS)
    + "))"
)
#: `PUBLIC`, then the latest version's description and its effects' slice: one entry only (`public_entry`), never the
#: whole list.
PUBLIC_ONE = PUBLIC.replace(" FROM entries e ", f", v.compendium->>'text_uk', {EFFECTS_SLICE} FROM entries e ", 1)
#: The names of the latest version of the public, published, live entries of one category (`public_names`).
PUBLIC_NAMES = (
    "SELECT e.id, v.compendium->>'name_uk', v.compendium->>'name_en' "
    "FROM entries e JOIN entry_versions v ON v.entry_id = e.id AND v.n = e.latest_version "
    "WHERE e.category = %s AND e.visibility = 'public' AND e.latest_version >= 1 AND e.archived_at IS NULL "
    "ORDER BY e.id"
)
#: The key of a category's name lock (`name_lock`): a transaction-level advisory lock on its `hashtext`.
NAME_LOCK = "homebrew-names:"
#: The facet keys each category has: facet name -> key (path) in the record's `data`, in `PUBLIC`'s order. A
#: species' or subclass' parent and the builder's format are what dnd's catalog lists (`PublishingService.catalog`);
#: the rest are what the catalog's filters read (`catalog.domain.kind_facets`), as the record has them, but a feat's
#: `prerequisite` is whether it has one (a bool, never missing) and a spell's `casting_time` its first `CAST_PREFIX`
#: characters (both computed in `PUBLIC`).
FACET_KEYS = {
    "spell": {
        "level": "level",
        "school": "school",
        "classes": "classes",
        "ritual": "ritual",
        "concentration": "concentration",
        "casting_time": "casting_time",
    },
    "item": {"rarity": "rarity", "type": "item_type"},
    "species": {"subrace_of": "subrace_of", "format": "homebrew.format", "size": "size", "speed": "speed"},
    "subclass": {"class": "class", "format": "homebrew.format"},
    "feat": {"prerequisite": "prerequisite"},
    "optionalfeature": {"feature_type": "feature_type"},
}
#: Facets that are whole numbers (jsonb's `->>` gives text); `JSON_FACETS` are picked with `->`, as their JSON value
#: (a list, a bool), the others with `->>`, as text.
INT_FACETS = frozenset({"level", "format", "speed"})
JSON_FACETS = frozenset({"classes", "ritual", "concentration", "feature_type"})
#: The facet names of `PUBLIC`'s columns after the names (and `game_system`, the 13th column).
PICKED = (
    "level",
    "school",
    "rarity",
    "type",
    "class",
    "subrace_of",
    "format",
    "classes",
    "ritual",
    "concentration",
    "size",
    "speed",
    "prerequisite",
    "feature_type",
    "casting_time",
)


class PostgresEntryStore:
    def __init__(self, connection: Callable[[], AbstractContextManager[psycopg.Connection]]) -> None:
        self._connection = connection

    def create(self, entry: HomebrewEntry, draft_hash: DraftHash | None = None) -> None:
        with self._connection() as conn:
            _insert_entry(conn, entry, draft_hash)

    def create_imported(
        self, entry: HomebrewEntry, draft_hash: DraftHash | None, source: EntrySource, imported_at: datetime
    ) -> None:
        with self._connection() as conn:  # one transaction: the entry never exists without its provenance
            _insert_entry(conn, entry, draft_hash)
            conn.execute(
                f"INSERT INTO entry_sources (entry_id, {SOURCE_COLUMNS}, imported_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (entry.id, *_source_values(source), imported_at),
            )

    def entry_for_source(self, source_key: str) -> str | None:
        with self._connection() as conn:
            row = conn.execute("SELECT entry_id FROM entry_sources WHERE source_key = %s", (source_key,)).fetchone()
        return row[0] if row else None

    def source_keys_of(self, document_key: str) -> list[str]:
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT source_key FROM entry_sources WHERE document_key = %s ORDER BY source_key", (document_key,)
            ).fetchall()
        return [row[0] for row in rows]

    def source(self, entry_id: str) -> EntrySource | None:
        with self._connection() as conn:
            row = conn.execute(
                f"SELECT {SOURCE_COLUMNS} FROM entry_sources WHERE entry_id = %s", (str(entry_id),)
            ).fetchone()
        return EntrySource(*row) if row else None

    def save_source(self, entry_id: str, source: EntrySource, imported_at: datetime) -> None:
        with self._connection() as conn:
            conn.execute(
                f"INSERT INTO entry_sources (entry_id, {SOURCE_COLUMNS}, imported_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (entry_id) DO UPDATE SET source_key = EXCLUDED.source_key, "
                "document_key = EXCLUDED.document_key, document_title = EXCLUDED.document_title, "
                "publisher = EXCLUDED.publisher, authors = EXCLUDED.authors, game_system = EXCLUDED.game_system, "
                "license = EXCLUDED.license, url = EXCLUDED.url, imported_at = EXCLUDED.imported_at",
                (str(entry_id), *_source_values(source), imported_at),
            )

    def origin_source(self, entry_id: str, max_hops: int) -> EntrySource | None:
        with self._connection() as conn:
            row = conn.execute(ORIGIN_SOURCE, {"id": str(entry_id), "max_hops": max_hops}).fetchone()
        return EntrySource(*row) if row else None

    def credits(self, ids: list[str], max_hops: int) -> dict[str, tuple[EntrySource | None, EntrySource | None]]:
        if not ids:
            return {}
        wanted = [str(entry_id) for entry_id in ids]
        with self._connection() as conn:
            sources = conn.execute(
                f"SELECT entry_id, {SOURCE_COLUMNS} FROM entry_sources WHERE entry_id = ANY(%s)", (wanted,)
            ).fetchall()
            origins = conn.execute(ORIGIN_SOURCES, {"ids": wanted, "max_hops": max_hops}).fetchall()
        found: dict[str, tuple[EntrySource | None, EntrySource | None]] = {
            row[0]: (EntrySource(*row[1:]), None) for row in sources
        }
        for row in origins:
            found[row[0]] = (found.get(row[0], (None, None))[0], EntrySource(*row[1:]))
        return found

    def get(self, entry_id: str) -> HomebrewEntry | None:
        with self._connection() as conn:
            row = conn.execute(f"SELECT {ENTRY_COLUMNS} FROM entries WHERE id = %s", (str(entry_id),)).fetchone()
        return _entry(row) if row else None

    def save_draft(self, entry_id: str, draft: Draft, expected_rev: int, draft_hash: DraftHash | None = None) -> int:
        value, _, build = _hash_columns(draft_hash, 0)
        with self._connection() as conn:
            row = conn.execute(
                # The right-hand sides read the row as it was: the hash is for the revision this sets.
                "UPDATE entries SET draft = %s, draft_rev = draft_rev + 1, draft_hash = %s, "
                "draft_hash_rev = draft_rev + 1, draft_hash_build = %s, updated_at = now() "
                "WHERE id = %s AND draft_rev = %s RETURNING draft_rev",
                (Jsonb(draft.to_json()), value, build, str(entry_id), expected_rev),
            ).fetchone()
        if row is None:
            raise StaleDraft(entry_id, expected_rev)
        return row[0]

    def set_draft_hash(self, entry_id: str, draft_rev: int, draft_hash: DraftHash) -> None:
        with self._connection() as conn:
            conn.execute(
                "UPDATE entries SET draft_hash = %s, draft_hash_rev = draft_rev, draft_hash_build = %s "
                "WHERE id = %s AND draft_rev = %s",
                (draft_hash.value, draft_hash.build, str(entry_id), draft_rev),
            )

    def summaries_by_author(self, sub: str, build: str) -> list[EntrySummary]:
        with self._connection() as conn:
            rows = conn.execute(
                SUMMARY + "WHERE e.author_sub = %s AND e.archived_at IS NULL ORDER BY e.created_at, e.id",
                (build, sub),
            ).fetchall()
        return [EntrySummary(*row) for row in rows]

    def summaries(self, ids: list[str], build: str) -> list[EntrySummary]:
        if not ids:
            return []
        with self._connection() as conn:
            rows = conn.execute(SUMMARY + "WHERE e.id = ANY(%s)", (build, [str(i) for i in ids])).fetchall()
        return [EntrySummary(*row) for row in rows]

    def public_entries(self, categories: Collection[str] | None = None) -> list[PublicEntry]:
        where, params = ("", ()) if categories is None else ("AND e.category = ANY(%s) ", (list(categories),))
        with self._connection() as conn:
            rows = conn.execute(PUBLIC + where + "ORDER BY v.published_at DESC, e.id", params).fetchall()
        return [_public(row) for row in rows]

    def public_entries_after(self, after: str | None, limit: int) -> list[PublicEntry]:
        with self._connection() as conn:
            rows = conn.execute(PUBLIC + "AND e.id > %s ORDER BY e.id LIMIT %s", (after or "", limit)).fetchall()
        return [_public(row) for row in rows]

    def public_entry(self, entry_id: str) -> PublicEntry | None:
        with self._connection() as conn:
            row = conn.execute(PUBLIC_ONE + "AND e.id = %s", (str(entry_id),)).fetchone()
        if row is None:
            return None
        return replace(_public(row[:-2]), text_uk=row[-2] or "", effects_record=_effects_record(row[-1]))

    def public_names(self, category: str) -> list[tuple[str, str, str | None]]:
        with self._connection() as conn:
            rows = conn.execute(PUBLIC_NAMES, (category,)).fetchall()
        return [(row[0], row[1], row[2]) for row in rows]

    @contextmanager
    def name_lock(self, category: str) -> Iterator["PostgresEntryStore"]:
        """`pg_advisory_xact_lock` of `NAME_LOCK || category`, taken first in the transaction and held until it
        ends: the second holder waits, then reads what the first committed (READ COMMITTED reads per statement)."""
        with self._connection() as conn, conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (NAME_LOCK + category,))
            yield PostgresEntryStore(lambda: nullcontext(conn))

    def versions_of(self, wanted: list[tuple[str, int]]) -> list[EntryVersion]:
        if not wanted:
            return []
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT v.entry_id, v.n, v.compendium, v.mechanics, v.hash, v.published_at "
                "FROM unnest(%s::text[], %s::integer[]) AS w (entry_id, n) "
                "JOIN entry_versions v ON v.entry_id = w.entry_id AND v.n = w.n",
                ([str(entry_id) for entry_id, _ in wanted], [n for _, n in wanted]),
            ).fetchall()
        return [EntryVersion(*row) for row in rows]

    def add_version(self, version: EntryVersion) -> None:
        with self._connection() as conn:
            bumped = conn.execute(
                "UPDATE entries SET latest_version = %s, updated_at = now() "
                "WHERE id = %s AND latest_version = %s RETURNING id",
                (version.n, version.entry_id, version.n - 1),
            ).fetchone()
            if bumped is None:
                raise VersionConflict(version.entry_id, version.n)
            conn.execute(
                f"INSERT INTO entry_versions ({VERSION_COLUMNS}) VALUES (%s, %s, %s, %s, %s, %s)",
                (
                    version.entry_id,
                    version.n,
                    Jsonb(version.compendium),
                    None if version.mechanics is None else Jsonb(version.mechanics),
                    version.hash,
                    version.published_at,
                ),
            )

    def latest(self, entry_id: str) -> EntryVersion | None:
        with self._connection() as conn:
            row = conn.execute(
                f"SELECT {VERSION_COLUMNS} FROM entry_versions WHERE entry_id = %s ORDER BY n DESC LIMIT 1",
                (str(entry_id),),
            ).fetchone()
        return EntryVersion(*row) if row else None

    def version(self, entry_id: str, n: int) -> EntryVersion | None:
        with self._connection() as conn:
            row = conn.execute(
                f"SELECT {VERSION_COLUMNS} FROM entry_versions WHERE entry_id = %s AND n = %s",
                (str(entry_id), n),
            ).fetchone()
        return EntryVersion(*row) if row else None

    def set_sharing(self, entry_id: str, visibility: Visibility, show_author: bool) -> None:
        with self._connection() as conn:
            conn.execute(
                "UPDATE entries SET visibility = %s, show_author = %s, updated_at = now() WHERE id = %s",
                (visibility.value, show_author, str(entry_id)),
            )

    def archive(self, entry_id: str, now: datetime) -> None:
        with self._connection() as conn:
            conn.execute("UPDATE entries SET archived_at = %s, updated_at = now() WHERE id = %s", (now, str(entry_id)))

    def count_by_author(self, sub: str) -> int:
        with self._connection() as conn:
            return conn.execute(
                "SELECT count(*) FROM entries WHERE author_sub = %s AND archived_at IS NULL", (sub,)
            ).fetchone()[0]

    def created_since(self, sub: str, since: datetime) -> int:
        with self._connection() as conn:
            return conn.execute(
                "SELECT count(*) FROM entries WHERE author_sub = %s AND created_at >= %s", (sub, since)
            ).fetchone()[0]

    def published_since(self, sub: str, since: datetime) -> int:
        with self._connection() as conn:
            return conn.execute(
                "SELECT count(*) FROM entry_versions v JOIN entries e ON e.id = v.entry_id "
                "WHERE e.author_sub = %s AND v.published_at >= %s",
                (sub, since),
            ).fetchone()[0]

    def reassign(self, from_sub: str, to_sub: str) -> None:
        with self._connection() as conn:
            conn.execute(
                "UPDATE entries SET author_sub = %s, updated_at = now() WHERE author_sub = %s", (to_sub, from_sub)
            )


#: The nearest imported ancestor's provenance: walk `forked_from` from the entry's parent, at most `max_hops` steps,
#: never revisiting an entry (`path`), and take the closest one that has an `entry_sources` row.
ORIGIN_SOURCE = (
    "WITH RECURSIVE chain (id, hops, path) AS ("
    " SELECT e.forked_from, 1, ARRAY[e.id] FROM entries e WHERE e.id = %(id)s AND e.forked_from IS NOT NULL"
    " UNION ALL"
    " SELECT e.forked_from, c.hops + 1, c.path || e.id FROM chain c JOIN entries e ON e.id = c.id"
    " WHERE e.forked_from IS NOT NULL AND c.hops < %(max_hops)s AND NOT e.id = ANY(c.path)"
    ") "
    f"SELECT {', '.join(f's.{column}' for column in SOURCE_COLUMNS.split(', '))} "
    "FROM chain c JOIN entry_sources s ON s.entry_id = c.id "
    "WHERE NOT c.id = ANY(c.path) ORDER BY c.hops LIMIT 1"
)

#: `ORIGIN_SOURCE` for many entries at once: one walk per starting entry (`start`), the nearest source of each.
ORIGIN_SOURCES = (
    "WITH RECURSIVE chain (start, id, hops, path) AS ("
    " SELECT e.id, e.forked_from, 1, ARRAY[e.id] FROM entries e"
    " WHERE e.id = ANY(%(ids)s) AND e.forked_from IS NOT NULL"
    " UNION ALL"
    " SELECT c.start, e.forked_from, c.hops + 1, c.path || e.id FROM chain c JOIN entries e ON e.id = c.id"
    " WHERE e.forked_from IS NOT NULL AND c.hops < %(max_hops)s AND NOT e.id = ANY(c.path)"
    ") "
    f"SELECT DISTINCT ON (c.start) c.start, {', '.join(f's.{column}' for column in SOURCE_COLUMNS.split(', '))} "
    "FROM chain c JOIN entry_sources s ON s.entry_id = c.id "
    "WHERE NOT c.id = ANY(c.path) ORDER BY c.start, c.hops"
)


def _insert_entry(conn: psycopg.Connection, entry: HomebrewEntry, draft_hash: DraftHash | None) -> None:
    conn.execute(
        f"INSERT INTO entries ({ENTRY_COLUMNS}, draft_hash, draft_hash_rev, draft_hash_build) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, COALESCE(%s, now()), %s, %s, %s)",
        (
            entry.id,
            entry.author_sub,
            entry.category,
            entry.visibility.value,
            entry.show_author,
            Jsonb(entry.draft.to_json()),
            entry.draft_rev,
            entry.latest_version,
            entry.forked_from,
            entry.archived_at,
            entry.created_at,
            *_hash_columns(draft_hash, entry.draft_rev),
        ),
    )


def _source_values(source: EntrySource) -> tuple[str, ...]:
    return (
        source.source_key,
        source.document_key,
        source.document_title,
        source.publisher,
        source.authors,
        source.game_system,
        source.license,
        source.url,
    )


def _hash_columns(draft_hash: DraftHash | None, draft_rev: int) -> tuple[str | None, int | None, str | None]:
    """`draft_hash`, `draft_hash_rev`, `draft_hash_build` for a draft written at `draft_rev`."""
    if draft_hash is None:
        return None, None, None
    return draft_hash.value, draft_rev, draft_hash.build


def _public(row: tuple) -> PublicEntry:
    id_, author_sub, category, show_author, latest, published, name_uk, name_en = row[:8]
    game_system = row[12]
    found = dict(zip(PICKED, row[8:12] + row[13:], strict=True))
    facets: dict[str, Any] = {}
    for facet in FACET_KEYS.get(category, {}):
        value = found[facet]
        if value is None:
            continue
        if facet in INT_FACETS:
            if not value.lstrip("-").isdigit():
                continue  # not a whole number (the builder writes one; a hand-made record may not)
            facets[facet] = int(value)
        else:
            facets[facet] = value
    return PublicEntry(
        id_, author_sub, category, show_author, latest, published, name_uk, name_en, facets, game_system
    )


def _effects_record(found: dict) -> dict:
    """`EFFECTS_SLICE`'s object as `effects_slice` gives it: the keys that are there, the features under
    `homebrew.features` (a feature's `effects` only when it has a block), `mechanics` only with a key it has."""
    data = {key: found[key] for key in SLICE_KEYS if found.get(key) is not None}
    if found.get("features"):
        data["homebrew"] = {
            "features": [
                {key: value for key, value in feature.items() if key != "effects" or value is not None}
                for feature in found["features"]
            ]
        }
    record: dict = {"data": data}
    mechanics = {key: value for key, value in (found.get("mechanics") or {}).items() if value is not None}
    if mechanics:
        record["mechanics"] = mechanics
    return record


def _entry(row: tuple) -> HomebrewEntry:
    (
        id_,
        author_sub,
        category,
        visibility,
        show_author,
        draft,
        draft_rev,
        latest_version,
        forked_from,
        archived,
        created,
    ) = row
    return HomebrewEntry(
        id=id_,
        author_sub=author_sub,
        category=category,
        draft=Draft.from_json(draft),
        visibility=Visibility(visibility),
        show_author=show_author,
        draft_rev=draft_rev,
        latest_version=latest_version,
        forked_from=forked_from,
        archived_at=archived,
        created_at=created,
    )
