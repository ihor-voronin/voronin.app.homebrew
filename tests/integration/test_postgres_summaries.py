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
from homebrew.authoring.domain.build import ABILITIES, build_records, dnd_parent
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import NO_BUILD, DraftHash, EntryVersion, HomebrewEntry, Visibility, content_hash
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
B = "build-1"  # a build key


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

        later = [m.label for m in migrations.load()[1:]]
        assert migrations.pending(connection) == later
        assert migrations.migrate(connection) == later
        assert migrations.migrate(connection) == []
        columns = connection.execute(
            "SELECT column_name, data_type, is_nullable, column_default FROM information_schema.columns "
            "WHERE table_name = 'entries' AND column_name LIKE 'draft_hash%' ORDER BY column_name"
        ).fetchall()
        assert columns == [
            ("draft_hash", "text", "YES", None),
            ("draft_hash_build", "text", "YES", None),
            ("draft_hash_rev", "integer", "YES", None),
        ]

    # The existing row is untouched and "not known yet"; the app role reads and writes the new columns.
    store = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))
    [summary] = store.summaries(["hb-aaaaaaaaaa"], B)
    assert (summary.draft_hash, summary.latest_hash, summary.latest_name_uk) == (None, "h1", "Опублікована")
    assert store.get("hb-aaaaaaaaaa").draft == spell()
    store.set_draft_hash("hb-aaaaaaaaaa", 1, DraftHash("h1", B))
    assert store.summaries(["hb-aaaaaaaaaa"], B)[0].draft_hash == "h1"


# --- the store -----------------------------------------------------------------------


def hashes(store: PostgresEntryStore, *ids: str, build: str = B) -> list[str | None]:
    return [summary.draft_hash for summary in store.summaries(list(ids), build)]


def test_app_role_writes_draft_hash(store: PostgresEntryStore) -> None:
    store.create(entry("hb-aaaaaaaaaa"), DraftHash("first", B))
    store.create(entry("hb-bbbbbbbbbb"))  # no hash given: not known yet

    assert hashes(store, "hb-aaaaaaaaaa", "hb-bbbbbbbbbb") == ["first", None]
    assert store.save_draft("hb-aaaaaaaaaa", spell(name_uk="Нова"), 1, DraftHash(NO_BUILD, B)) == 2
    assert hashes(store, "hb-aaaaaaaaaa") == [NO_BUILD]  # '' is stored, not NULL, and it is for revision 2

    store.set_draft_hash("hb-bbbbbbbbbb", 7, DraftHash("stale", B))  # another revision: ignored
    assert hashes(store, "hb-bbbbbbbbbb") == [None]
    store.set_draft_hash("hb-bbbbbbbbbb", 1, DraftHash("late", B))
    assert hashes(store, "hb-bbbbbbbbbb") == ["late"]


def test_a_stored_hash_counts_only_for_its_revision_and_build(store: PostgresEntryStore, pg: Postgres) -> None:
    store.create(entry("hb-aaaaaaaaaa"), DraftHash("h-rev1", B))
    assert hashes(store, "hb-aaaaaaaaaa") == ["h-rev1"]
    assert hashes(store, "hb-aaaaaaaaaa", build="build-2") == [None]  # another release: recompute
    assert [s.draft_hash for s in store.summaries_by_author(ALICE, "build-2")] == [None]

    # The previous release (after a rollback) saves the draft without knowing the hash columns.
    with psycopg.connect(pg.app_url) as conn:
        conn.execute(
            "UPDATE entries SET draft = %s, draft_rev = draft_rev + 1 WHERE id = 'hb-aaaaaaaaaa'",
            (Jsonb(spell(name_uk="Під час відкату").to_json()),),
        )
    assert hashes(store, "hb-aaaaaaaaaa") == [None]  # for revision 1, the draft is at 2: does not count

    store.set_draft_hash("hb-aaaaaaaaaa", 1, DraftHash("too-late", B))  # read before that save: not written
    assert hashes(store, "hb-aaaaaaaaaa") == [None]
    store.set_draft_hash("hb-aaaaaaaaaa", 2, DraftHash("h-rev2", B))  # recomputed for the draft as it is
    assert hashes(store, "hb-aaaaaaaaaa") == ["h-rev2"]
    store.set_draft_hash("hb-aaaaaaaaaa", 2, DraftHash("h-rev2-build2", "build-2"))  # a new release rewrites it
    assert hashes(store, "hb-aaaaaaaaaa", build="build-2") == ["h-rev2-build2"]


