"""The list paths on summaries (N1): the draft hash kept with every draft write, the `/mine` state read from it
(recomputed once when the stored hash does not count: none stored, the draft saved without it, or another build),
and the constant number of store calls of every list path, whatever the number of entries."""

import json
import logging
from dataclasses import replace
from datetime import timedelta
from importlib import resources
from pathlib import Path

import pytest
from authoring.fakes import Counting, FixedClock, InMemoryEntryStore, RecordingBus, at

from homebrew.authoring.application import service as authoring_service
from homebrew.authoring.application.build_key import BUILDER_FILES, build_key, key_of
from homebrew.authoring.application.service import AuthoringService
from homebrew.authoring.domain.build import build_compendium, build_mechanics, normalize_data
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import NO_BUILD, DraftHash, EntryVersion, HomebrewEntry, Visibility, content_hash
from homebrew.authoring.infrastructure import json_contract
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
        self.service = self.release(build_key(contract))

    def release(self, build: str) -> AuthoringService:
        """The service as a release with this build key runs it, on the same store."""
        self.service = AuthoringService(self.store, self.contract, self.clock, RecordingBus(), build=build)
        return self.service

    def built_hash(self, entry_id: str, category: str, draft: Draft) -> str:
        compendium = build_compendium(entry_id, category, draft)
        compendium["data"] = normalize_data(compendium["data"], self.contract.data_keys(category))
        return content_hash(compendium, build_mechanics(entry_id, category, draft))

    def published(self, sub: str = ALICE, **changes) -> HomebrewEntry:
        entry = self.service.create(sub, "spell", spell(**changes))
        assert self.service.publish(sub, entry.id).changed
        return entry

    def legacy(self, entry_id: str, *, published: bool, draft: Draft | None = None) -> HomebrewEntry:
        """A row with no draft hash; published with the hash its draft builds."""
        entry = HomebrewEntry(id=entry_id, author_sub=ALICE, category="spell", draft=draft or spell())
        self.inner.create(entry)  # no hash: not known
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

    assert w.inner.hash_of(entry.id) == w.built_hash(entry.id, "spell", spell())
    w.service.publish(ALICE, entry.id)
    assert w.inner.hash_of(entry.id) == w.inner.latest(entry.id).hash


def test_a_draft_that_does_not_build_stores_no_build(w: World) -> None:
    entry = w.service.create(ALICE, "spell", spell(name_uk="  "))

    assert w.inner.hash_of(entry.id) == NO_BUILD
    assert NO_BUILD is not None and NO_BUILD == ""


def test_edit_stores_the_new_drafts_hash(w: World) -> None:
    entry = w.published()

    w.service.edit(ALICE, entry.id, spell(name_uk="Інша"), 1)
    assert w.inner.hash_of(entry.id) == w.built_hash(entry.id, "spell", spell(name_uk="Інша"))
    w.service.edit(ALICE, entry.id, spell(name_uk="  "), 2)  # an incomplete draft
    assert w.inner.hash_of(entry.id) == NO_BUILD


def test_fork_stores_the_hash_of_its_own_build(w: World) -> None:
    source = w.published()

    fork = w.service.fork(ALICE, source.id)

    # The fork's id is in its records (`id`, `url`), so its hash is its own, not the source's.
    assert w.inner.hash_of(fork.id) == w.built_hash(fork.id, "spell", spell())
    assert w.inner.hash_of(fork.id) != w.inner.hash_of(source.id)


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

    assert [summary.id for summary in w.inner.summaries_by_author(ALICE, "any")] == [kept.id]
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
    assert w.inner.hash_of(same.id) == w.inner.latest(same.id).hash
    assert w.inner.hash_of(other.id) == w.built_hash(other.id, "spell", spell(name_uk="Інша"))
    assert w.inner.hash_of(unpublished.id) is None

    w.store.calls.clear()
    assert w.states() == {same.id: "published", other.id: "changed", unpublished.id: "unpublished"}
    assert dict(w.store.calls) == {"summaries_by_author": 1}  # converged


def test_backfill_of_a_draft_that_does_not_build_is_stored_as_no_build(w: World) -> None:
    entry = w.legacy("hb-aaaaaaaaaa", published=True, draft=spell(name_uk="  "))

    assert w.states() == {entry.id: "changed"}
    assert w.inner.hash_of(entry.id) == NO_BUILD
    w.store.calls.clear()
    assert w.states() == {entry.id: "changed"}
    assert dict(w.store.calls) == {"summaries_by_author": 1}  # "does not build" is known, not recomputed


def test_backfill_never_overwrites_a_newer_drafts_hash(w: World) -> None:
    entry = w.legacy("hb-aaaaaaaaaa", published=True)
    w.inner.save_draft(entry.id, spell(name_uk="Нова"), 1, DraftHash("newer", "b"))

    w.inner.set_draft_hash(entry.id, 1, DraftHash("stale", "b"))  # computed from revision 1, too late

    assert w.inner.hash_of(entry.id) == "newer"


