"""`LibraryStore` on PostgreSQL (psycopg 3); each method runs in its own transaction (see `PostgresEntryStore`)."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime

import psycopg


class PostgresLibraryStore:
    def __init__(self, connection: Callable[[], AbstractContextManager[psycopg.Connection]]) -> None:
        self._connection = connection

    def save(self, sub: str, entry_id: str, now: datetime) -> None:
        with self._connection() as conn:
            conn.execute(
                "INSERT INTO library_saves (sub, entry_id, saved_at) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                (sub, entry_id, now),
            )

    def unsave(self, sub: str, entry_id: str) -> None:
        with self._connection() as conn:
            conn.execute("DELETE FROM library_saves WHERE sub = %s AND entry_id = %s", (sub, entry_id))

    def saved(self, sub: str) -> list[str]:
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT entry_id FROM library_saves WHERE sub = %s ORDER BY saved_at, entry_id", (sub,)
            ).fetchall()
        return [row[0] for row in rows]

    def reassign(self, from_sub: str, to_sub: str) -> None:
        """One transaction: copy (a save both accounts had keeps `to_sub`'s row), then drop the old rows."""
        with self._connection() as conn:
            conn.execute(
                "INSERT INTO library_saves (sub, entry_id, saved_at) "
                "SELECT %s, entry_id, saved_at FROM library_saves WHERE sub = %s ON CONFLICT DO NOTHING",
                (to_sub, from_sub),
            )
            conn.execute("DELETE FROM library_saves WHERE sub = %s", (from_sub,))
