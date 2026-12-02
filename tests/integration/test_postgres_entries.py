"""`PostgresEntryStore` and the authoring service against a real PostgreSQL 18 (`pytest -m integration`).
The store connects as the app role: what works here works in production."""

from __future__ import annotations

import json
import threading
import time
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest
from authoring.fakes import InMemoryEntryStore
from authoring.feature_texts import BLANK_TEXTS, NOT_BLANK_TEXTS
from conftest import Postgres

from homebrew.authoring.application.service import AuthoringService, ImportResult
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.effects import effects_slice
from homebrew.authoring.domain.entry import (
    EntrySource,
    EntryVersion,
    HomebrewEntry,
    Visibility,
    source_entry_id,
)
from homebrew.authoring.domain.errors import NameTaken, StaleDraft, VersionConflict
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.authoring.infrastructure.postgres_entries import NAME_LOCK, PostgresEntryStore
from homebrew.db import migrate as migrations
from homebrew.publishing.application.service import PublishingService
from homebrew.publishing.domain.errors import NotServed
from homebrew.shared.clock import SystemClock
from homebrew.shared.events import EventBus
from homebrew.shared.system_authors import OPEN_MATERIALS_SUB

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
    assert e.facets == {"level": 2, "school": "evocation", "ritual": False}  # the record's keys only
    assert (f.name_uk, f.name_en) == ("Назва", "Name")
    assert (g.name_en, g.facets) == (None, {"rarity": "rare", "type": "wondrous item"})
    one = store.public_entry(ids["e"])  # one entry: its description and effects' slice too
    assert one == replace(e, text_uk="", effects_record={"data": {}})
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


def test_public_entry_calls_blank_what_python_strips(store: PostgresEntryStore) -> None:
    """`EFFECTS_SLICE`'s `has_text` is `effects_slice`'s: a feature whose text is only newlines, tabs, NBSP or other
    Unicode spaces is blank in SQL too, so the catalog's «частково»/«повністю» never differs between the stores."""
    texts = [*BLANK_TEXTS, *NOT_BLANK_TEXTS]
    compendium = {"name_uk": "Назва", "data": {"homebrew": {"features": [{"text": text} for text in texts]}}}
    store.create(new_entry("hb-aaaaaaaaaa", visibility=Visibility.PUBLIC))
    store.add_version(EntryVersion("hb-aaaaaaaaaa", 1, compendium, None, "h1", datetime(2026, 11, 30, 9, tzinfo=UTC)))

    found = store.public_entry("hb-aaaaaaaaaa").effects_record

    assert [feature["has_text"] for feature in found["data"]["homebrew"]["features"]] == [False] * len(BLANK_TEXTS) + [
        True
    ] * len(NOT_BLANK_TEXTS)
    assert found == effects_slice(compendium)


def test_public_entries_of_species_and_subclasses_carry_parent_and_format(store: PostgresEntryStore) -> None:
    """dnd's catalog reads these facets (`PublishingService.catalog`), picked out of the jsonb in SQL; the category
    filter scans only what a catalog query needs."""
    moment = datetime(2026, 11, 30, 9, tzinfo=UTC)
    base = {"name_uk": "Інеєрод", "data": {"subrace_of": None, "homebrew": {"format": 2, "features": []}}}
    child = {"name_uk": "Глибинний", "data": {"subrace_of": "homebrew/species/hb-aaaaaaaaaa", "homebrew": {}}}
    sub = {"name_uk": "Сторож", "data": {"class": "fighter", "level": 3, "homebrew": {"format": 2}}}
    spell = {"name_uk": "Назва", "data": {"level": 2, "school": "evocation"}}
    rows = {
        "hb-aaaaaaaaaa": ("species", base),
        "hb-aaaaaaaaab": ("species", child),
        "hb-aaaaaaaaac": ("subclass", sub),
        "hb-aaaaaaaaad": ("spell", spell),
    }
    for entry_id, (category, compendium) in rows.items():
        store.create(replace(new_entry(entry_id, visibility=Visibility.PUBLIC), category=category))
        store.add_version(EntryVersion(entry_id, 1, compendium, None, f"h{entry_id}", moment))

    found = {p.id: p.facets for p in store.public_entries()}
    species = {p.id for p in store.public_entries(["species"])}
    subclasses = {p.id for p in store.public_entries(("subclass", "class"))}

    assert found == {
        "hb-aaaaaaaaaa": {"format": 2},
        "hb-aaaaaaaaab": {"subrace_of": "homebrew/species/hb-aaaaaaaaaa"},
        "hb-aaaaaaaaac": {"class": "fighter", "format": 2},
        "hb-aaaaaaaaad": {"level": 2, "school": "evocation"},
    }
    assert species == {"hb-aaaaaaaaaa", "hb-aaaaaaaaab"}
    assert subclasses == {"hb-aaaaaaaaac"}
    assert store.public_entries([]) == []


