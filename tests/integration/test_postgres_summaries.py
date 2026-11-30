"""N1 against a real PostgreSQL 18 (`pytest -m integration`): migration 0002 on a live 0001 database, the summary
SQL, the draft hash written by the app role, and the list paths' query counts through the real stores."""

from __future__ import annotations

import json
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest
from conftest import Postgres
from psycopg.types.json import Jsonb

from homebrew.authoring.application.service import VERSIONS_PER_QUERY, AuthoringService
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import NO_BUILD, EntryVersion, HomebrewEntry, Visibility
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.authoring.infrastructure.postgres_entries import PostgresEntryStore
from homebrew.db import migrate as migrations
from homebrew.identity.infrastructure.postgres_identity import PostgresUserStore
from homebrew.library.application.service import LibraryService
from homebrew.library.infrastructure.authoring_catalog import AuthoringCatalog
from homebrew.library.infrastructure.postgres_library import PostgresLibraryStore
from homebrew.publishing.application.service import PublishingService
from homebrew.shared.clock import SystemClock
from homebrew.shared.events import EventBus

pytestmark = pytest.mark.integration

FIXTURES = Path(__file__).resolve().parent.parent / "authoring" / "fixtures"
ALICE, BOB = "sub-alice", "sub-bob"
T = datetime(2026, 11, 30, 8, tzinfo=UTC)


def spell(**changes) -> Draft:
    return replace(Draft.from_json(json.loads((FIXTURES / "spell.json").read_text(encoding="utf-8"))), **changes)


class CountingConnect:
    """`psycopg.connect(app_url)` that counts connections: every store method opens one and runs one query."""

    def __init__(self, url: str) -> None:
        self.url = url
        self.count = 0

    @contextmanager
    def __call__(self) -> Iterator[psycopg.Connection]:
        self.count += 1
        with psycopg.connect(self.url) as connection:
            yield connection


def migrated(pg: Postgres) -> None:
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        migrations.migrate(connection)
        for sub, name in ((ALICE, "Аліса"), (BOB, "Богдан")):
            connection.execute("INSERT INTO users (sub, name) VALUES (%s, %s)", (sub, name))


@pytest.fixture
def store(pg: Postgres) -> PostgresEntryStore:
    migrated(pg)
    return PostgresEntryStore(lambda: psycopg.connect(pg.app_url))


def entry(entry_id: str, sub: str = ALICE, **changes) -> HomebrewEntry:
    changes.setdefault("created_at", T)
    return HomebrewEntry(id=entry_id, author_sub=sub, category="spell", draft=spell(), **changes)


def version(entry_id: str, n: int, name: str, digest: str) -> EntryVersion:
    return EntryVersion(entry_id, n, {"name_uk": name, "text_uk": "x" * 1000}, None, digest, T)


# --- migration 0002 ------------------------------------------------------------------


def test_0002_applies_on_a_live_0001_database(pg: Postgres, tmp_path: Path) -> None:
    only_0001 = tmp_path / "migrations"
    only_0001.mkdir()
    shutil.copy(migrations.default_directory() / "0001_initial.sql", only_0001)
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        assert migrations.migrate(connection, only_0001) == ["0001_initial"]
        connection.execute("INSERT INTO users (sub, name) VALUES (%s, 'Аліса')", (ALICE,))
        connection.execute(
            "INSERT INTO entries (id, author_sub, category, draft) VALUES ('hb-aaaaaaaaaa', %s, 'spell', %s)",
            (ALICE, Jsonb(spell().to_json())),
        )
        connection.execute(
            "INSERT INTO entry_versions (entry_id, n, compendium, hash) VALUES ('hb-aaaaaaaaaa', 1, %s, 'h1')",
            (Jsonb({"name_uk": "Опублікована"}),),
        )
        connection.execute("UPDATE entries SET latest_version = 1")

        assert migrations.pending(connection) == ["0002_entries_draft_hash"]
        assert migrations.migrate(connection) == ["0002_entries_draft_hash"]
        assert migrations.migrate(connection) == []
        column = connection.execute(
            "SELECT data_type, is_nullable, column_default FROM information_schema.columns "
            "WHERE table_name = 'entries' AND column_name = 'draft_hash'"
        ).fetchone()
        assert column == ("text", "YES", None)

    # The existing row is untouched and "not known yet"; the app role reads and writes the new column.
    store = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))
    [summary] = store.summaries(["hb-aaaaaaaaaa"])
    assert (summary.draft_hash, summary.latest_hash, summary.latest_name_uk) == (None, "h1", "Опублікована")
    assert store.get("hb-aaaaaaaaaa").draft == spell()
    store.set_draft_hash("hb-aaaaaaaaaa", 1, "h1")
    assert store.summaries(["hb-aaaaaaaaaa"])[0].draft_hash == "h1"


# --- the store -----------------------------------------------------------------------


def test_app_role_writes_draft_hash(store: PostgresEntryStore) -> None:
    store.create(entry("hb-aaaaaaaaaa"), "first")
    store.create(entry("hb-bbbbbbbbbb"))  # no hash given: not known yet

    assert [s.draft_hash for s in store.summaries(["hb-aaaaaaaaaa", "hb-bbbbbbbbbb"])] == ["first", None]
    assert store.save_draft("hb-aaaaaaaaaa", spell(name_uk="Нова"), 1, NO_BUILD) == 2
    assert store.summaries(["hb-aaaaaaaaaa"])[0].draft_hash == NO_BUILD  # '' is stored, not NULL

    store.set_draft_hash("hb-aaaaaaaaaa", 2, "late")  # a hash is stored: kept
    store.set_draft_hash("hb-bbbbbbbbbb", 7, "stale")  # another revision: ignored
    assert [s.draft_hash for s in store.summaries(["hb-aaaaaaaaaa", "hb-bbbbbbbbbb"])] == [NO_BUILD, None]
    store.set_draft_hash("hb-bbbbbbbbbb", 1, "late")
    assert store.summaries(["hb-bbbbbbbbbb"])[0].draft_hash == "late"