def test_backfill_of_a_draft_edited_meanwhile_writes_nothing(w: World) -> None:
    """The backfill reads the draft, an edit lands, then the backfill writes: the write is for the revision it read,
    which is no longer current, so the edit's hash stays."""
    entry = w.legacy("hb-aaaaaaaaaa", published=True)
    real_get = w.inner.get

    def get_then_edit(entry_id: str):
        read = real_get(entry_id)
        w.inner.get = real_get
        w.service.edit(ALICE, entry_id, spell(name_uk="Тим часом"), 1)  # stores the right hash for revision 2
        return read

    w.inner.get = get_then_edit
    w.states()
    w.inner.get = real_get

    assert w.inner.hashes[entry.id][:2] == (w.built_hash(entry.id, "spell", spell(name_uk="Тим часом")), 2)
    assert w.states() == {entry.id: "changed"}


def test_a_draft_saved_without_its_hash_is_recomputed(w: World) -> None:
    """A rollback: the previous release saves the draft (and bumps the revision) without touching the hash
    columns. The stored hash is for the old revision, so it no longer counts."""
    entry = w.published()
    w.inner.save_draft_without_hash(entry.id, spell(name_uk="Під час відкату"))
    w.store.calls.clear()

    assert w.states() == {entry.id: "changed"}  # the stale hash still equals the version's: it would say published
    assert dict(w.store.calls) == {"summaries_by_author": 1, "get": 1, "set_draft_hash": 1}
    assert w.inner.hashes[entry.id][1] == 2

    w.inner.save_draft_without_hash(entry.id, spell())  # back to what was published, again without a hash
    assert w.states() == {entry.id: "published"}


def test_another_build_recomputes_every_hash_once(w: World) -> None:
    entries = [w.published(name_uk=f"Закляття {n}") for n in range(5)]
    w.service.edit(ALICE, entries[0].id, spell(name_uk="  "), 1)  # NO_BUILD under this build
    w.release("the-next-release")
    w.store.calls.clear()

    states = w.states()

    assert states == {e.id: "changed" if e is entries[0] else "published" for e in entries}
    assert dict(w.store.calls) == {"summaries_by_author": 1, "get": 5, "set_draft_hash": 5}
    assert {w.inner.hashes[e.id][2] for e in entries} == {"the-next-release"}
    w.store.calls.clear()
    assert w.states() == states
    assert dict(w.store.calls) == {"summaries_by_author": 1}  # converged under the new build


def test_a_builder_failure_never_blocks_saving(w: World, monkeypatch, caplog) -> None:
    def broken(*args, **kwargs):
        raise KeyError("a builder bug")

    monkeypatch.setattr(authoring_service, "build_records", broken)
    with caplog.at_level(logging.ERROR, logger="homebrew.authoring"):
        entry = w.service.create(ALICE, "spell", spell())

    assert w.inner.hash_of(entry.id) is None  # not known
    assert "Could not hash the draft" in caplog.text


def test_the_build_key_follows_the_contract_and_ignores_line_endings(contract) -> None:
    key = build_key(contract)
    assert key == build_key(JsonFormatContract.load(repo_contract_dir()))  # deterministic
    assert len(key) == 64

    other = json.loads((repo_contract_dir() / "mechanics-format.json").read_text(encoding="utf-8"))
    other["rules"]["levels"] = 21
    schema = json.loads((repo_contract_dir() / "compendium-entry.schema.json").read_text(encoding="utf-8"))
    format_spec = json.loads((repo_contract_dir() / "compendium-format.json").read_text(encoding="utf-8"))
    effects = json.loads((repo_contract_dir() / "effects.schema.json").read_text(encoding="utf-8"))
    changed = JsonFormatContract(schema, format_spec, other, effects)
    assert build_key(changed) != key
    # The same content however the files are formatted: canonical JSON.
    assert JsonFormatContract(schema, format_spec, json.loads(json.dumps(other, indent=4)), effects).fingerprint == (
        changed.fingerprint
    )
    # The effects schema counts too.
    fewer = json.loads(json.dumps(effects))
    fewer["$defs"]["magic_bonus"]["maximum"] = 2
    assert JsonFormatContract(schema, format_spec, other, fewer).fingerprint != changed.fingerprint


def test_the_build_key_reads_crlf_files_as_lf(contract) -> None:
    """A checkout with CRLF line endings (Windows) and the image (LF) get the same key."""
    domain = resources.files("homebrew.authoring.domain")
    lf = [(name, domain.joinpath(name).read_bytes().replace(b"\r\n", b"\n")) for name in BUILDER_FILES]
    crlf = [(name, content.replace(b"\n", b"\r\n")) for name, content in lf]
    assert any(b"\r\n" in content for _, content in crlf)

    assert key_of(contract.fingerprint, crlf) == key_of(contract.fingerprint, lf) == build_key(contract)
    assert key_of(contract.fingerprint, [*lf[:-1], (lf[-1][0], lf[-1][1] + b"# edited\n")]) != build_key(contract)

    source = Path(json_contract.__file__).read_bytes().replace(b"\r\n", b"\n")
    specs = tuple(
        json.loads((repo_contract_dir() / name).read_text(encoding="utf-8"))
        for name in (
            json_contract.SCHEMA_FILE,
            json_contract.FORMAT_FILE,
            json_contract.MECHANICS_FILE,
            json_contract.EFFECTS_FILE,
        )
    )
    assert (
        json_contract.fingerprint(specs, source.replace(b"\n", b"\r\n"))
        == json_contract.fingerprint(specs, source)
        == contract.fingerprint
    )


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
