"""The list paths on summaries (N1): the draft hash kept with every draft write, the `/mine` state read from it
(with the one-time backfill of rows saved before it was kept), and the constant number of store calls of every
list path, whatever the number of entries."""

import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from authoring.fakes import Counting, FixedClock, InMemoryEntryStore, RecordingBus, at

from homebrew.authoring.application import service as authoring_service
from homebrew.authoring.application.service import AuthoringService
from homebrew.authoring.domain.build import build_compendium, build_mechanics, normalize_data
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import NO_BUILD, EntryVersion, HomebrewEntry, Visibility, content_hash
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir

FIXTURES = Path(__file__).parent / "fixtures"
ALICE, BOB = "sub-alice", "sub-bob"


def spell(**changes) -> Draft:
    draft = Draft.from_json(json.loads((FIXTURES / "spell.json").read_text(encoding="utf-8")))
    return replace(draft, **changes)


@pytest.fixture(scope="module")
def contract() -> JsonFormatContract:
    return JsonFormatContract.load(repo_contract_dir())


class World:
    def __init__(self, contract: JsonFormatContract) -> None:
        self.contract = contract
        self.inner = InMemoryEntryStore()
        self.store = Counting(self.inner)
        self.clock = FixedClock(at(2026, 11, 30))
        self.service = AuthoringService(self.store, contract, self.clock, RecordingBus())

    def built_hash(self, entry_id: str, category: str, draft: Draft) -> str:
        compendium = build_compendium(entry_id, category, draft)
        compendium["data"] = normalize_data(compendium["data"], self.contract.data_keys(category))
        return content_hash(compendium, build_mechanics(entry_id, category, draft))

    def published(self, sub: str = ALICE, **changes) -> HomebrewEntry:
        entry = self.service.create(sub, "spell", spell(**changes))
        assert self.service.publish(sub, entry.id).changed
        return entry

    def legacy(self, entry_id: str, *, published: bool, draft: Draft | None = None) -> HomebrewEntry:
        """A row as written before migration 0002: no draft hash; published with the hash its draft builds."""
        entry = HomebrewEntry(id=entry_id, author_sub=ALICE, category="spell", draft=draft or spell())
        self.inner.create(entry)  # draft_hash None: not known yet
        if published:
            digest = self.built_hash(entry_id, "spell", spell())
            version = EntryVersion(entry_id, 1, {"name_uk": "Іскристий ланцюг"}, None, digest, at(2026, 11, 1))
            self.inner.add_version(version)
        return entry

    def states(self, sub: str = ALICE) -> dict[str, str]:
        return {row.entry.id: row.state for row in self.service.mine(sub)}


@pytest.fixture
def w(contract) -> World:
    return World(contract)


# --- the draft hash on every write ---------------------------------------------------


def test_create_stores_the_hash_publish_would_compute(w: World) -> None:
    entry = w.service.create(ALICE, "spell", spell())

    assert w.inner.draft_hashes[entry.id] == w.built_hash(entry.id, "spell", spell())
    w.service.publish(ALICE, entry.id)
    assert w.inner.draft_hashes[entry.id] == w.inner.latest(entry.id).hash


def test_a_draft_that_does_not_build_stores_no_build(w: World) -> None:
    entry = w.service.create(ALICE, "spell", spell(name_uk="  "))

    assert w.inner.draft_hashes[entry.id] == NO_BUILD
    assert NO_BUILD is not None and NO_BUILD == ""


def test_edit_stores_the_new_drafts_hash(w: World) -> None:
    entry = w.published()

    w.service.edit(ALICE, entry.id, spell(name_uk="Інша"), 1)
    assert w.inner.draft_hashes[entry.id] == w.built_hash(entry.id, "spell", spell(name_uk="Інша"))
    w.service.edit(ALICE, entry.id, spell(name_uk="  "), 2)  # an incomplete draft
    assert w.inner.draft_hashes[entry.id] == NO_BUILD


