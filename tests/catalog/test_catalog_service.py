"""`CatalogService` and its event handlers on an in-memory store and a fake source."""

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from homebrew.catalog.application.service import PAGE_SIZE, CatalogService, subscribe
from homebrew.catalog.domain.catalog import CatalogEntry, CatalogQuery
from homebrew.catalog.domain.errors import SignInRequired
from homebrew.catalog.infrastructure.memory import InMemoryCatalogStore
from homebrew.shared.events import AccountsMerged, EntryArchived, EventBus, SharingChanged, VersionPublished

ALICE, BOB = "sub-alice", "sub-bob"


def row(entry_id: str, author: str = ALICE, *, day: int = 1, **facets: str | int) -> CatalogEntry:
    return CatalogEntry(
        entry_id=entry_id,
        category="spell",
        name_uk=f"Назва {entry_id}",
        name_en=None,
        facets=dict(facets),
        author_sub=author,
        show_author=True,
        latest_version=1,
        published_at=datetime(2026, 11, day, tzinfo=UTC),
    )


class FakeSource:
    """What authoring says is public right now; tests flip entries in and out."""

    def __init__(self) -> None:
        self.public: dict[str, CatalogEntry] = {}

    def entry(self, entry_id: str) -> CatalogEntry | None:
        return self.public.get(entry_id)

    def all(self) -> list[CatalogEntry]:
        return list(self.public.values())


class World:
    def __init__(self) -> None:
        self.store = InMemoryCatalogStore()
        self.source = FakeSource()
        self.service = CatalogService(self.store, self.source)
        self.bus = EventBus()
        subscribe(self.bus, self.service)

    def ids(self) -> list[str]:
        return [entry.entry_id for entry in self.store.search(CatalogQuery(), 1000).items]


@pytest.fixture
def world() -> World:
    return World()


def test_refresh_upserts_public_published(world: World) -> None:
    world.source.public["hb-aaaaaaaaaa"] = row("hb-aaaaaaaaaa")

    world.bus.publish(VersionPublished(entry_id="hb-aaaaaaaaaa", n=1, author_sub=ALICE))

    assert world.ids() == ["hb-aaaaaaaaaa"]


def test_refresh_deletes_when_link_private_or_archived(world: World) -> None:
    world.source.public["hb-aaaaaaaaaa"] = row("hb-aaaaaaaaaa")
    world.service.refresh("hb-aaaaaaaaaa")
    assert world.ids() == ["hb-aaaaaaaaaa"]

    del world.source.public["hb-aaaaaaaaaa"]  # back to link or private
    world.bus.publish(SharingChanged(entry_id="hb-aaaaaaaaaa", visibility="link", show_author=True))
    assert world.ids() == []

    world.source.public["hb-aaaaaaaaaa"] = row("hb-aaaaaaaaaa")  # public again
    world.bus.publish(SharingChanged(entry_id="hb-aaaaaaaaaa", visibility="public", show_author=True))
    assert world.ids() == ["hb-aaaaaaaaaa"]

    del world.source.public["hb-aaaaaaaaaa"]  # archived
    world.bus.publish(EntryArchived(entry_id="hb-aaaaaaaaaa"))
    assert world.ids() == []


def test_repeated_and_out_of_order_events_converge(world: World) -> None:
    world.source.public["hb-aaaaaaaaaa"] = row("hb-aaaaaaaaaa")
    world.bus.publish(VersionPublished(entry_id="hb-aaaaaaaaaa", n=1, author_sub=ALICE))
    world.source.public["hb-aaaaaaaaaa"] = replace(row("hb-aaaaaaaaaa"), latest_version=2, name_uk="Нова назва")
    world.bus.publish(VersionPublished(entry_id="hb-aaaaaaaaaa", n=2, author_sub=ALICE))
    assert [e.latest_version for e in world.store.search(CatalogQuery(), 10).items] == [2]

    # The entry turned private, then a stale "public" event for it arrives late (and twice).
    del world.source.public["hb-aaaaaaaaaa"]
    world.bus.publish(SharingChanged(entry_id="hb-aaaaaaaaaa", visibility="private", show_author=True))
    stale = SharingChanged(entry_id="hb-aaaaaaaaaa", visibility="public", show_author=True)
    world.bus.publish(stale)
    world.bus.publish(stale)

    assert world.ids() == []

    # And repeats of a current event leave exactly one row.
    world.source.public["hb-bbbbbbbbbb"] = row("hb-bbbbbbbbbb")
    for _ in range(3):
        world.bus.publish(VersionPublished(entry_id="hb-bbbbbbbbbb", n=1, author_sub=ALICE))
    assert world.ids() == ["hb-bbbbbbbbbb"]


