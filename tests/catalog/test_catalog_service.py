"""`CatalogService` and its event handlers on an in-memory store and a fake source."""

from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime

import pytest
from catalog import author_handle_scenarios as scenarios
from catalog.kind_facet_cases import CASES, author_handles, resolved, seeded_rows

from homebrew.catalog.application.service import PAGE_SIZE, RECONCILE_BATCH, CatalogService, subscribe
from homebrew.catalog.domain.catalog import KINDS, CatalogEntry, CatalogQuery
from homebrew.catalog.domain.errors import InvalidPage, SignInRequired
from homebrew.catalog.infrastructure.memory import InMemoryCatalogStore
from homebrew.shared.events import (
    AccountsMerged,
    EntryArchived,
    EntrySaved,
    EntryUnsaved,
    EventBus,
    SharingChanged,
    VersionPublished,
)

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
    """What authoring says is public right now; tests flip entries in and out. As authoring: one entry comes with
    its description (`""` when it has none), the list of all of them without."""

    def __init__(self) -> None:
        self.public: dict[str, CatalogEntry] = {}
        self.batch_sizes: list[int] = []

    def entry(self, entry_id: str) -> CatalogEntry | None:
        found = self.public.get(entry_id)
        return replace(found, text_uk=found.text_uk or "") if found else None

    def batches(self, size: int) -> Iterator[list[CatalogEntry]]:
        self.batch_sizes.append(size)
        rows = [replace(entry, text_uk=None) for _, entry in sorted(self.public.items())]
        for start in range(0, len(rows), size):
            yield rows[start : start + size]


class World:
    def __init__(self) -> None:
        #: Who holds each entry in their library.
        self.saves: dict[str, set[str]] = {}
        self.store = InMemoryCatalogStore(lambda entry_id: self.saves.get(entry_id, set()))
        self.source = FakeSource()
        self.reported: list[BaseException] = []
        self.service = CatalogService(self.store, self.source, self.reported.append)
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


def test_failing_source_fails_closed_and_reports(world: World) -> None:
    class Broken(FakeSource):
        def entry(self, entry_id: str) -> CatalogEntry | None:
            raise RuntimeError("database down")

    world.store.upsert(row("hb-aaaaaaaaaa"))  # listed while public
    world.store.upsert(row("hb-bbbbbbbbbb"))  # an unrelated row stays
    world.service = CatalogService(world.store, Broken(), world.reported.append)
    world.bus = EventBus()
    subscribe(world.bus, world.service)

    world.bus.publish(SharingChanged(entry_id="hb-aaaaaaaaaa", visibility="private", show_author=True))  # no raise

    assert world.ids() == ["hb-bbbbbbbbbb"]
    assert [str(error) for error in world.reported] == ["database down"]


def test_merge_reassigns_author(world: World) -> None:
    world.source.public["hb-aaaaaaaaaa"] = row("hb-aaaaaaaaaa", ALICE)
    world.source.public["hb-bbbbbbbbbb"] = row("hb-bbbbbbbbbb", BOB)
    world.source.public["hb-cccccccccc"] = row("hb-cccccccccc", "sub-carol")
    world.service.rebuild_if_empty()

    world.bus.publish(AccountsMerged(from_sub=ALICE, to_sub=BOB))

    authors = {e.entry_id: e.author_sub for e in world.store.search(CatalogQuery(), 10).items}
    assert authors == {"hb-aaaaaaaaaa": BOB, "hb-bbbbbbbbbb": BOB, "hb-cccccccccc": "sub-carol"}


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
    assert world.store.search(CatalogQuery(), 10).total == 2


def test_reconcile_repairs_stale_rows(world: World) -> None:
    world.store.upsert(row("hb-stale00000"))  # no longer public
    world.store.upsert(replace(row("hb-aaaaaaaaaa"), name_uk="Стара назва"))
    world.source.public["hb-aaaaaaaaaa"] = row("hb-aaaaaaaaaa")
    world.source.public["hb-bbbbbbbbbb"] = row("hb-bbbbbbbbbb", day=2)

    assert world.service.reconcile() == 2

    assert sorted(world.ids()) == ["hb-aaaaaaaaaa", "hb-bbbbbbbbbb"]
    assert world.store.search(CatalogQuery(q="Стара"), 10).total == 0
    assert world.service.rebuild_if_empty() == 0  # not empty: left alone
    assert world.service.reconcile() == 2  # and reconcile is repeatable