def test_dnd_catalog_and_record_on_postgres(store: PostgresEntryStore) -> None:
    """The catalog list and a record through the publishing service, on the real store."""
    contract = JsonFormatContract.load(repo_contract_dir())
    authoring = AuthoringService(store, contract, SystemClock(), EventBus())
    publishing = PublishingService(_NoLibrary(), authoring, None)
    parent = authoring.create(ALICE, "species", fixture("species"))
    assert authoring.publish(ALICE, parent.id).problems == []
    authoring.set_sharing(ALICE, parent.id, Visibility.PUBLIC, True)
    draft = fixture("species")
    child_draft = replace(
        draft,
        name_uk="Глибинний інеєрод",
        name_en="Deep Frostborn",
        data={**draft.data, "subrace_of": f"homebrew/species/{parent.id}", "size": None, "speed": None},
        mechanics={**draft.mechanics, "subrace_of": f"homebrew/species/{parent.id}", "size": [], "speed": None},
    )
    child = authoring.create(ALICE, "species", child_draft)
    assert authoring.publish(ALICE, child.id).problems == []
    authoring.set_sharing(ALICE, child.id, Visibility.PUBLIC, True)

    listed = publishing.catalog("species", None)

    assert [(item.id, item.subrace_of) for item in listed.items] == sorted(
        [(parent.id, None), (child.id, f"homebrew/species/{parent.id}")]
    )
    record = publishing.entry("dnd-catalog", child.id, 1)
    assert record.compendium["data"]["homebrew"]["format"] == 2
    authoring.set_sharing(ALICE, parent.id, Visibility.LINK, True)
    assert [item.id for item in publishing.catalog("species", None).items] == []
    with pytest.raises(NotServed):
        publishing.entry("dnd-catalog", parent.id, 1)


class _NoLibrary:
    """The catalog and the record never read a player's library (the service's `LibraryService`)."""

    def __getattr__(self, name: str):
        raise AssertionError(f"library store used: {name}")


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


# --- open materials (0005) -----------------------------------------------------------------------------------------

SOURCE = EntrySource(
    source_key="spells/deepm/abhorrent-apparition",
    document_key="deepm",
    document_title="Deep Magic for 5th Edition",
    publisher="Kobold Press",
    authors="Dan Dillon, Chris Harris",
    game_system="5e-2014",
    license="OGL-1.0a",
    url="https://open5e.com/spells/deepm_abhorrent-apparition",
)
IMPORTED_AT = datetime(2026, 11, 30, 9, tzinfo=UTC)


def imported_entry(entry_id: str = "hb-aaaaaaaaaa") -> HomebrewEntry:
    return new_entry(entry_id, sub=OPEN_MATERIALS_SUB, visibility=Visibility.PUBLIC)


def test_imported_entry_and_its_source_round_trip(store: PostgresEntryStore) -> None:
    store.create_imported(imported_entry(), None, SOURCE, IMPORTED_AT)

    assert store.entry_for_source(SOURCE.source_key) == "hb-aaaaaaaaaa"
    assert store.entry_for_source("spells/deepm/nothing") is None
    assert store.source("hb-aaaaaaaaaa") == SOURCE
    assert store.get("hb-aaaaaaaaaa").author_sub == OPEN_MATERIALS_SUB

    moved = replace(SOURCE, license="CC-BY-4.0", url="https://open5e.com/v2/spells/x")
    store.save_source("hb-aaaaaaaaaa", moved, datetime(2026, 12, 1, tzinfo=UTC))

    assert store.source("hb-aaaaaaaaaa") == moved