def test_summary_reads_the_latest_version(store: PostgresEntryStore) -> None:
    store.create(entry("hb-aaaaaaaaaa", forked_from="hb-cccccccccc"), DraftHash("d", B))
    store.add_version(version("hb-aaaaaaaaaa", 1, "Перша", "h1"))
    store.add_version(version("hb-aaaaaaaaaa", 2, "Друга", "h2"))
    store.save_draft("hb-aaaaaaaaaa", spell(name_uk="Чернетка"), 1, DraftHash("d2", B))
    store.create(entry("hb-bbbbbbbbbb", visibility=Visibility.PRIVATE, show_author=False))

    first, second = store.summaries(["hb-aaaaaaaaaa", "hb-bbbbbbbbbb", "hb-zzzzzzzzzz"], B)

    assert (first.id, first.name_uk, first.draft_hash, first.draft_rev) == ("hb-aaaaaaaaaa", "Чернетка", "d2", 2)
    assert (first.latest_version, first.latest_name_uk, first.latest_hash) == (2, "Друга", "h2")
    assert (first.forked_from, first.created_at, first.archived_at) == ("hb-cccccccccc", T, None)
    assert (second.latest_version, second.latest_name_uk, second.latest_hash) == (0, None, None)
    assert (second.visibility, second.show_author, second.name_uk) == (Visibility.PRIVATE, False, spell().name_uk)
    assert store.summaries([], B) == []


def test_summaries_by_author_leave_out_archived_rows(store: PostgresEntryStore) -> None:
    store.create(entry("hb-bbbbbbbbbb", created_at=datetime(2026, 11, 30, 9, tzinfo=UTC)))
    store.create(entry("hb-aaaaaaaaaa", created_at=datetime(2026, 11, 30, 10, tzinfo=UTC)))
    store.create(entry("hb-cccccccccc"))
    store.create(entry("hb-dddddddddd", sub=BOB))
    store.archive("hb-cccccccccc", T)

    assert [s.id for s in store.summaries_by_author(ALICE, B)] == ["hb-bbbbbbbbbb", "hb-aaaaaaaaaa"]  # oldest first
    assert [s.id for s in store.summaries(["hb-cccccccccc"], B)] == ["hb-cccccccccc"]  # by id: archived too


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

    # /mine: 1; /library/me: own + names + saves + saved + names; dnd's library state: the same + the credits (the
    # sources and the fork walk on one connection); versions/latest: 1.
    assert counts == [(1, 5, 6, 1), (1, 5, 6, 1)]


# --- a species through jsonb ---------------------------------------------------------


@pytest.mark.parametrize("subrace_of", [None, "halfling"])
def test_species_saved_to_postgres_and_read_back_publishes(store: PostgresEntryStore, subrace_of: str | None) -> None:
    """The real reproduction: jsonb gives the draft's `data.ability_increases` back as wisdom, charisma, strength…
    The records are built in the contract's order anyway, so the entry publishes (and so do entries saved before)."""
    draft = json.loads((FIXTURES / "species.json").read_text(encoding="utf-8"))
    draft["data"]["subrace_of"] = draft["mechanics"]["subrace_of"] = subrace_of
    authoring = AuthoringService(store, JsonFormatContract.load(repo_contract_dir()), SystemClock(), EventBus())
    entry = authoring.create(ALICE, "species", Draft.from_json(draft))
    stored = list(store.get(entry.id).draft.data["ability_increases"])
    assert stored[:2] == ["wisdom", "charisma"]  # what PostgreSQL gives back

    result = authoring.publish(ALICE, entry.id)

    assert (result.n, result.changed, result.problems) == (1, True, [])
    latest = store.latest(entry.id)
    increases = latest.compendium["data"]["ability_increases"]
    merged = {"strength": 0, "dexterity": 2, "constitution": 2, "intelligence": 0, "wisdom": 1, "charisma": 0}
    assert increases == (draft["data"]["ability_increases"] if subrace_of is None else merged)  # halfling: dex +2
    # The stored version is jsonb too (its keys come back reordered): the order is the built record's, from the draft
    # as read back, and the stored hash is that record's.
    parent = None if subrace_of is None else dnd_parent(subrace_of)
    contract = JsonFormatContract.load(repo_contract_dir())
    built = build_records(entry.id, "species", store.get(entry.id).draft, contract, parent)
    assert isinstance(built, tuple), built
    assert list(built[0]["data"]["ability_increases"]) == list(ABILITIES)
    assert latest.hash == content_hash(*built)
    assert [row.state for row in authoring.mine(ALICE)] == ["published"]
    rev = authoring.edit(ALICE, entry.id, store.get(entry.id).draft, 1)  # saved again as read back
    assert (rev, authoring.publish(ALICE, entry.id).changed) == (2, False)