def test_fork_stores_the_hash_of_its_own_build(w: World) -> None:
    source = w.published()

    fork = w.service.fork(ALICE, source.id)

    # The fork's id is in its records (`id`, `url`), so its hash is its own, not the source's.
    assert w.inner.draft_hashes[fork.id] == w.built_hash(fork.id, "spell", spell())
    assert w.inner.draft_hashes[fork.id] != w.inner.draft_hashes[source.id]


# --- /mine state from the summaries --------------------------------------------------


def test_state_mapping(w: World) -> None:
    fresh = w.service.create(ALICE, "spell", spell())
    published = w.published()
    changed = w.published()
    w.service.edit(ALICE, changed.id, spell(name_uk="Інша"), 1)
    broken = w.published()
    w.service.edit(ALICE, broken.id, spell(name_uk="  "), 1)
    reverted = w.published()
    w.service.edit(ALICE, reverted.id, spell(name_uk="Інша"), 1)
    w.service.edit(ALICE, reverted.id, spell(), 2)

    assert w.states() == {
        fresh.id: "unpublished",
        published.id: "published",
        changed.id: "changed",
        broken.id: "changed",  # does not build: as before, `changed`
        reverted.id: "published",
    }


def test_mine_is_one_store_call_and_loads_no_draft(w: World) -> None:
    for n in range(12):
        entry = w.published(name_uk=f"Закляття {n}")
        if n % 3 == 0:
            w.service.edit(ALICE, entry.id, spell(name_uk="  "), 1)  # NO_BUILD: never rebuilt
    w.service.create(ALICE, "spell", spell())
    w.store.calls.clear()

    rows = w.service.mine(ALICE)

    assert len(rows) == 13
    assert dict(w.store.calls) == {"summaries_by_author": 1}


def test_mine_leaves_out_archived_entries_in_the_store(w: World) -> None:
    kept = w.service.create(ALICE, "spell", spell())
    gone = w.published()
    w.service.archive(ALICE, gone.id)

    assert [summary.id for summary in w.inner.summaries_by_author(ALICE)] == [kept.id]
    assert list(w.states()) == [kept.id]


def test_mine_lists_oldest_first_with_the_drafts_name(w: World) -> None:
    first = w.service.create(ALICE, "spell", spell(name_uk="Перше"))
    w.clock.current += timedelta(minutes=1)
    second = w.published(name_uk="Друге")
    w.service.edit(ALICE, second.id, spell(name_uk="Друге змінене"), 1)

    rows = w.service.mine(ALICE)

    assert [(row.entry.id, row.entry.name_uk) for row in rows] == [(first.id, "Перше"), (second.id, "Друге змінене")]


def test_backfill_computes_once_and_stores(w: World) -> None:
    same = w.legacy("hb-aaaaaaaaaa", published=True)
    other = w.legacy("hb-bbbbbbbbbb", published=True, draft=spell(name_uk="Інша"))
    unpublished = w.legacy("hb-cccccccccc", published=False)
    w.store.calls.clear()

    assert w.states() == {same.id: "published", other.id: "changed", unpublished.id: "unpublished"}

    # One draft read and one write per published row without a hash; the unpublished one needs none.
    assert dict(w.store.calls) == {"summaries_by_author": 1, "get": 2, "set_draft_hash": 2}
    assert w.inner.draft_hashes[same.id] == w.inner.latest(same.id).hash
    assert w.inner.draft_hashes[other.id] == w.built_hash(other.id, "spell", spell(name_uk="Інша"))
    assert w.inner.draft_hashes[unpublished.id] is None

    w.store.calls.clear()
    assert w.states() == {same.id: "published", other.id: "changed", unpublished.id: "unpublished"}
    assert dict(w.store.calls) == {"summaries_by_author": 1}  # converged


