"""`EntryStore` on PostgreSQL (psycopg 3). Each method runs in its own transaction on a connection from
`connection`: a `ConnectionPool.connection` or any callable returning a connection context manager that commits
on exit (`lambda: psycopg.connect(url)`)."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime

import psycopg
from psycopg.types.json import Jsonb

from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import EntryVersion, HomebrewEntry, Visibility
from homebrew.authoring.domain.errors import StaleDraft, VersionConflict

ENTRY_COLUMNS = (
    "id, author_sub, category, visibility, show_author, draft, draft_rev, latest_version, forked_from, archived_at, "
    "created_at"
)
VERSION_COLUMNS = "entry_id, n, compendium, mechanics, hash, published_at"


class PostgresEntryStore:
    def __init__(self, connection: Callable[[], AbstractContextManager[psycopg.Connection]]) -> None:
        self._connection = connection

    def create(self, entry: HomebrewEntry) -> None:
        with self._connection() as conn:
            conn.execute(
                f"INSERT INTO entries ({ENTRY_COLUMNS}) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, COALESCE(%s, now()))",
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
                ),
            )

    def get(self, entry_id: str) -> HomebrewEntry | None:
        with self._connection() as conn:
            row = conn.execute(f"SELECT {ENTRY_COLUMNS} FROM entries WHERE id = %s", (str(entry_id),)).fetchone()
        return _entry(row) if row else None

    def save_draft(self, entry_id: str, draft: Draft, expected_rev: int) -> int:
        with self._connection() as conn:
            row = conn.execute(
                "UPDATE entries SET draft = %s, draft_rev = draft_rev + 1, updated_at = now() "
                "WHERE id = %s AND draft_rev = %s RETURNING draft_rev",
                (Jsonb(draft.to_json()), str(entry_id), expected_rev),
            ).fetchone()
        if row is None:
            raise StaleDraft(entry_id, expected_rev)
        return row[0]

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

    def by_author(self, sub: str) -> list[HomebrewEntry]:
        with self._connection() as conn:
            rows = conn.execute(
                f"SELECT {ENTRY_COLUMNS} FROM entries WHERE author_sub = %s ORDER BY created_at, id", (sub,)
            ).fetchall()
        return [_entry(row) for row in rows]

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

    def latest_numbers(self, ids: list[str]) -> dict[str, int]:
        if not ids:
            return {}
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT id, latest_version FROM entries WHERE id = ANY(%s)", ([str(i) for i in ids],)
            ).fetchall()
        return dict(rows)

    def reassign(self, from_sub: str, to_sub: str) -> None:
        with self._connection() as conn:
            conn.execute(
                "UPDATE entries SET author_sub = %s, updated_at = now() WHERE author_sub = %s", (to_sub, from_sub)
            )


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
