"""`LibraryService` on fakes: what is saveable, what the list shows, and the account merge."""

from dataclasses import replace

import pytest
from authoring.fakes import FixedClock, RecordingBus, at
from library.fakes import FakeCatalog, InMemoryLibraryStore

from homebrew.library.application.service import LibraryService
from homebrew.library.domain.errors import NotSaveable
from homebrew.shared.events import AccountsMerged, EntrySaved, EntryUnsaved

ALICE, BOB = "sub-alice", "sub-bob"


class World:
    def __init__(self) -> None:
        self.store = InMemoryLibraryStore()
        self.catalog = FakeCatalog()
        self.bus = RecordingBus()
        self.clock = FixedClock(at(2026, 11, 30))
        self.service = LibraryService(self.store, self.catalog, self.bus, self.clock)


@pytest.fixture
def world() -> World:
    return World()


def test_created_appears_after_v1(world: World) -> None:
    world.catalog.add("hb-aaaaaaaaaa", ALICE)
    world.catalog.add("hb-bbbbbbbbbb", ALICE, latest_version=0)  # a draft never published
    world.catalog.add("hb-cccccccccc", ALICE, archived=True)

    items = world.service.items(ALICE)

    assert [(i.entry_id, i.origin, i.available) for i in items] == [("hb-aaaaaaaaaa", "created", True)]


def test_save_link_entry(world: World) -> None:
    world.catalog.add("hb-aaaaaaaaaa", ALICE)

    world.service.save(BOB, "hb-aaaaaaaaaa")

    [item] = world.service.items(BOB)
    assert (item.entry_id, item.origin, item.available, item.author_name) == ("hb-aaaaaaaaaa", "saved", True, "Аліса")
    assert [(e.sub, e.entry_id) for e in world.bus.of(EntrySaved)] == [(BOB, "hb-aaaaaaaaaa")]


@pytest.mark.parametrize("changes", [{"shared": False}, {"archived": True}, {"latest_version": 0}])
def test_cannot_save_private_archived_or_unpublished(world: World, changes: dict) -> None:
    world.catalog.add("hb-aaaaaaaaaa", ALICE, **changes)

    with pytest.raises(NotSaveable):
        world.service.save(BOB, "hb-aaaaaaaaaa")

    assert world.store.rows == {}


def test_cannot_save_unknown(world: World) -> None:
    with pytest.raises(NotSaveable):
        world.service.save(BOB, "hb-zzzzzzzzzz")


def test_saved_then_private_shows_unavailable(world: World) -> None:
    world.catalog.add("hb-aaaaaaaaaa", ALICE)
    world.service.save(BOB, "hb-aaaaaaaaaa")

    world.catalog.views["hb-aaaaaaaaaa"] = replace(world.catalog.views["hb-aaaaaaaaaa"], shared=False)
    [private] = world.service.items(BOB)
    world.catalog.views["hb-aaaaaaaaaa"] = replace(world.catalog.views["hb-aaaaaaaaaa"], shared=True, archived=True)
    [archived] = world.service.items(BOB)

    assert (private.available, private.name_uk, private.category) == (False, "Назва hb-aaaaaaaaaa", "spell")
    assert (archived.available, archived.name_uk) == (False, "Назва hb-aaaaaaaaaa")


def test_save_twice_is_one_row(world: World) -> None:
    world.catalog.add("hb-aaaaaaaaaa", ALICE)

    world.service.save(BOB, "hb-aaaaaaaaaa")
    world.service.save(BOB, "hb-aaaaaaaaaa")

    assert list(world.store.rows) == [(BOB, "hb-aaaaaaaaaa")]
    assert len(world.bus.of(EntrySaved)) == 1


def test_saving_own_entry_is_a_noop(world: World) -> None:
    world.catalog.add("hb-aaaaaaaaaa", ALICE, shared=False)

    world.service.save(ALICE, "hb-aaaaaaaaaa")

    assert world.store.rows == {}
    assert world.bus.of(EntrySaved) == []
    assert [i.origin for i in world.service.items(ALICE)] == ["created"]


def test_author_name_only_when_shown(world: World) -> None:
    world.catalog.add("hb-aaaaaaaaaa", ALICE, author_name=None)
    world.service.save(BOB, "hb-aaaaaaaaaa")

    assert world.service.items(BOB)[0].author_name is None


def test_unsave(world: World) -> None:
    world.catalog.add("hb-aaaaaaaaaa", ALICE)
    world.service.save(BOB, "hb-aaaaaaaaaa")

    world.service.unsave(BOB, "hb-aaaaaaaaaa")
    world.service.unsave(BOB, "hb-aaaaaaaaaa")

    assert world.service.items(BOB) == []
    assert [(e.sub, e.entry_id) for e in world.bus.of(EntryUnsaved)] == [(BOB, "hb-aaaaaaaaaa")]


def test_created_come_first_then_saved(world: World) -> None:
    world.catalog.add("hb-aaaaaaaaaa", ALICE)
    world.catalog.add("hb-bbbbbbbbbb", BOB)
    world.service.save(BOB, "hb-aaaaaaaaaa")

    assert [(i.entry_id, i.origin) for i in world.service.items(BOB)] == [
        ("hb-bbbbbbbbbb", "created"),
        ("hb-aaaaaaaaaa", "saved"),
    ]


def test_merge_with_a_save_both_had(world: World) -> None:
    world.catalog.add("hb-aaaaaaaaaa", "sub-carol")
    world.catalog.add("hb-bbbbbbbbbb", "sub-carol")
    world.service.save(ALICE, "hb-aaaaaaaaaa")  # both accounts saved it
    world.service.save(BOB, "hb-aaaaaaaaaa")
    world.service.save(BOB, "hb-bbbbbbbbbb")
    world.bus.subscribe(AccountsMerged, world.service.on_accounts_merged)

    world.bus.publish(AccountsMerged(from_sub=BOB, to_sub=ALICE))

    assert sorted(world.store.rows) == [(ALICE, "hb-aaaaaaaaaa"), (ALICE, "hb-bbbbbbbbbb")]
