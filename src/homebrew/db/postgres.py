"""The app's connection pool."""

from __future__ import annotations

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