def test_a_user_entry_has_no_source(store: PostgresEntryStore) -> None:
    store.create(new_entry("hb-aaaaaaaaaa"))

    assert store.source("hb-aaaaaaaaaa") is None
    assert store.source("hb-zzzzzzzzzz") is None


def test_create_imported_is_one_transaction(store: PostgresEntryStore) -> None:
    """A source_key already imported: neither the entry nor its source row is written."""
    store.create_imported(imported_entry(), None, SOURCE, IMPORTED_AT)

    with pytest.raises(psycopg.errors.UniqueViolation):
        store.create_imported(imported_entry("hb-bbbbbbbbbb"), None, SOURCE, IMPORTED_AT)

    assert store.get("hb-bbbbbbbbbb") is None


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("license", "MIT"),
        ("url", "javascript:alert(1)"),
        ("url", "https://example.com/a b"),
        ("source_key", ""),
        ("game_system", ""),
    ],
)
def test_entry_sources_checks(store: PostgresEntryStore, pg: Postgres, column: str, value: str) -> None:
    store.create(imported_entry())
    row = {
        "source_key": "k",
        "document_key": "d",
        "document_title": "t",
        "publisher": "",
        "authors": "",
        "game_system": "5e-2014",
        "license": "ORC",
        "url": "https://example.com/x",
        column: value,
    }
    with psycopg.connect(pg.app_url) as connection, pytest.raises(psycopg.errors.CheckViolation):
        connection.execute(
            "INSERT INTO entry_sources (entry_id, source_key, document_key, document_title, publisher, authors, "
            "game_system, license, url, imported_at) VALUES ('hb-aaaaaaaaaa', %(source_key)s, %(document_key)s, "
            "%(document_title)s, %(publisher)s, %(authors)s, %(game_system)s, %(license)s, %(url)s, now())",
            row,
        )


def test_import_entry_on_postgres(store: PostgresEntryStore) -> None:
    """The import path as the app role, with the system author's row from 0005 (entries reference users)."""
    service = AuthoringService(store, JsonFormatContract.load(repo_contract_dir()), SystemClock(), EventBus())
    entry_id = source_entry_id(SOURCE.source_key)

    first = service.import_entry(SOURCE, "spell", fixture("spell"))
    again = service.import_entry(SOURCE, "spell", fixture("spell"))
    changed = service.import_entry(SOURCE, "spell", replace(fixture("spell"), name_uk="Огидна поява"))

    assert (first, again, changed) == (
        ImportResult("created", entry_id, 1),
        ImportResult("unchanged", entry_id, 1),
        ImportResult("updated", entry_id, 2),
    )
    entry = store.get(entry_id)
    assert (entry.author_sub, entry.visibility, entry.draft_rev, entry.latest_version) == (
        OPEN_MATERIALS_SUB,
        Visibility.PUBLIC,
        2,
        2,
    )
    assert service.source_of(entry_id) == SOURCE
    assert [p.id for p in service.public_entries()] == [entry_id]
    assert [row.state for row in service.mine(OPEN_MATERIALS_SUB)] == ["published"]

    fork = service.fork(ALICE, entry_id)

    assert (store.get(fork.id).author_sub, store.get(fork.id).visibility) == (ALICE, Visibility.PRIVATE)


def test_origin_source_walks_forks_on_postgres(store: PostgresEntryStore) -> None:
    store.create_imported(imported_entry(), None, SOURCE, IMPORTED_AT)
    store.create(new_entry("hb-bbbbbbbbbb", forked_from="hb-aaaaaaaaaa"))
    store.create(new_entry("hb-cccccccccc", forked_from="hb-bbbbbbbbbb"))
    store.create(new_entry("hb-dddddddddd"))

    assert store.origin_source("hb-aaaaaaaaaa", 20) is None  # the open material itself: that is `source`
    assert store.origin_source("hb-bbbbbbbbbb", 20) == SOURCE
    assert store.origin_source("hb-cccccccccc", 20) == SOURCE
    assert store.origin_source("hb-cccccccccc", 1) is None  # out of reach
    assert store.origin_source("hb-dddddddddd", 20) is None
    assert store.origin_source("hb-zzzzzzzzzz", 20) is None