@pytest.mark.parametrize("page", [0, -1, 1001])
@pytest.mark.parametrize("signed_in", [False, True])
def test_bad_page_is_invalid_before_the_sign_in_gate(world: World, page: int, signed_in: bool) -> None:
    with pytest.raises(InvalidPage):
        world.service.search(CatalogQuery(page=page), signed_in=signed_in)


def test_empty_result_has_one_page_and_a_page_past_the_end_is_empty(world: World) -> None:
    empty = world.service.search(CatalogQuery(), signed_in=False)
    assert (empty.items, empty.pages, empty.total) == ([], 1, 0)
    world.store.upsert(row("hb-aaaaaaaaaa"))
    past = world.service.search(CatalogQuery(page=5), signed_in=True)
    assert (past.items, past.pages, past.total) == ([], 1, 1)


def test_store_filters_and_sitemap(world: World) -> None:
    world.store.upsert(row("hb-aaaaaaaaaa", level=3, day=1))
    world.store.upsert(replace(row("hb-bbbbbbbbbb", day=2), category="item", facets={"rarity": "rare"}))

    assert [e.entry_id for e in world.store.search(CatalogQuery(kind="item"), 10).items] == ["hb-bbbbbbbbbb"]
    assert [e.entry_id for e in world.store.search(CatalogQuery(level=3), 10).items] == ["hb-aaaaaaaaaa"]
    assert [e.entry_id for e in world.store.search(CatalogQuery(rarity="rare"), 10).items] == ["hb-bbbbbbbbbb"]
    assert [e.entry_id for e in world.store.search(CatalogQuery(q="aaaa"), 10).items] == ["hb-aaaaaaaaaa"]
    assert [i for i, _ in world.store.sitemap(0, 1)] == ["hb-bbbbbbbbbb"]
    assert [i for i, _ in world.store.sitemap(1, 5)] == ["hb-aaaaaaaaaa"]


# --- «Найчастіше додають» and the description search ----------------------------------------------------------------


def counts(world: World) -> dict[str, int]:
    return {e.entry_id: e.library_count for e in world.store.search(CatalogQuery(), 1000).items}


def test_saves_and_unsaves_recount_the_row(world: World) -> None:
    world.source.public["hb-aaaaaaaaaa"] = row("hb-aaaaaaaaaa", ALICE)
    world.service.refresh("hb-aaaaaaaaaa")

    world.saves["hb-aaaaaaaaaa"] = {BOB}
    world.bus.publish(EntrySaved(sub=BOB, entry_id="hb-aaaaaaaaaa"))
    assert counts(world) == {"hb-aaaaaaaaaa": 1}

    world.saves["hb-aaaaaaaaaa"] = set()
    world.bus.publish(EntryUnsaved(sub=BOB, entry_id="hb-aaaaaaaaaa"))
    assert counts(world) == {"hb-aaaaaaaaaa": 0}

    world.bus.publish(EntrySaved(sub=BOB, entry_id="hb-unknown000"))  # no row: nothing to count, no failure
    assert counts(world) == {"hb-aaaaaaaaaa": 0}


def test_the_authors_own_save_does_not_count(world: World) -> None:
    world.saves["hb-aaaaaaaaaa"] = {ALICE, BOB, "sub-carol"}
    world.source.public["hb-aaaaaaaaaa"] = row("hb-aaaaaaaaaa", ALICE)

    world.service.refresh("hb-aaaaaaaaaa")  # a row written by a refresh is counted too

    assert counts(world) == {"hb-aaaaaaaaaa": 2}


def test_a_failing_recount_never_fails_the_save_and_is_reported(world: World) -> None:
    def broken(entry_id: str) -> None:
        raise RuntimeError("database down")

    world.store.recount = broken  # type: ignore[method-assign]

    world.bus.publish(EntrySaved(sub=BOB, entry_id="hb-aaaaaaaaaa"))  # no raise

    assert [str(error) for error in world.reported] == ["database down"]


