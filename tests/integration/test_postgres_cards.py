"""`PostgresCardStore` against a real PostgreSQL 18, connecting as the app role (`pytest -m integration`)."""

from __future__ import annotations

from datetime import UTC, datetime

import psycopg
import pytest
from conftest import Postgres
from test_postgres_entries import ALICE, new_entry

from homebrew.authoring.domain.entry import EntryVersion
from homebrew.authoring.infrastructure.postgres_entries import PostgresEntryStore
from homebrew.cards.infrastructure.postgres_cards import PostgresCardStore
from homebrew.db import migrate as migrations

pytestmark = pytest.mark.integration

ENTRY = "hb-aaaaaaaaaa"


@pytest.fixture
def stores(pg: Postgres) -> tuple[PostgresEntryStore, PostgresCardStore]:
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        migrations.migrate(connection)
        connection.execute("INSERT INTO users (sub, name) VALUES (%s, %s)", (ALICE, ALICE))
    entries = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))
    entries.create(new_entry(ENTRY))
    now = datetime(2026, 11, 30, tzinfo=UTC)
    for n in (1, 2):
        entries.add_version(EntryVersion(ENTRY, n, {"name_uk": "Назва"}, None, f"h{n}", now))
    return entries, PostgresCardStore(lambda: psycopg.connect(pg.app_url))


def test_save_read_replace_and_clear(stores: tuple[PostgresEntryStore, PostgresCardStore]) -> None:
    _, cards = stores
    assert cards.png(ENTRY, 1) is None

    cards.save(ENTRY, 1, b"\x89PNG one")
    cards.save(ENTRY, 2, b"\x89PNG two")
    cards.save(ENTRY, 1, b"\x89PNG again")  # drawing twice replaces

    assert cards.png(ENTRY, 1) == b"\x89PNG again"
    assert cards.png(ENTRY, 2) == b"\x89PNG two"
    assert cards.png(ENTRY, 3) is None

    cards.clear(ENTRY)

    assert cards.png(ENTRY, 1) is None
    assert cards.png(ENTRY, 2) is None
