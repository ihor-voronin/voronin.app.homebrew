"""The app's connection pool."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager, suppress

import psycopg
from psycopg_pool import ConnectionPool


def make_pool(url: str, *, max_size: int = 5) -> ConnectionPool:
    """A small synchronous pool (shared server, little memory); the caller opens it.

    Handlers are synchronous and run in FastAPI's thread pool, so the pool is synchronous too:
    each operation takes a connection for one transaction and returns it. `check` drops
    connections that died with a database restart before a request gets them.
    """
    return ConnectionPool(
        url,
        min_size=1,
        max_size=max_size,
        open=False,
        check=ConnectionPool.check_connection,
        kwargs={"application_name": "homebrew"},
    )


#: Well under the image's HEALTHCHECK (urlopen timeout 2 s, check timeout 3 s).
PING_TIMEOUT_S = 1.5


def ping(pool: ConnectionPool, *, timeout: float = PING_TIMEOUT_S) -> None:
    """`SELECT 1` through the pool, for `/healthz`: raises when no connection comes within `timeout` (a wrong
    `database.env`, the role's connection limit, PostgreSQL down) or the query outlives it."""
    with pool.connection(timeout=timeout) as conn:
        conn.execute(f"SET LOCAL statement_timeout = {int(timeout * 1000)}")
        conn.execute("SELECT 1")


@contextmanager
def advisory_lock(url: str, key: int, *, name: str = "homebrew-import") -> Iterator[bool]:
    """Tries PostgreSQL's session advisory lock `key` on a connection of its own and holds it until the block ends;
    yields whether it was taken (held by another session: `False` at once, no waiting). The lock also ends with the
    connection, so a killed holder never leaves it behind; TCP keepalives keep the idle connection (and so the
    lock) alive through a long run. Releasing it never raises over the block's own error: if the connection is gone,
    so is the lock."""
    with psycopg.connect(url, autocommit=True, application_name=name, keepalives=1, keepalives_idle=60) as conn:
        taken = conn.execute("SELECT pg_try_advisory_lock(%s)", (key,)).fetchone()[0]
        try:
            yield taken
        finally:
            if taken:
                with suppress(psycopg.Error):
                    conn.execute("SELECT pg_advisory_unlock(%s)", (key,))