def test_a_merge_counts_again_and_a_save_of_ones_own_entry_stops_counting(world: World) -> None:
    world.source.public["hb-aaaaaaaaaa"] = row("hb-aaaaaaaaaa", ALICE)
    world.saves["hb-aaaaaaaaaa"] = {BOB, "sub-carol"}
    world.service.rebuild_if_empty()
    assert counts(world) == {"hb-aaaaaaaaaa": 2}

    world.saves["hb-aaaaaaaaaa"] = {ALICE, "sub-carol"}  # the library moved Bob's save to Alice first
    world.bus.publish(AccountsMerged(from_sub=BOB, to_sub=ALICE))

    assert counts(world) == {"hb-aaaaaaaaaa": 1}


def test_reconcile_counts_every_row_and_fills_the_missing_descriptions(world: World) -> None:
    world.store.upsert(row("hb-aaaaaaaaaa"))  # a row from before descriptions were searched
    world.source.public["hb-aaaaaaaaaa"] = replace(row("hb-aaaaaaaaaa"), text_uk="Хмара отрути.")
    world.source.public["hb-bbbbbbbbbb"] = replace(row("hb-bbbbbbbbbb", day=2), text_uk="Стіна вогню.")
    world.saves["hb-bbbbbbbbbb"] = {BOB}

    assert world.service.reconcile() == 2

    assert counts(world) == {"hb-aaaaaaaaaa": 0, "hb-bbbbbbbbbb": 1}
    assert world.store.unread() == set()
    found = world.service.search(CatalogQuery(q="отрути", in_text=True), signed_in=False).items
    assert [e.entry_id for e in found] == ["hb-aaaaaaaaaa"]


def test_the_bulk_list_keeps_a_description_of_the_same_version_only(world: World) -> None:
    world.source.public["hb-aaaaaaaaaa"] = replace(row("hb-aaaaaaaaaa"), text_uk="Хмара отрути.")
    world.service.refresh("hb-aaaaaaaaaa")

    world.store.upsert(replace(row("hb-aaaaaaaaaa"), text_uk=None))  # the same version without the text
    assert world.store.unread() == set()

    world.store.upsert(replace(row("hb-aaaaaaaaaa"), latest_version=2, text_uk=None))  # a newer one
    assert world.store.unread() == {"hb-aaaaaaaaaa"}


def test_popular_orders_fewer_than_five_players_as_none(world: World) -> None:
    """One save and four saves both sort as none: the order must not tell one player's library; ties newest first."""
    world.source.public["hb-aaaaaaaaaa"] = row("hb-aaaaaaaaaa", day=1)
    world.source.public["hb-bbbbbbbbbb"] = row("hb-bbbbbbbbbb", day=2)
    world.source.public["hb-cccccccccc"] = row("hb-cccccccccc", day=3)  # the newest
    world.saves["hb-aaaaaaaaaa"] = {f"sub-{n}" for n in range(4)}
    world.saves["hb-bbbbbbbbbb"] = {"sub-1"}
    world.service.reconcile()

    popular = world.service.search(CatalogQuery(sort="popular"), signed_in=False).items
    assert [e.entry_id for e in popular] == ["hb-cccccccccc", "hb-bbbbbbbbbb", "hb-aaaaaaaaaa"]

    world.saves["hb-aaaaaaaaaa"].add("sub-4")  # five: now it counts
    world.service.recount("hb-aaaaaaaaaa")
    popular = world.service.search(CatalogQuery(sort="popular"), signed_in=False).items
    assert [e.entry_id for e in popular] == ["hb-aaaaaaaaaa", "hb-cccccccccc", "hb-bbbbbbbbbb"]


def test_reconcile_reads_the_source_in_batches(world: World) -> None:
    for n in range(RECONCILE_BATCH * 2 + 1):
        world.source.public[f"hb-{n:010d}"] = row(f"hb-{n:010d}", day=1 + n % 28)

    assert world.service.reconcile() == RECONCILE_BATCH * 2 + 1

    assert world.source.batch_sizes == [RECONCILE_BATCH]
    assert len(world.ids()) == RECONCILE_BATCH * 2 + 1