def test_origin_source_stops_at_a_cycle_on_postgres(store: PostgresEntryStore, pg: Postgres) -> None:
    store.create_imported(imported_entry(), None, SOURCE, IMPORTED_AT)
    store.create(new_entry("hb-bbbbbbbbbb", forked_from="hb-cccccccccc"))
    store.create(new_entry("hb-cccccccccc", forked_from="hb-bbbbbbbbbb"))
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:  # a cycle through the open material too
        connection.execute("UPDATE entries SET forked_from = 'hb-aaaaaaaaaa' WHERE id = 'hb-aaaaaaaaaa'")

    assert store.origin_source("hb-bbbbbbbbbb", 20) is None
    assert store.origin_source("hb-aaaaaaaaaa", 20) is None  # never its own ancestor


def test_credits_of_many_entries_in_one_go_on_postgres(store: PostgresEntryStore) -> None:
    store.create_imported(imported_entry(), None, SOURCE, IMPORTED_AT)
    store.create(new_entry("hb-bbbbbbbbbb", forked_from="hb-aaaaaaaaaa"))
    store.create(new_entry("hb-cccccccccc", forked_from="hb-bbbbbbbbbb"))
    store.create(new_entry("hb-dddddddddd"))
    store.create(new_entry("hb-eeeeeeeeee", forked_from="hb-ffffffffff"))
    store.create(new_entry("hb-ffffffffff", forked_from="hb-eeeeeeeeee"))  # a cycle, never made by the app

    found = store.credits(
        ["hb-aaaaaaaaaa", "hb-bbbbbbbbbb", "hb-cccccccccc", "hb-dddddddddd", "hb-eeeeeeeeee", "hb-zzzzzzzzzz"], 20
    )

    assert found == {
        "hb-aaaaaaaaaa": (SOURCE, None),
        "hb-bbbbbbbbbb": (None, SOURCE),
        "hb-cccccccccc": (None, SOURCE),
    }
    assert store.credits(["hb-cccccccccc"], 1) == {}  # out of reach
    assert store.credits([], 20) == {}


# --- names of public species and subclasses (wave 2) -----------------------------------------------------------------


def test_public_names(store: PostgresEntryStore) -> None:
    moment = datetime(2026, 12, 1, 9, tzinfo=UTC)
    ids = {key: f"hb-aaaaaaaaa{key}" for key in "abcdef"}
    kinds = {"a": Visibility.PUBLIC, "b": Visibility.PRIVATE, "c": Visibility.LINK, "d": Visibility.PUBLIC}
    for key, visibility in kinds.items():
        store.create(replace(new_entry(ids[key], visibility=visibility), category="species"))
        store.add_version(EntryVersion(ids[key], 1, {"name_uk": "Вид", "name_en": "Kind"}, None, f"h{key}", moment))
    store.add_version(EntryVersion(ids["a"], 2, {"name_uk": "Нова", "name_en": "New"}, None, "ha2", moment))
    store.archive(ids["d"], moment)
    store.create(replace(new_entry(ids["e"], visibility=Visibility.PUBLIC), category="species"))  # unpublished
    store.create(replace(new_entry(ids["f"], visibility=Visibility.PUBLIC), category="subclass"))
    store.add_version(EntryVersion(ids["f"], 1, {"name_uk": "Підклас"}, None, "hf", moment))

    assert store.public_names("species") == [(ids["a"], "Нова", "New")]  # the latest version's names
    assert store.public_names("subclass") == [(ids["f"], "Підклас", None)]
    assert store.public_names("class") == []


