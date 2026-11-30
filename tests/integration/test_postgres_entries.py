"""`PostgresEntryStore` and the authoring service against a real PostgreSQL 18 (`pytest -m integration`).
The store connects as the app role: what works here works in production."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest
from conftest import Postgres

from homebrew.authoring.application.service import AuthoringService
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import EntryVersion, HomebrewEntry, Visibility
from homebrew.authoring.domain.errors import StaleDraft, VersionConflict
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.authoring.infrastructure.postgres_entries import PostgresEntryStore
from homebrew.db import migrate as migrations
from homebrew.shared.clock import SystemClock
from homebrew.shared.events import EventBus

pytestmark = pytest.mark.integration

FIXTURES = Path(__file__).resolve().parent.parent / "authoring" / "fixtures"
ALICE, BOB = "sub-alice", "sub-bob"


def fixture(category: str) -> Draft:
    return Draft.from_json(json.loads((FIXTURES / f"{category}.json").read_text(encoding="utf-8")))


@pytest.fixture
def store(pg: Postgres) -> PostgresEntryStore:
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        migrations.migrate(connection)
        for sub in (ALICE, BOB):
            connection.execute("INSERT INTO users (sub, name) VALUES (%s, %s)", (sub, sub))
    return PostgresEntryStore(lambda: psycopg.connect(pg.app_url))


def new_entry(entry_id: str, sub: str = ALICE, **changes) -> HomebrewEntry:
    changes.setdefault("created_at", datetime(2026, 11, 30, 8, tzinfo=UTC))
    return HomebrewEntry(id=entry_id, author_sub=sub, category="spell", draft=fixture("spell"), **changes)


def version(entry_id: str, n: int, published_at: datetime, digest: str = "h") -> EntryVersion:
    return EntryVersion(entry_id, n, {"name_uk": "Назва", "data": {"level": 2}}, None, f"{digest}{n}", published_at)


def test_round_trip(store: PostgresEntryStore) -> None:
    entry = new_entry("hb-aaaaaaaaaa", visibility=Visibility.PRIVATE, show_author=False, forked_from="hb-bbbbbbbbbb")
    store.create(entry)

    loaded = store.get("hb-aaaaaaaaaa")

    assert loaded == entry
    assert loaded.draft.to_json() == fixture("spell").to_json()
    assert store.get("hb-zzzzzzzzzz") is None


def test_stale_draft_rev(store: PostgresEntryStore) -> None:
    store.create(new_entry("hb-aaaaaaaaaa"))

    assert store.save_draft("hb-aaaaaaaaaa", replace(fixture("spell"), name_uk="Нова"), 1) == 2
    with pytest.raises(StaleDraft):
        store.save_draft("hb-aaaaaaaaaa", fixture("spell"), 1)

    saved = store.get("hb-aaaaaaaaaa")
    assert (saved.draft_rev, saved.draft.name_uk) == (2, "Нова")


def test_versions(store: PostgresEntryStore) -> None:
    store.create(new_entry("hb-aaaaaaaaaa"))
    first = EntryVersion(
        "hb-aaaaaaaaaa", 1, {"name_uk": "Назва"}, {"hit_die": 8}, "h1", datetime(2026, 11, 30, 9, tzinfo=UTC)
    )
    store.add_version(first)
    store.add_version(version("hb-aaaaaaaaaa", 2, datetime(2026, 11, 30, 10, tzinfo=UTC)))

    assert store.latest("hb-aaaaaaaaaa").n == 2
    assert store.version("hb-aaaaaaaaaa", 1) == first
    assert store.version("hb-aaaaaaaaaa", 3) is None
    assert store.latest("hb-bbbbbbbbbb") is None
    assert store.get("hb-aaaaaaaaaa").latest_version == 2
    with pytest.raises(VersionConflict):
        store.add_version(version("hb-aaaaaaaaaa", 4, datetime(2026, 11, 30, 11, tzinfo=UTC)))
    with pytest.raises(VersionConflict):
        store.add_version(version("hb-aaaaaaaaaa", 2, datetime(2026, 11, 30, 11, tzinfo=UTC)))
    assert store.get("hb-aaaaaaaaaa").latest_version == 2


def test_sharing_and_archive(store: PostgresEntryStore) -> None:
    store.create(new_entry("hb-aaaaaaaaaa"))
    moment = datetime(2026, 11, 30, 9, tzinfo=UTC)

    store.set_sharing("hb-aaaaaaaaaa", Visibility.PRIVATE, False)
    store.archive("hb-aaaaaaaaaa", moment)

    saved = store.get("hb-aaaaaaaaaa")
    assert (saved.visibility, saved.show_author, saved.archived_at) == (Visibility.PRIVATE, False, moment)


def test_public_entries(store: PostgresEntryStore) -> None:
    early, late = datetime(2026, 11, 30, 9, tzinfo=UTC), datetime(2026, 11, 30, 10, tzinfo=UTC)
    spell = {"name_uk": "Назва", "name_en": "Name", "data": {"level": 2, "school": "evocation", "ritual": False}}
    item = {"name_uk": "Річ", "data": {"item_type": "wondrous item", "rarity": "rare", "level": 9}}
    ids = {k: f"hb-aaaaaaaaa{k}" for k in "abcdefg"}
    store.create(new_entry(ids["a"], visibility=Visibility.PUBLIC, latest_version=0))  # unpublished
    for key, entry_kwargs in {
        "b": {"visibility": Visibility.PRIVATE},
        "c": {"visibility": Visibility.LINK},
        "d": {"visibility": Visibility.PUBLIC, "archived_at": early},
        "e": {"visibility": Visibility.PUBLIC, "show_author": False},
        "f": {"visibility": Visibility.PUBLIC},
    }.items():
        store.create(new_entry(ids[key], **entry_kwargs))
    store.create(replace(new_entry(ids["g"], visibility=Visibility.PUBLIC), category="item"))
    for key in "bcdef":
        store.add_version(EntryVersion(ids[key], 1, spell, None, f"h{key}", early))
    store.add_version(EntryVersion(ids["e"], 2, {**spell, "name_uk": "Нова"}, None, "he2", late))
    store.add_version(EntryVersion(ids["g"], 1, item, None, "hg", early))

    found = store.public_entries()

    assert [p.id for p in found] == [ids["e"], ids["f"], ids["g"]]  # newest publication first, then by id
    e, f, g = found
    assert (e.name_uk, e.latest_version, e.published_at, e.show_author) == ("Нова", 2, late, False)
    assert e.facets == {"level": 2, "school": "evocation"}
    assert (f.name_uk, f.name_en) == ("Назва", "Name")
    assert (g.name_en, g.facets) == (None, {"rarity": "rare", "type": "wondrous item"})
    assert store.public_entry(ids["e"]) == e
    for hidden in "abcd":
        assert store.public_entry(ids[hidden]) is None


def test_counts(store: PostgresEntryStore) -> None:
    store.create(new_entry("hb-aaaaaaaaaa"))
    store.create(new_entry("hb-bbbbbbbbbb"))
    store.create(new_entry("hb-cccccccccc", sub=BOB))
    store.add_version(version("hb-aaaaaaaaaa", 1, datetime(2026, 11, 29, 23, 59, tzinfo=UTC)))
    store.add_version(version("hb-aaaaaaaaaa", 2, datetime(2026, 11, 30, 0, 1, tzinfo=UTC)))
    store.add_version(version("hb-bbbbbbbbbb", 1, datetime(2026, 11, 30, 8, tzinfo=UTC)))
    store.add_version(version("hb-cccccccccc", 1, datetime(2026, 11, 30, 8, tzinfo=UTC)))
    midnight = datetime(2026, 11, 30, tzinfo=UTC)

    assert store.count_by_author(ALICE) == 2
    store.archive("hb-bbbbbbbbbb", midnight)
    assert store.count_by_author(ALICE) == 1  # archived entries do not count
    assert store.get("hb-bbbbbbbbbb").archived_at == midnight  # kept, only marked
    assert store.published_since(ALICE, midnight) == 2  # published versions count even when archived
    assert store.published_since(BOB, midnight) == 1
    assert store.published_since(ALICE, datetime(2026, 12, 1, tzinfo=UTC)) == 0


def test_created_since_counts_archived_entries(store: PostgresEntryStore) -> None:
    midnight = datetime(2026, 11, 30, tzinfo=UTC)
    store.create(new_entry("hb-aaaaaaaaaa", created_at=datetime(2026, 11, 29, 23, 59, tzinfo=UTC)))
    store.create(new_entry("hb-bbbbbbbbbb", created_at=datetime(2026, 11, 30, 0, 1, tzinfo=UTC)))
    store.create(new_entry("hb-cccccccccc"))
    store.create(new_entry("hb-dddddddddd", sub=BOB))
    store.archive("hb-cccccccccc", midnight)

    assert store.created_since(ALICE, midnight) == 2  # archived entries count: deleting does not undo a creation
    assert store.created_since(BOB, midnight) == 1
    assert store.created_since(ALICE, datetime(2026, 12, 1, tzinfo=UTC)) == 0


def test_created_at_defaults_to_now(store: PostgresEntryStore) -> None:
    store.create(new_entry("hb-aaaaaaaaaa", created_at=None))

    assert store.get("hb-aaaaaaaaaa").created_at is not None


def test_reassign(store: PostgresEntryStore) -> None:
    store.create(new_entry("hb-aaaaaaaaaa"))
    store.create(new_entry("hb-bbbbbbbbbb", sub=BOB))

    store.reassign(ALICE, BOB)

    assert store.count_by_author(ALICE) == 0
    assert store.count_by_author(BOB) == 2
    assert store.get("hb-aaaaaaaaaa").author_sub == BOB


def test_service_on_postgres(store: PostgresEntryStore) -> None:
    contract = JsonFormatContract.load(repo_contract_dir())
    service = AuthoringService(store, contract, SystemClock(), EventBus())

    entry = service.create(ALICE, "class", fixture("class"))
    first = service.publish(ALICE, entry.id)
    again = service.publish(ALICE, entry.id)
    rev = service.edit(ALICE, entry.id, replace(fixture("class"), name_uk="Інший клас"), entry.draft_rev)
    second = service.publish(ALICE, entry.id)
    fork = service.fork(ALICE, entry.id)

    assert (first.n, first.changed, again.n, again.changed, second.n, second.changed) == (1, True, 1, False, 2, True)
    assert rev == 2
    latest = store.latest(entry.id)
    assert latest.compendium["name_uk"] == "Інший клас"
    assert latest.mechanics["hit_die"] == fixture("class").mechanics["hit_die"]
    assert store.get(fork.id).forked_from == entry.id
    assert store.published_since(ALICE, datetime(2000, 1, 1, tzinfo=UTC)) == 2