def test_one_failing_description_does_not_stop_the_others(world: World) -> None:
    class Flaky(FakeSource):
        def entry(self, entry_id: str) -> CatalogEntry | None:
            if entry_id == "hb-bbbbbbbbbb":
                raise RuntimeError("one bad record")
            return super().entry(entry_id)

    source = Flaky()
    for entry_id in ("hb-aaaaaaaaaa", "hb-bbbbbbbbbb", "hb-cccccccccc"):
        source.public[entry_id] = replace(row(entry_id), text_uk="Опис.")
    service = CatalogService(world.store, source, world.reported.append)

    assert service.reconcile() == 3

    assert world.store.unread() == {"hb-bbbbbbbbbb"}  # the others were read; it waits for the next start
    assert [str(error) for error in world.reported] == ["one bad record"]
    assert sorted(world.ids()) == ["hb-aaaaaaaaaa", "hb-bbbbbbbbbb", "hb-cccccccccc"]


EFFECTS = {"coverage": "full", "effects": ["sense"], "tags": ["senses"], "spells": []}


def test_the_bulk_list_keeps_the_effect_facets_of_the_same_version_only(world: World) -> None:
    """A batch has only the category's own facets (no body): the row keeps the effect facets its version was read
    with, and a newer version has none until it is read whole."""
    item = replace(row("hb-aaaaaaaaaa", rarity="rare"), category="item")
    world.source.public[item.entry_id] = replace(item, facets=item.facets | EFFECTS, text_uk="Окуляри.")
    world.service.refresh(item.entry_id)

    world.store.upsert(replace(item, facets={"rarity": "uncommon", "tags": ["batch"]}))  # the same version, a batch
    [kept] = world.service.search(CatalogQuery(kind="item", effect="sense"), signed_in=False).items
    assert kept.facets == EFFECTS | {"rarity": "uncommon", "tags": ["batch"]}  # the batch's own keys win

    world.store.upsert(replace(item, latest_version=2))  # a newer version, from a batch
    assert world.service.search(CatalogQuery(effect="sense"), signed_in=False).items == []
    assert world.store.unread() == {item.entry_id}

    world.source.public[item.entry_id] = replace(world.source.public[item.entry_id], latest_version=2)
    world.service.reconcile()
    assert [e.entry_id for e in world.service.search(CatalogQuery(effect="sense"), signed_in=False).items] == [
        item.entry_id
    ]