def test_name_lock_is_one_transaction(store: PostgresEntryStore) -> None:
    store.create(new_entry("hb-aaaaaaaaaa"))

    with pytest.raises(RuntimeError), store.name_lock("species") as held:
        held.set_sharing("hb-aaaaaaaaaa", Visibility.PUBLIC, True)
        assert held.get("hb-aaaaaaaaaa").visibility is Visibility.PUBLIC  # its own write
        assert store.get("hb-aaaaaaaaaa").visibility is Visibility.LINK  # not committed yet
        raise RuntimeError("refused")
    assert store.get("hb-aaaaaaaaaa").visibility is Visibility.LINK  # rolled back

    with store.name_lock("species") as held:
        held.set_sharing("hb-aaaaaaaaaa", Visibility.PUBLIC, True)
    assert store.get("hb-aaaaaaaaaa").visibility is Visibility.PUBLIC


def _waiting_on_advisory_locks(pg: Postgres) -> int:
    with psycopg.connect(pg.app_url, autocommit=True) as connection:
        query = "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND NOT granted"
        return connection.execute(query).fetchone()[0]


def test_two_concurrent_publishes_of_one_name_one_refused(store: PostgresEntryStore, pg: Postgres) -> None:
    """Review Focus 2: the name check and the version share one transaction under the category's lock. Both
    publishes are held at the lock (after building and reading what they can outside it), then let go together:
    the second to take it reads the first's committed version and is refused."""
    service = AuthoringService(store, JsonFormatContract.load(repo_contract_dir()), SystemClock(), EventBus())
    entries = []
    for sub in (ALICE, BOB):
        entry = service.create(sub, "species", fixture("species"))
        service.set_sharing(sub, entry.id, Visibility.PUBLIC, True)  # nothing published yet: nothing checked
        entries.append((sub, entry.id))
    outcomes: list[object] = []

    def publish(sub: str, entry_id: str) -> None:
        try:
            outcomes.append(service.publish(sub, entry_id).n)
        except NameTaken as taken:
            outcomes.append(taken)

    threads = [threading.Thread(target=publish, args=pair) for pair in entries]
    with psycopg.connect(pg.app_url) as holder:  # holds the species name lock until it commits
        holder.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (NAME_LOCK + "species",))
        for thread in threads:
            thread.start()
        deadline = time.monotonic() + 30
        while _waiting_on_advisory_locks(pg) < 2 and time.monotonic() < deadline:
            time.sleep(0.05)
        assert _waiting_on_advisory_locks(pg) == 2
    for thread in threads:
        thread.join(30)

    assert sorted(type(outcome).__name__ for outcome in outcomes) == ["NameTaken", "int"]
    [refused] = [outcome for outcome in outcomes if isinstance(outcome, NameTaken)]
    assert refused.name == "Інеєрод"
    assert len(store.public_names("species")) == 1
    assert sum(store.latest(entry_id) is not None for _, entry_id in entries) == 1


