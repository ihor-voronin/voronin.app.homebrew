"""`PostgresLibraryStore` against a real PostgreSQL 18 (`pytest -m integration`), connected as the app role."""

from __future__ import annotations

from datetime import UTC, datetime

import psycopg
import pytest
from conftest import Postgres

from homebrew.db import migrate as migrations
from homebrew.library.infrastructure.postgres_library import PostgresLibraryStore

pytestmark = pytest.mark.integration

ALICE, BOB, CAROL = "sub-alice", "sub-bob", "sub-carol"
E1, E2 = "hb-aaaaaaaaaa", "hb-bbbbbbbbbb"
T1, T2 = datetime(2026, 11, 1, tzinfo=UTC), datetime(2026, 11, 2, tzinfo=UTC)


@pytest.fixture
def store(pg: Postgres) -> PostgresLibraryStore:
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        migrations.migrate(connection)
        for sub in (ALICE, BOB, CAROL):
            connection.execute("INSERT INTO users (sub, name) VALUES (%s, %s)", (sub, sub))
        for entry_id in (E1, E2):
            connection.execute(
                "INSERT INTO entries (id, author_sub, category, draft) VALUES (%s, %s, 'spell', '{}')",
                (entry_id, CAROL),
            )
    return PostgresLibraryStore(lambda: psycopg.connect(pg.app_url))


def test_save_twice_is_one_row_and_unsave(store: PostgresLibraryStore) -> None:
    store.save(ALICE, E1, T1)
    store.save(ALICE, E1, T2)
    store.save(ALICE, E2, T2)

    assert store.saved(ALICE) == [E1, E2]
    assert store.saved(BOB) == []

    store.unsave(ALICE, E1)
    store.unsave(ALICE, E1)
    assert store.saved(ALICE) == [E2]


def test_reassign_with_a_save_both_had(store: PostgresLibraryStore, pg: Postgres) -> None:
    store.save(ALICE, E1, T1)
    store.save(BOB, E1, T2)  # the same entry: must not fail on the primary key
    store.save(BOB, E2, T2)

    store.reassign(BOB, ALICE)

    assert store.saved(ALICE) == [E1, E2]
    assert store.saved(BOB) == []
    with psycopg.connect(pg.owner_url) as connection:
        kept = connection.execute("SELECT saved_at FROM library_saves WHERE sub = %s AND entry_id = %s", (ALICE, E1))
        assert kept.fetchone() == (T1,)  # the target's own row stays


def test_deleting_the_user_drops_the_saves(store: PostgresLibraryStore, pg: Postgres) -> None:
    store.save(BOB, E1, T1)

    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        connection.execute("DELETE FROM users WHERE sub = %s", (BOB,))

    assert store.saved(BOB) == []