def test_summary_reads_the_latest_version(store: PostgresEntryStore) -> None:
    store.create(entry("hb-aaaaaaaaaa", forked_from="hb-cccccccccc"), "d")
    store.add_version(version("hb-aaaaaaaaaa", 1, "Перша", "h1"))
    store.add_version(version("hb-aaaaaaaaaa", 2, "Друга", "h2"))
    store.save_draft("hb-aaaaaaaaaa", spell(name_uk="Чернетка"), 1, "d2")
    store.create(entry("hb-bbbbbbbbbb", visibility=Visibility.PRIVATE, show_author=False))

    first, second = store.summaries(["hb-aaaaaaaaaa", "hb-bbbbbbbbbb", "hb-zzzzzzzzzz"])

    assert (first.id, first.name_uk, first.draft_hash, first.draft_rev) == ("hb-aaaaaaaaaa", "Чернетка", "d2", 2)
    assert (first.latest_version, first.latest_name_uk, first.latest_hash) == (2, "Друга", "h2")
    assert (first.forked_from, first.created_at, first.archived_at) == ("hb-cccccccccc", T, None)
    assert (second.latest_version, second.latest_name_uk, second.latest_hash) == (0, None, None)
    assert (second.visibility, second.show_author, second.name_uk) == (Visibility.PRIVATE, False, spell().name_uk)
    assert store.summaries([]) == []


def test_summaries_by_author_leave_out_archived_rows(store: PostgresEntryStore) -> None:
    store.create(entry("hb-bbbbbbbbbb", created_at=datetime(2026, 11, 30, 9, tzinfo=UTC)))
    store.create(entry("hb-aaaaaaaaaa", created_at=datetime(2026, 11, 30, 10, tzinfo=UTC)))
    store.create(entry("hb-cccccccccc"))
    store.create(entry("hb-dddddddddd", sub=BOB))
    store.archive("hb-cccccccccc", T)

    assert [s.id for s in store.summaries_by_author(ALICE)] == ["hb-bbbbbbbbbb", "hb-aaaaaaaaaa"]  # oldest first
    assert [s.id for s in store.summaries(["hb-cccccccccc"])] == ["hb-cccccccccc"]  # by id: archived too


def test_versions_of(store: PostgresEntryStore) -> None:
    store.create(entry("hb-aaaaaaaaaa"))
    store.add_version(version("hb-aaaaaaaaaa", 1, "Перша", "h1"))
    store.add_version(version("hb-aaaaaaaaaa", 2, "Друга", "h2"))

    found = store.versions_of([("hb-aaaaaaaaaa", 2), ("hb-aaaaaaaaaa", 3), ("hb-zzzzzzzzzz", 1), ("hb-aaaaaaaaaa", 1)])

    assert sorted((v.n, v.compendium["name_uk"], v.hash) for v in found) == [(1, "Перша", "h1"), (2, "Друга", "h2")]
    assert store.versions_of([]) == []


def test_user_names(pg: Postgres) -> None:
    migrated(pg)
    users = PostgresUserStore(lambda: psycopg.connect(pg.app_url))

    assert users.names([ALICE, BOB, "sub-nobody"]) == {ALICE: "Аліса", BOB: "Богдан"}
    assert users.names([]) == {}


# --- the list paths through the real stores: constant query counts ------------------


def test_list_paths_query_counts(pg: Postgres) -> None:
    migrated(pg)
    connect = CountingConnect(pg.app_url)
    store = PostgresEntryStore(connect)
    users = PostgresUserStore(connect)
    bus = EventBus()
    authoring = AuthoringService(store, JsonFormatContract.load(repo_contract_dir()), SystemClock(), bus)
    catalog = AuthoringCatalog(authoring, lambda subs: users.names(list(subs)))
    library = LibraryService(PostgresLibraryStore(connect), catalog, bus)
    publishing = PublishingService(library, authoring, None)

    def counted(call) -> tuple[object, int]:
        before = connect.count
        result = call()
        return result, connect.count - before

    def grow(own: int, saved: int) -> None:
        for n in range(own):
            created = authoring.create(BOB, "spell", spell(name_uk=f"Моє {n}"))
            authoring.publish(BOB, created.id)
        for n in range(saved):
            created = authoring.create(ALICE, "spell", spell(name_uk=f"Чуже {n}"))
            authoring.publish(ALICE, created.id)
            library.save(BOB, created.id)

    counts = []
    for own, saved in ((1, 1), (12, 10)):
        grow(own, saved)
        mine, mine_queries = counted(lambda: authoring.mine(BOB))
        items, items_queries = counted(lambda: library.items(BOB))
        state, state_queries = counted(lambda: publishing.library_state(BOB))
        ids = [item.entry_id for item in items]
        numbers, latest_queries = counted(lambda ids=ids: publishing.latest_versions(BOB, ids))
        bodies, body_queries = counted(lambda state=state: list(publishing.library_entries(state)))
        assert {row.state for row in mine} == {"published"}
        assert len(bodies) == len(numbers) == len(items) == len(state.items)
        assert body_queries == 1 + -(-len(items) // VERSIONS_PER_QUERY)  # the access check, then batches of bodies
        counts.append((mine_queries, items_queries, state_queries, latest_queries))

    # /mine: 1; /library/me and dnd's library state: own + names + saves + saved + names; versions/latest: 1.
    assert counts == [(1, 5, 5, 1), (1, 5, 5, 1)]
