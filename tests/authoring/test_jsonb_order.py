"""Drafts read back from PostgreSQL: jsonb keeps an object's keys ordered by length, then bytes (`wisdom` before
`strength`), not as the author sent them. Every kind must build and publish the same from either order, and the
content hash must not depend on it."""

import copy
import json
from pathlib import Path

import pytest
from authoring.fakes import FixedClock, InMemoryEntryStore, RecordingBus, at

from homebrew.authoring.application.service import AuthoringService
from homebrew.authoring.domain.build import ABILITIES, build_records, dnd_parent
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import content_hash
from homebrew.authoring.infrastructure.json_contract import LONG_ABILITIES, JsonFormatContract, repo_contract_dir

FIXTURES = Path(__file__).parent / "fixtures"
ENTRY = "hb-aaaaaaaaaa"
KINDS = sorted(path.stem for path in FIXTURES.glob("*.json"))


def jsonb_order(value):
    """`value` as PostgreSQL's jsonb gives it back: every object's keys by byte length, then bytes."""
    if isinstance(value, dict):
        ordered = sorted(value, key=lambda key: (len(key.encode()), key.encode()))
        return {key: jsonb_order(value[key]) for key in ordered}
    if isinstance(value, list):
        return [jsonb_order(item) for item in value]
    return value


def fixture(kind: str) -> dict:
    return json.loads((FIXTURES / f"{kind}.json").read_text(encoding="utf-8"))


def subspecies() -> dict:
    """A subspecies as the editor makes one: a species with `subrace_of` set."""
    draft = fixture("species")
    draft["name_uk"], draft["name_en"] = "Гірський інеєрод", "Mountain Frostborn"
    draft["data"]["subrace_of"] = draft["mechanics"]["subrace_of"] = "halfling"  # a dnd species key
    return draft


DRAFTS = {**{kind: fixture(kind) for kind in KINDS}, "subspecies": subspecies()}


@pytest.fixture(scope="module")
def contract() -> JsonFormatContract:
    return JsonFormatContract.load(repo_contract_dir())


def is_subspecies(kind: str) -> bool:
    """`subspecies` here and the editor's `subspecies-from-editor`: both name dnd's halfling as the parent."""
    return kind.startswith("subspecies")


def category(kind: str) -> str:
    return "species" if is_subspecies(kind) else kind.removesuffix("-from-editor")


def test_the_reordering_is_real() -> None:
    reordered = list(jsonb_order(fixture("species"))["data"]["ability_increases"])
    assert reordered[:3] == ["wisdom", "charisma", "strength"]
    assert ABILITIES == LONG_ABILITIES  # the builder's order is the contract's


@pytest.mark.parametrize("kind", sorted(DRAFTS))
def test_every_kind_builds_the_same_from_jsonb_order(contract, kind: str) -> None:
    parent = dnd_parent("halfling") if is_subspecies(kind) else None
    as_sent = build_records(ENTRY, category(kind), Draft.from_json(copy.deepcopy(DRAFTS[kind])), contract, parent)
    as_stored = build_records(ENTRY, category(kind), Draft.from_json(jsonb_order(DRAFTS[kind])), contract, parent)

    assert isinstance(as_sent, tuple), as_sent
    assert isinstance(as_stored, tuple), as_stored  # no problems: publishable
    assert content_hash(*as_stored) == content_hash(*as_sent)
    assert json.dumps(as_stored[0]["data"], ensure_ascii=False) == json.dumps(as_sent[0]["data"], ensure_ascii=False)


def test_content_hash_ignores_key_order() -> None:
    record = {"data": {"ability_increases": dict.fromkeys(LONG_ABILITIES, 1), "size": "medium"}, "name_uk": "x"}
    mechanics = {"b": 1, "a": [1]}
    assert content_hash(jsonb_order(record), jsonb_order(mechanics)) == content_hash(record, mechanics)


@pytest.mark.parametrize("kind", ["species", "species-from-editor", "subspecies", "subspecies-from-editor"])
def test_a_species_stored_in_jsonb_order_publishes(contract, kind: str) -> None:
    """Also what entries saved before the fix are: the stored draft is in jsonb order."""
    store = InMemoryEntryStore()
    service = AuthoringService(store, contract, FixedClock(at(2026, 11, 30)), RecordingBus())
    entry = service.create("sub-alice", "species", Draft.from_json(DRAFTS[kind]))
    store.entries[entry.id].draft = Draft.from_json(jsonb_order(DRAFTS[kind]))  # as read back from PostgreSQL

    result = service.publish("sub-alice", entry.id)

    assert (result.n, result.changed, result.problems) == (1, True, [])
    increases = store.latest(entry.id).compendium["data"]["ability_increases"]
    assert list(increases) == list(LONG_ABILITIES)
    assert [row.state for row in service.mine("sub-alice")] == ["published"]


@pytest.mark.parametrize("subrace_of", [None, "halfling"])
def test_ability_increases_in_jsonb_order_build_in_the_six_ability_order(contract, subrace_of: str | None) -> None:
    """Only `data.ability_increases` as jsonb gives it back (shorter keys first: wisdom, charisma, strength…), with
    and without a parent: the built record has the six abilities in order, and the same hash as the author's order."""
    sent = fixture("species")
    sent["data"]["subrace_of"] = sent["mechanics"]["subrace_of"] = subrace_of
    stored = copy.deepcopy(sent)
    stored["data"]["ability_increases"] = jsonb_order(sent["data"]["ability_increases"])
    assert list(stored["data"]["ability_increases"])[:2] == ["wisdom", "charisma"]
    parent = None if subrace_of is None else dnd_parent(subrace_of)

    as_sent = build_records(ENTRY, "species", Draft.from_json(sent), contract, parent)
    as_stored = build_records(ENTRY, "species", Draft.from_json(stored), contract, parent)

    assert isinstance(as_sent, tuple), as_sent
    assert isinstance(as_stored, tuple), as_stored
    assert list(as_stored[0]["data"]["ability_increases"]) == list(ABILITIES)
    assert as_stored[0]["data"]["ability_increases"] == as_sent[0]["data"]["ability_increases"]
    assert content_hash(*as_stored) == content_hash(*as_sent)
