"""`UserStore` and `SessionStore` on PostgreSQL (psycopg 3). Each method runs in its own transaction on a connection
from `connection`: a `ConnectionPool.connection` or any callable returning a connection context manager that commits
on exit (`lambda: psycopg.connect(url)`)."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime

import psycopg

from homebrew.identity.domain.session import Session
from homebrew.identity.domain.user import User

Connect = Callable[[], AbstractContextManager[psycopg.Connection]]
SESSION_COLUMNS = "token_hash, sub, sid, id_token, expires_at"


class PostgresUserStore:
    def __init__(self, connection: Connect) -> None:
        self._connection = connection

    def get(self, sub: str) -> User | None:
        with self._connection() as conn:
            row = conn.execute("SELECT sub, name, picture FROM users WHERE sub = %s", (sub,)).fetchone()
        return User(*row) if row else None

    def names(self, subs: list[str]) -> dict[str, str]:
        if not subs:
            return {}
        with self._connection() as conn:
            rows = conn.execute("SELECT sub, name FROM users WHERE sub = ANY(%s)", (list(subs),)).fetchall()
        return dict(rows)

    def upsert(self, user: User) -> None:
        with self._connection() as conn:
            conn.execute(
                "INSERT INTO users (sub, name, picture) VALUES (%s, %s, %s) "
                "ON CONFLICT (sub) DO UPDATE SET name = EXCLUDED.name, picture = EXCLUDED.picture, updated_at = now()",
                (user.sub, user.name, user.picture),
            )

    def delete(self, sub: str) -> None:
        with self._connection() as conn:
            conn.execute("DELETE FROM users WHERE sub = %s", (sub,))


class PostgresSessionStore:
    def __init__(self, connection: Connect) -> None:
        self._connection = connection

    def add(self, session: Session) -> None:
        with self._connection() as conn:
            conn.execute(
                f"INSERT INTO sessions ({SESSION_COLUMNS}) VALUES (%s, %s, %s, %s, %s)",
                (session.token_hash, session.sub, session.sid, session.id_token, session.expires_at),
            )

    def find(self, token_hash: bytes, now: datetime) -> Session | None:
        with self._connection() as conn:
            row = conn.execute(
                f"SELECT {SESSION_COLUMNS} FROM sessions WHERE token_hash = %s AND expires_at > %s", (token_hash, now)
            ).fetchone()
        return _session(row) if row else None

    def pop(self, token_hash: bytes) -> Session | None:
        with self._connection() as conn:
            row = conn.execute(
                f"DELETE FROM sessions WHERE token_hash = %s RETURNING {SESSION_COLUMNS}", (token_hash,)
            ).fetchone()
        return _session(row) if row else None

    def delete_by_sid(self, sid: str) -> int:
        return self._delete("sid = %s", sid)

    def delete_by_sub(self, sub: str) -> int:
        return self._delete("sub = %s", sub)

    def delete_expired(self, now: datetime) -> int:
        return self._delete("expires_at <= %s", now)

    def move(self, from_sub: str, to_sub: str) -> int:
        with self._connection() as conn:
            return conn.execute("UPDATE sessions SET sub = %s WHERE sub = %s", (to_sub, from_sub)).rowcount

    def _delete(self, where: str, value: object) -> int:
        with self._connection() as conn:
            return conn.execute(f"DELETE FROM sessions WHERE {where}", (value,)).rowcount


def _session(row: tuple) -> Session:
    token_hash, sub, sid, id_token, expires_at = row
    return Session(bytes(token_hash), sub, sid, id_token, expires_at)