def test_failing_source_does_not_break_the_publisher(world: World) -> None:
    class Broken(FakeSource):
        def entry(self, entry_id: str) -> CatalogEntry | None:
            raise RuntimeError("database down")

    broken = World()
    broken.service = CatalogService(broken.store, Broken())
    broken.bus = EventBus()
    subscribe(broken.bus, broken.service)

    broken.bus.publish(VersionPublished(entry_id="hb-aaaaaaaaaa", n=1, author_sub=ALICE))  # no raise


def test_merge_reassigns_author(world: World) -> None:
    world.source.public["hb-aaaaaaaaaa"] = row("hb-aaaaaaaaaa", ALICE)
    world.source.public["hb-bbbbbbbbbb"] = row("hb-bbbbbbbbbb", BOB)
    world.service.rebuild_if_empty()

    world.bus.publish(AccountsMerged(from_sub=ALICE, to_sub=BOB))

    authors = {e.entry_id: e.author_sub for e in world.store.search(CatalogQuery(), 10).items}
    assert authors == {"hb-aaaaaaaaaa": BOB, "hb-bbbbbbbbbb": BOB}


def test_anonymous_page_two_raises_sign_in_required(world: World) -> None:
    for i in range(PAGE_SIZE + 1):
        world.source.public[f"hb-{i:010d}"] = row(f"hb-{i:010d}", day=1 + i % 28)
    world.service.rebuild_if_empty()

    first = world.service.search(CatalogQuery(page=1), signed_in=False)
    assert (len(first.items), first.pages, first.total) == (PAGE_SIZE, 2, PAGE_SIZE + 1)
    with pytest.raises(SignInRequired):
        world.service.search(CatalogQuery(page=2), signed_in=False)
    second = world.service.search(CatalogQuery(page=2), signed_in=True)
    assert len(second.items) == 1


def test_rebuild_if_empty_fills_once(world: World) -> None:
    world.source.public["hb-aaaaaaaaaa"] = row("hb-aaaaaaaaaa")
    world.source.public["hb-bbbbbbbbbb"] = row("hb-bbbbbbbbbb", day=2)

    assert world.service.rebuild_if_empty() == 2
    assert world.service.rebuild_if_empty() == 0
    assert sorted(world.ids()) == ["hb-aaaaaaaaaa", "hb-bbbbbbbbbb"]


def test_store_filters_and_sitemap(world: World) -> None:
    world.store.upsert(row("hb-aaaaaaaaaa", level=3, day=1))
    world.store.upsert(replace(row("hb-bbbbbbbbbb", day=2), category="item", facets={"rarity": "rare"}))

    assert [e.entry_id for e in world.store.search(CatalogQuery(kind="item"), 10).items] == ["hb-bbbbbbbbbb"]
    assert [e.entry_id for e in world.store.search(CatalogQuery(level=3), 10).items] == ["hb-aaaaaaaaaa"]
    assert [e.entry_id for e in world.store.search(CatalogQuery(rarity="rare"), 10).items] == ["hb-bbbbbbbbbb"]
    assert [e.entry_id for e in world.store.search(CatalogQuery(q="aaaa"), 10).items] == ["hb-aaaaaaaaaa"]
    assert [i for i, _ in world.store.sitemap(0, 1)] == ["hb-bbbbbbbbbb"]
    assert [i for i, _ in world.store.sitemap(1, 5)] == ["hb-aaaaaaaaaa"]
