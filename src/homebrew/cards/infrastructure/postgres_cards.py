"""`CardStore` on PostgreSQL: the card is `entry_versions.card_png`. Each method runs in its own transaction on a
connection from `connection` (a `ConnectionPool.connection` or any callable returning a committing context)."""

from collections.abc import Callable
from contextlib import AbstractContextManager

import psycopg


class PostgresCardStore:
    def __init__(self, connection: Callable[[], AbstractContextManager[psycopg.Connection]]) -> None:
        self._connection = connection

    def png(self, entry_id: str, n: int) -> bytes | None:
        with self._connection() as conn:
            row = conn.execute(
                "SELECT card_png FROM entry_versions WHERE entry_id = %s AND n = %s", (str(entry_id), n)
            ).fetchone()
        return None if row is None or row[0] is None else bytes(row[0])

    def save(self, entry_id: str, n: int, png: bytes) -> None:
        with self._connection() as conn:
            conn.execute(
                "UPDATE entry_versions SET card_png = %s WHERE entry_id = %s AND n = %s", (png, str(entry_id), n)
            )

    def clear(self, entry_id: str) -> None:
        with self._connection() as conn:
            conn.execute(
                "UPDATE entry_versions SET card_png = NULL WHERE entry_id = %s AND card_png IS NOT NULL",
                (str(entry_id),),
            )