def test_backfill_of_a_draft_that_does_not_build_is_stored_as_no_build(w: World) -> None:
    entry = w.legacy("hb-aaaaaaaaaa", published=True, draft=spell(name_uk="  "))

    assert w.states() == {entry.id: "changed"}
    assert w.inner.draft_hashes[entry.id] == NO_BUILD
    w.store.calls.clear()
    assert w.states() == {entry.id: "changed"}
    assert dict(w.store.calls) == {"summaries_by_author": 1}  # "does not build" is known, not recomputed


def test_backfill_never_overwrites_a_newer_drafts_hash(w: World) -> None:
    entry = w.legacy("hb-aaaaaaaaaa", published=True)
    w.inner.save_draft(entry.id, spell(name_uk="Нова"), 1, "newer")

    w.inner.set_draft_hash(entry.id, 1, "stale")  # computed from revision 1, too late

    assert w.inner.draft_hashes[entry.id] == "newer"


# --- versions/latest and the dnd library: batched -----------------------------------


def test_latest_numbers_is_one_store_call_whatever_the_ids(w: World) -> None:
    ids = [w.published().id for _ in range(15)] + ["hb-aaaaaaaaaa", "nope"]
    hidden = w.published()
    w.service.set_sharing(ALICE, hidden.id, Visibility.PRIVATE, True)
    w.store.calls.clear()

    numbers = w.service.latest_numbers(BOB, [*ids, hidden.id])

    assert list(numbers) == ids[:15]  # in the order asked; unknown, malformed and private ones left out
    assert dict(w.store.calls) == {"summaries": 1}


def test_latest_numbers_of_nothing_valid_asks_nothing(w: World) -> None:
    assert w.service.latest_numbers(BOB, ["nope", "HB-AAAAAAAAAA"]) == {}
    assert dict(w.store.calls) == {}


def test_published_versions_keeps_the_access_rule_and_the_order(w: World) -> None:
    shared = w.published()
    hidden = w.published()
    w.service.set_sharing(ALICE, hidden.id, Visibility.PRIVATE, True)
    own = w.published(BOB)
    w.service.set_sharing(BOB, own.id, Visibility.PRIVATE, True)
    archived = w.published()
    w.service.archive(ALICE, archived.id)
    wanted = [(own.id, 1), (hidden.id, 1), (archived.id, 1), (shared.id, 2), (shared.id, 1), ("hb-aaaaaaaaaa", 1)]

    found = [(summary.id, version.n) for summary, version in w.service.published_versions(BOB, wanted)]

    assert found == [(own.id, 1), (archived.id, 1), (shared.id, 1)]  # no v2 of `shared`, nothing of `hidden`


def test_published_versions_loads_a_few_bodies_per_query(w: World) -> None:
    entries = [w.published(name_uk=f"Закляття {n}") for n in range(19)]
    w.store.calls.clear()

    versions = w.service.published_versions(BOB, [(entry.id, 1) for entry in entries])

    assert dict(w.store.calls) == {"summaries": 1}  # the access check, before any body
    found = list(versions)
    assert [summary.id for summary, _ in found] == [entry.id for entry in entries]
    batches = -(-19 // authoring_service.VERSIONS_PER_QUERY)
    assert dict(w.store.calls) == {"summaries": 1, "versions_of": batches}


def test_summaries_for_other_contexts(w: World) -> None:
    live = w.published(name_uk="Жива")
    w.service.edit(ALICE, live.id, spell(name_uk="Жива змінена"), 1)
    gone = w.published()
    w.service.archive(ALICE, gone.id)
    w.store.calls.clear()

    [summary] = w.service.summaries_of(ALICE)
    assert (summary.id, summary.name_uk, summary.latest_name_uk, summary.latest_version) == (
        live.id,
        "Жива змінена",
        "Жива",
        1,
    )
    found = w.service.summaries([gone.id, "nope", live.id, gone.id])
    assert [(s.id, s.archived_at is not None) for s in found] == [(gone.id, True), (live.id, False)]
    assert dict(w.store.calls) == {"summaries_by_author": 1, "summaries": 1}