def test_a_newer_read_revision_reads_every_row_again(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    world.source.public["hb-aaaaaaaaaa"] = replace(row("hb-aaaaaaaaaa"), text_uk="Опис.")
    world.service.reconcile()
    assert world.store.unread() == set()

    monkeypatch.setattr("homebrew.catalog.infrastructure.memory.READ_REVISION", 99)

    assert world.store.unread() == {"hb-aaaaaaaaaa"}
    world.service.reconcile()
    assert world.store.unread() == set()


def test_effect_filters_search_the_facets(world: World) -> None:
    world.source.public["hb-aaaaaaaaaa"] = replace(row("hb-aaaaaaaaaa"), category="feat", facets=dict(EFFECTS))
    world.source.public["hb-bbbbbbbbbb"] = replace(
        row("hb-bbbbbbbbbb"), category="item", facets={"coverage": "none", "effects": [], "charges": False}
    )
    world.service.reconcile()

    def found(**query: object) -> list[str]:
        return [e.entry_id for e in world.service.search(CatalogQuery(**query), signed_in=False).items]

    assert found(effect="sense") == ["hb-aaaaaaaaaa"]
    assert found(tag="senses", coverage="full") == ["hb-aaaaaaaaaa"]
    assert found(coverage="none") == ["hb-bbbbbbbbbb"]
    assert found(kind="item", charges=False) == ["hb-bbbbbbbbbb"]
    assert found(kind="item", charges=True) == []


# --- «Що є в каталозі»: the count of each kind ----------------------------------------------------------------------


def test_kinds_count_what_the_anonymous_search_lists_in_the_landing_order(world: World) -> None:
    layout = {"spell": 3, "item": 2, "background": 30, "class": 1}  # 30: more than one page of the search
    for kind, many in layout.items():
        for n in range(many):
            entry_id = f"hb-{kind[:4]}{n:06d}"
            world.source.public[entry_id] = replace(row(entry_id, day=1 + n % 28), category=kind)
    world.service.reconcile()

    counts = world.service.kinds()

    assert [kind for kind, _ in counts] == list(KINDS)
    assert KINDS == ("class", "subclass", "species", "background", "feat", "optionalfeature", "spell", "item")
    assert dict(counts) == {kind: layout.get(kind, 0) for kind in KINDS}  # a kind with nothing is 0
    for kind, count in counts:
        assert count == world.service.search(CatalogQuery(kind=kind), signed_in=False).total


def test_kinds_leave_out_what_the_catalog_does_not_list(world: World) -> None:
    for entry_id in ("hb-aaaaaaaaaa", "hb-bbbbbbbbbb", "hb-cccccccccc"):
        world.source.public[entry_id] = row(entry_id)
    world.service.reconcile()
    assert dict(world.service.kinds())["spell"] == 3

    del world.source.public["hb-aaaaaaaaaa"]  # made private
    world.bus.publish(SharingChanged(entry_id="hb-aaaaaaaaaa", visibility="private", show_author=True))
    del world.source.public["hb-bbbbbbbbbb"]  # archived
    world.bus.publish(EntryArchived(entry_id="hb-bbbbbbbbbb"))

    assert dict(world.service.kinds())["spell"] == 1


# --- the kind filters (plan 2026-12-02-catalog-facets, Task 1) -------------------------------------------------------


@pytest.mark.parametrize(("query", "expected"), CASES)
def test_kind_filters_find_the_right_rows(world: World, query: dict, expected: list[str]) -> None:
    """The same cases as PostgreSQL's (`integration/test_postgres_catalog`): a reconcile's batch writes the rows."""
    for seeded in seeded_rows():
        world.source.public[seeded.entry_id] = seeded
    world.service.reconcile()
    handles = author_handles(world.service.search(CatalogQuery(), signed_in=False).items)

    page = world.service.search(CatalogQuery(**resolved(query, handles)), signed_in=False)

    assert [item.name_uk for item in page.items] == expected
    assert page.total == len(expected)


# --- authors' handles (plan 2026-12-02-catalog-facets, Task 3, decision D3 as re-ruled) ------------------------------


def memory_put(store: InMemoryCatalogStore) -> scenarios.Put:
    def put(entry_id: str, sub: str, show: bool) -> None:
        store.upsert(replace(row(entry_id, sub), show_author=show))

    return put


def test_handles_are_made_once_kept_and_shown_only_for_shown_rows() -> None:
    store = InMemoryCatalogStore()
    scenarios.handles_are_made_once_kept_and_shown_only_for_shown_rows(store, memory_put(store))


def test_a_merge_keeps_the_targets_handle_or_gives_it_one() -> None:
    store = InMemoryCatalogStore()
    scenarios.a_merge_keeps_the_targets_handle_or_gives_it_one(store, memory_put(store))


def test_a_taken_handle_is_never_given_to_another_author() -> None:
    new_handle = scenarios.Fixed()
    store = InMemoryCatalogStore(new_handle=new_handle)
    scenarios.a_taken_handle_is_never_given_to_another_author(store, memory_put(store), new_handle)


def test_handles_are_random_not_derived_from_the_sub() -> None:
    """Two stores, the same authors and rows: different handles (a hash of the sub would give the same)."""
    first, second = InMemoryCatalogStore(), InMemoryCatalogStore()
    for store in (first, second):
        memory_put(store)(scenarios.A, ALICE, True)

    assert scenarios.shown(first)[scenarios.A] != scenarios.shown(second)[scenarios.A]


def test_what_an_upsert_says_of_the_handle_is_ignored() -> None:
    store = InMemoryCatalogStore()
    store.upsert(replace(row(scenarios.A), author_handle="aforgedxxxx"))
    store.upsert(replace(row(scenarios.B, "sub-hidden"), show_author=False, author_handle="ahiddenxxxx"))

    handles = scenarios.shown(store)
    assert handles[scenarios.A] != "aforgedxxxx"
    assert handles[scenarios.B] is None
    assert scenarios.found(store, "aforgedxxxx") == scenarios.found(store, "ahiddenxxxx") == []