def test_public_entries_pick_each_kinds_keys_as_the_fake_does(store: PostgresEntryStore) -> None:
    """The kind keys the catalog's filters read (plan 2026-12-02-catalog-facets, Task 1), picked out of the jsonb in
    SQL with their JSON types (a list, a bool, a whole number), and the in-memory store's picks equal to them."""
    moment = datetime(2026, 11, 30, 9, tzinfo=UTC)
    compendiums = {
        "hb-aaaaaaaaaa": (
            "spell",
            {
                "level": 1,
                "school": "illusion",
                "classes": ["bard"],
                "ritual": True,
                "casting_time": "1 реакція, яку ви виконуєте, коли істота у межах 60 футів чарує закляття",
            },
        ),
        "hb-aaaaaaaaab": ("spell", {"level": 0, "classes": None, "ritual": False, "concentration": True}),
        "hb-aaaaaaaaac": ("species", {"subrace_of": None, "size": "small", "speed": 25, "homebrew": {"format": 2}}),
        "hb-aaaaaaaaad": ("species", {"subrace_of": "elf", "size": None, "speed": "fast"}),
        "hb-aaaaaaaaae": ("feat", {"prerequisite": "Сила 13"}),
        "hb-aaaaaaaaaf": ("feat", {"prerequisite": None}),
        "hb-aaaaaaaaaj": ("feat", {"prerequisite": BLANK_TEXTS[-1]}),  # blank as Python's `strip()` says
        "hb-aaaaaaaaak": ("feat", {"prerequisite": 13}),  # not a text
        "hb-aaaaaaaaam": ("feat", {"prerequisite": NOT_BLANK_TEXTS[2]}),  # a zero-width space is not blank
        "hb-aaaaaaaaal": ("spell", {"casting_time": "  1  дія", "concentration": False}),
        "hb-aaaaaaaaag": ("optionalfeature", {"feature_type": ["maneuver"], "prerequisite": "Воїн 3"}),
        "hb-aaaaaaaaah": ("item", {"item_type": "ring", "rarity": "rare", "size": "tiny"}),
        "hb-aaaaaaaaai": ("background", {"feature": "Притулок"}),
    }
    fake = InMemoryEntryStore()
    for entry_id, (category, data) in compendiums.items():
        for target in (store, fake):
            target.create(replace(new_entry(entry_id, visibility=Visibility.PUBLIC), category=category))
            target.add_version(EntryVersion(entry_id, 1, {"name_uk": entry_id, "data": data}, None, "h", moment))

    found = {p.id: p.facets for p in store.public_entries()}

    assert found == {
        "hb-aaaaaaaaaa": {
            "level": 1,
            "school": "illusion",
            "classes": ["bard"],
            "ritual": True,
            "casting_time": "1 реакція, яку ви виконуєте, кол",  # the first `CAST_PREFIX` characters only
        },
        "hb-aaaaaaaaab": {"level": 0, "ritual": False, "concentration": True},
        "hb-aaaaaaaaac": {"format": 2, "size": "small", "speed": 25},
        "hb-aaaaaaaaad": {"subrace_of": "elf"},  # not a whole number: no speed
        "hb-aaaaaaaaae": {"prerequisite": True},  # whether it has one, never the text
        "hb-aaaaaaaaaf": {"prerequisite": False},
        "hb-aaaaaaaaaj": {"prerequisite": False},
        "hb-aaaaaaaaak": {"prerequisite": False},
        "hb-aaaaaaaaam": {"prerequisite": True},
        "hb-aaaaaaaaal": {"casting_time": "  1  дія", "concentration": False},
        "hb-aaaaaaaaag": {"feature_type": ["maneuver"]},
        "hb-aaaaaaaaah": {"rarity": "rare", "type": "ring"},
        "hb-aaaaaaaaai": {},
    }
    assert {p.id: p.facets for p in fake.public_entries()} == found


def test_public_entry_reads_the_mechanics_keys_of_the_slice(store: PostgresEntryStore) -> None:
    """`EFFECTS_SLICE` carries the version's mechanics keys the catalog reads (a background's fixed skills, a
    species' darkvision) as `effects_slice` does; nothing of a record without them."""
    moment = datetime(2026, 11, 30, 9, tzinfo=UTC)
    records = {
        "hb-aaaaaaaaaa": ("background", {"skill_proficiencies": ["stealth", "insight"], "languages": ["elvish"]}),
        "hb-aaaaaaaaab": ("species", {"darkvision": 60, "speed": 30, "skill_proficiencies": []}),
        "hb-aaaaaaaaac": ("species", {"darkvision": None}),
        "hb-aaaaaaaaad": ("feat", None),
    }
    for entry_id, (category, mechanics) in records.items():
        compendium = {"name_uk": entry_id, "data": {}}
        store.create(replace(new_entry(entry_id, visibility=Visibility.PUBLIC), category=category))
        store.add_version(EntryVersion(entry_id, 1, compendium, mechanics, "h", moment))

    for entry_id, (_, mechanics) in records.items():
        assert store.public_entry(entry_id).effects_record == effects_slice({"data": {}}, mechanics), entry_id
    assert store.public_entry("hb-aaaaaaaaab").effects_record["mechanics"] == {
        "darkvision": 60,
        "skill_proficiencies": [],
    }
    fake = InMemoryEntryStore()
    for entry_id, (category, mechanics) in records.items():
        fake.create(replace(new_entry(entry_id, visibility=Visibility.PUBLIC), category=category))
        fake.add_version(EntryVersion(entry_id, 1, {"name_uk": entry_id, "data": {}}, mechanics, "h", moment))
        assert fake.public_entry(entry_id).effects_record == store.public_entry(entry_id).effects_record
