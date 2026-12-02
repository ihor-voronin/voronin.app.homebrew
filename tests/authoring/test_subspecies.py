"""Subspecies merged from their parent (dnd-sheet's `merge_standard`, `origin.species_rules`): the builder's merge,
the parent the service resolves (a homebrew species' latest version, or dnd's own), and dnd-sheet's wave-2 library
fixture built exactly from equivalent drafts."""

import copy
import json
from dataclasses import replace
from pathlib import Path

import pytest
from authoring.fakes import FixedClock, InMemoryEntryStore, RecordingBus, at

from homebrew.authoring.application.service import SPELL_UNAVAILABLE, AuthoringService
from homebrew.authoring.domain import dnd_reference
from homebrew.authoring.domain.build import (
    PARENT_IS_SUBSPECIES,
    PARENT_UNAVAILABLE,
    ParentSpecies,
    build_compendium,
    build_mechanics,
    build_records,
    dnd_parent,
    merge_subspecies,
)
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import EntrySource, Visibility, source_entry_id
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.shared.system_authors import OPEN_MATERIALS_SUB

FIXTURES = Path(__file__).parent / "fixtures"
ENTRY_ID = "hb-abcdefgh23"
ALICE, BOB = "sub-alice", "sub-bob"
HALFLING_OWN = {"skill_proficiencies": [], "languages": [], "resistances": [], "darkvision": 0}


@pytest.fixture(scope="module")
def contract() -> JsonFormatContract:
    return JsonFormatContract.load(repo_contract_dir())


@pytest.fixture
def store() -> InMemoryEntryStore:
    return InMemoryEntryStore()


@pytest.fixture
def service(store, contract) -> AuthoringService:
    return AuthoringService(store, contract, FixedClock(at(2026, 12, 1)), RecordingBus())


def species(**mechanics) -> Draft:
    raw = json.loads((FIXTURES / "species.json").read_text(encoding="utf-8"))
    raw["mechanics"].update(mechanics)
    return Draft.from_json(raw)


def subspecies(ref: str, *, data: dict | None = None, **mechanics) -> Draft:
    """A subspecies as the editor makes one: its own numbers only, no size or speed of its own."""
    draft = species(**{"subrace_of": ref, "size": [], "speed": None, **mechanics})
    own_data = {**draft.data, "subrace_of": ref, "size": None, "speed": None, **(data or {})}
    return replace(draft, name_uk="Глибинний інеєрод", name_en="Deep Frostborn", data=own_data)


def problems_of(built) -> list[tuple[str, str]]:
    assert isinstance(built, list), built
    return [(problem.path, problem.message_uk) for problem in built]


# --- the merge ---------------------------------------------------------------------


def test_lightfoot_like_merge(contract):
    own = {**HALFLING_OWN, "ability_fixed": {"cha": 1}}
    draft = subspecies("halfling", **own)

    built = build_records(ENTRY_ID, "species", draft, contract, dnd_parent("halfling"))

    assert isinstance(built, tuple), built
    compendium, mechanics = built
    assert mechanics["ability_fixed"] == {"dex": 2, "cha": 1}
    assert list(mechanics["ability_fixed"]) == ["dex", "cha"]  # the parent's first
    assert mechanics["own_ability_fixed"] == {"cha": 1}
    assert (mechanics["speed"], mechanics["size"]) == (25, ["small"])
    assert mechanics["languages"] == ["common", "halfling"]
    assert mechanics["subrace_of"] == compendium["data"]["subrace_of"] == "halfling"
    data = compendium["data"]
    assert (data["size"], data["speed"]) == ("small", 25)
    assert data["ability_increases"] == {
        "strength": 0,
        "dexterity": 2,
        "constitution": 0,
        "intelligence": 0,
        "wisdom": 0,
        "charisma": 1,
    }
    assert "parent_version" not in data["homebrew"]  # dnd's own parent: no version


def parent_species(**mechanics) -> ParentSpecies:
    base = {
        "size": ["medium"],
        "speed": 30,
        "ability_fixed": {"wis": 2},
        "ability_choice": None,
        "skill_proficiencies": ["perception"],
        "skill_any": 1,
        "weapon_proficiencies": ["longbow"],
        "tool_proficiencies": [],
        "tools_any": 1,
        "languages": ["common", "elvish"],
        "languages_any_standard": 0,
        "darkvision": 60,
        "resistances": ["poison"],
        "shared_cantrips": ["Light"],
        "cantrip_choice": {"from_class": "wizard", "count": 1},
        "granted_spells": [{"name": "Faerie Fire", "level": 3}],
        **mechanics,
    }
    return ParentSpecies("homebrew/species/hb-pppppppppp", base, {"size": "medium", "speed": 30}, 4)


def test_merge_follows_dnds_rule():
    own = {
        "subrace_of": "homebrew/species/hb-pppppppppp",
        "size": [],
        "speed": None,
        "ability_fixed": {"wis": 1, "str": 1},
        "ability_choice": None,
        "skill_proficiencies": ["perception", "stealth"],
        "skill_any": 1,
        "weapon_proficiencies": [],
        "tool_proficiencies": ["thieves' tools"],
        "tools_any": 0,
        "languages": ["elvish", "sylvan"],
        "languages_any_standard": 1,
        "darkvision": 120,
        "resistances": [],
        "shared_cantrips": ["Light", "Minor Illusion"],
        "cantrip_choice": None,
        "granted_spells": [{"name": "Faerie Fire", "level": 3}, {"name": "Darkness", "level": 5}],
    }

    merged = merge_subspecies(own, parent_species())

    assert merged["ability_fixed"] == {"wis": 3, "str": 1}
    assert merged["own_ability_fixed"] == {"wis": 1, "str": 1}
    assert merged["skill_proficiencies"] == ["perception", "stealth"]
    assert merged["weapon_proficiencies"] == ["longbow"]
    assert merged["tool_proficiencies"] == ["thieves' tools"]
    assert merged["languages"] == ["common", "elvish", "sylvan"]
    assert merged["resistances"] == ["poison"]
    assert merged["shared_cantrips"] == ["Light", "Minor Illusion"]
    assert merged["granted_spells"] == [{"name": "Faerie Fire", "level": 3}, {"name": "Darkness", "level": 5}]
    assert (merged["skill_any"], merged["tools_any"], merged["languages_any_standard"]) == (2, 1, 1)
    assert merged["darkvision"] == 120
    assert (merged["size"], merged["speed"]) == (["medium"], 30)
    assert merged["cantrip_choice"] == {"from_class": "wizard", "count": 1}
    assert own["ability_fixed"] == {"wis": 1, "str": 1}  # the input is not changed


def test_merge_keeps_what_the_subspecies_says():
    choice = {"count": 1, "amount": 1, "from": ["str", "dex"]}
    own = {"size": ["small"], "speed": 25, "darkvision": 30, "ability_choice": choice, "cantrip_choice": None}
    parent = parent_species(ability_choice={"count": 2, "amount": 1, "from": ["int", "wis"]})

    merged = merge_subspecies(own, parent)

    assert (merged["size"], merged["speed"]) == (["small"], 25)
    assert merged["darkvision"] == 60  # the larger
    assert merged["ability_choice"] == choice
    assert merged["ability_fixed"] == {"wis": 2}  # no own bonuses: the parent's
    assert merged["own_ability_fixed"] == {}


def test_merge_leaves_a_wrong_own_value_for_the_contract(contract):
    wrong = {"ability_fixed": {"cha": "1"}, "languages": "common", "skill_any": -1.5, "darkvision": "60"}

    merged = merge_subspecies(wrong, dnd_parent("halfling"))
    built = build_records(
        ENTRY_ID, "species", subspecies("halfling", **{**HALFLING_OWN, **wrong}), contract, dnd_parent("halfling")
    )

    assert {key: merged[key] for key in wrong} == wrong
    assert merged["own_ability_fixed"] == {"cha": "1"}
    paths = [problem.path for problem in built]
    assert paths == [
        "mechanics.darkvision",
        "mechanics.ability_fixed",
        "mechanics.own_ability_fixed",
        "mechanics.languages",  # a string, not a list of dnd's keys
    ]


MACHINE = {"name_en": "Machine Speech", "name_uk": "машинна мова"}
VOID = {"name_en": "Void Speech", "name_uk": "мова Порожнечі"}


def test_merge_joins_own_languages_by_their_english_name_and_adds_the_hinted_picks():
    """dnd (528a87b) defines no merge for its new language fields: like the other lists, the parent's first and each
    own language once (by `name_en`: the same language, whatever its Ukrainian name); the hinted picks are counts with
    a hint each, so both lists' picks stay, the parent's first."""
    dead = {"count": 2, "text_uk": "мертві мови"}
    spirit = {"count": 1, "text_uk": "рідна мова духа", "text_en": "the spirit's language"}
    parent = parent_species(languages_custom=[MACHINE], languages_custom_any=[dead])
    own = {
        "languages_custom": [{"name_en": "Machine Speech", "name_uk": "мова машин"}, VOID],
        "languages_custom_any": [spirit, dead],
    }

    merged = merge_subspecies(own, parent)

    assert merged["languages_custom"] == [MACHINE, VOID]
    assert merged["languages_custom_any"] == [dead, spirit, dead]
    assert own["languages_custom"][0]["name_uk"] == "мова машин"  # the input is not changed


def test_merge_of_own_languages_said_by_one_side_only():
    parent = parent_species(languages_custom=[MACHINE])

    assert merge_subspecies({}, parent)["languages_custom"] == [MACHINE]
    assert "languages_custom_any" not in merge_subspecies({}, parent_species())
    assert merge_subspecies({"languages_custom_any": [{"count": 1, "text_uk": "x"}]}, dnd_parent("halfling"))[
        "languages_custom_any"
    ] == [{"count": 1, "text_uk": "x"}]


def test_merge_leaves_a_wrong_own_language_list_for_the_contract(contract):
    merged = merge_subspecies({"languages_custom": MACHINE}, parent_species(languages_custom=[VOID]))

    assert merged["languages_custom"] == MACHINE


def test_a_subspecies_with_own_languages_builds_in_dnds_order(contract):
    draft = subspecies("halfling", **HALFLING_OWN, languages_custom=[MACHINE])

    built = build_records(ENTRY_ID, "species", draft, contract, dnd_parent("halfling"))

    assert isinstance(built, tuple), built
    mechanics = built[1]
    assert mechanics["languages_custom"] == [MACHINE]
    order = list(mechanics)
    assert order.index("languages_any_standard") + 1 == order.index("languages_custom")


def test_species_without_a_parent_writes_null_and_owns_its_bonuses(contract):
    draft = species(own_ability_fixed={"str": 9})
    draft = replace(draft, data={key: value for key, value in draft.data.items() if key != "subrace_of"})
    draft = replace(draft, mechanics={key: value for key, value in draft.mechanics.items() if key != "subrace_of"})

    built = build_records(ENTRY_ID, "species", draft, contract)

    assert isinstance(built, tuple), built
    compendium, mechanics = built
    assert compendium["data"]["subrace_of"] is None
    assert mechanics["subrace_of"] is None
    assert mechanics["tools_any"] == 0
    assert mechanics["own_ability_fixed"] == mechanics["ability_fixed"] == {"con": 2, "wis": 1}
    assert "parent_version" not in compendium["data"]["homebrew"]


def test_mechanics_subrace_of_follows_data_and_fields_go_in_dnds_order():
    draft = species(subrace_of="something else", tools_any=2)
    draft = replace(draft, data={**draft.data, "subrace_of": "  "})

    mechanics = build_mechanics(ENTRY_ID, "species", draft)

    assert mechanics["subrace_of"] is None
    assert mechanics["tools_any"] == 2
    assert list(mechanics) == [
        "name_en",
        "source_id",
        "edition",
        "srd",
        "basic_rules",
        "subrace_of",
        "size",
        "speed",
        "ability_fixed",
        "own_ability_fixed",
        "ability_choice",
        "skill_proficiencies",
        "skill_any",
        "weapon_proficiencies",
        "tool_proficiencies",
        "tools_any",
        "languages",
        "languages_any_standard",
        "darkvision",
        "resistances",
        "shared_cantrips",
        "cantrip_choice",
        "granted_spells",
    ]


def test_hb_parent_version_written_only_for_a_homebrew_parent():
    draft = subspecies("homebrew/species/hb-pppppppppp")

    data = build_compendium(ENTRY_ID, "species", draft, parent_species())["data"]

    assert data["homebrew"]["parent_version"] == 4
    assert list(data["homebrew"]) == ["format", "parent_version", "features"]
    assert (data["size"], data["speed"]) == ("medium", 30)


@pytest.mark.parametrize(
    ("ref", "parent"),
    [
        pytest.param("halfling", None, id="dnd-key-no-parent"),
        pytest.param("homebrew/species/hb-pppppppppp", None, id="homebrew-no-parent"),
        pytest.param("halfling", parent_species(), id="another-parent"),
    ],
)
def test_subspecies_without_its_parent_is_refused(contract, ref, parent):
    built = build_records(ENTRY_ID, "species", subspecies(ref), contract, parent)

    assert problems_of(built) == [("data.subrace_of", PARENT_UNAVAILABLE)]


@pytest.mark.parametrize("ref", ["Halfling", "hobbit", "homebrew/class/hb-pppppppppp", "homebrew/species/hb-x"])
def test_subspecies_of_an_unknown_species_names_it(contract, ref):
    built = build_records(ENTRY_ID, "species", subspecies(ref), contract)

    [(path, message)] = problems_of(built)
    assert path == "data.subrace_of"
    assert ref in message


def test_dnd_parent_of_an_unknown_key_is_none():
    assert dnd_parent("hobbit") is None
    assert dnd_parent("halfling").version is None


def test_a_parent_given_for_a_species_that_names_none_is_ignored(contract):
    draft = species()  # `subrace_of` null in both records

    built = build_records(ENTRY_ID, "species", draft, contract, parent_species())

    assert isinstance(built, tuple), built
    assert built == build_records(ENTRY_ID, "species", draft, contract)
    compendium, mechanics = built
    assert (compendium["data"]["subrace_of"], mechanics["subrace_of"]) == (None, None)
    assert "parent_version" not in compendium["data"]["homebrew"]
    assert mechanics["own_ability_fixed"] == mechanics["ability_fixed"] == {"con": 2, "wis": 1}  # not merged
    assert build_compendium(ENTRY_ID, "species", draft, parent_species()) == build_compendium(
        ENTRY_ID, "species", draft
    )
    assert build_mechanics(ENTRY_ID, "species", draft, parent_species()) == build_mechanics(ENTRY_ID, "species", draft)


# --- size and speed: the subspecies' own in both records, or the parent's in both ------


def test_size_and_speed_said_nowhere_are_the_parents_in_both_records(contract):
    built = build_records(
        ENTRY_ID, "species", subspecies("halfling", **HALFLING_OWN), contract, dnd_parent("halfling")
    )

    compendium, mechanics = built
    assert (compendium["data"]["size"], compendium["data"]["speed"]) == ("small", 25)
    assert (mechanics["size"], mechanics["speed"]) == (["small"], 25)


def test_size_and_speed_said_in_both_records_are_the_subspecies_own(contract):
    draft = subspecies("halfling", data={"size": "medium", "speed": 30}, **HALFLING_OWN, size=["medium"], speed=30)

    compendium, mechanics = build_records(ENTRY_ID, "species", draft, contract, dnd_parent("halfling"))

    assert (compendium["data"]["size"], compendium["data"]["speed"]) == ("medium", 30)
    assert (mechanics["size"], mechanics["speed"]) == (["medium"], 30)


@pytest.mark.parametrize(
    ("data", "mechanics", "blank_path"),
    [
        pytest.param({"size": "medium"}, {}, "mechanics.size", id="size-in-data-only"),
        pytest.param({}, {"size": ["medium"]}, "data.size", id="size-in-mechanics-only"),
        pytest.param({"speed": 30}, {}, "mechanics.speed", id="speed-in-data-only"),
        pytest.param({}, {"speed": 30}, "data.speed", id="speed-in-mechanics-only"),
    ],
)
def test_size_or_speed_said_in_one_record_only_is_a_problem(contract, data, mechanics, blank_path):
    """One rule for both records: never the subspecies' own value in one and the parent's in the other."""
    draft = subspecies("halfling", data=data, **HALFLING_OWN, **mechanics)

    built = build_records(ENTRY_ID, "species", draft, contract, dnd_parent("halfling"))

    [(path, message)] = problems_of(built)
    assert path == blank_path
    assert "і в описі, і в механіці або ніде" in message


# --- the parent the service resolves -------------------------------------------------


def a_parent(service, sub: str = ALICE, visibility: Visibility = Visibility.PUBLIC, *, publish: bool = True) -> str:
    entry = service.create(sub, "species", species())
    if publish:
        assert service.publish(sub, entry.id).problems == []
    service.set_sharing(sub, entry.id, visibility, True)
    return entry.id


def test_hb_parent_version_recorded(service, store):
    parent_id = a_parent(service)
    ref = f"homebrew/species/{parent_id}"
    entry = service.create(ALICE, "species", subspecies(ref, ability_fixed={"str": 1}, resistances=["acid"]))

    result = service.publish(ALICE, entry.id)

    assert (result.n, result.problems) == (1, [])
    version = store.latest(entry.id)
    assert version.compendium["data"]["subrace_of"] == ref
    assert version.compendium["data"]["homebrew"]["parent_version"] == 1
    assert version.mechanics["ability_fixed"] == {"con": 2, "wis": 1, "str": 1}
    assert version.mechanics["own_ability_fixed"] == {"str": 1}
    assert version.mechanics["resistances"] == ["cold", "acid"]
    assert (version.mechanics["size"], version.mechanics["speed"]) == (["medium"], 30)


def test_subspecies_of_a_dnd_species_publishes(service, store):
    entry = service.create(ALICE, "species", subspecies("halfling", **HALFLING_OWN, ability_fixed={"con": 1}))

    assert service.publish(ALICE, entry.id).problems == []
    version = store.latest(entry.id)
    assert version.mechanics["ability_fixed"] == {"dex": 2, "con": 1}
    assert "parent_version" not in version.compendium["data"]["homebrew"]


def test_own_private_parent_may_be_built_on(service):
    parent_id = a_parent(service, ALICE, Visibility.PRIVATE)
    entry = service.create(ALICE, "species", subspecies(f"homebrew/species/{parent_id}"))

    assert service.publish(ALICE, entry.id).problems == []


def _archived(service) -> str:
    parent_id = a_parent(service, BOB)
    service.archive(BOB, parent_id)
    return parent_id


def _a_feat(service) -> str:
    entry = service.create(BOB, "feat", Draft.from_json(json.loads((FIXTURES / "feat.json").read_text("utf-8"))))
    service.publish(BOB, entry.id)
    service.set_sharing(BOB, entry.id, Visibility.PUBLIC, True)
    return entry.id


@pytest.mark.parametrize(
    "make",
    [
        pytest.param(_archived, id="archived"),
        pytest.param(lambda service: a_parent(service, BOB, Visibility.PRIVATE), id="others-private"),
        pytest.param(lambda service: a_parent(service, BOB, Visibility.LINK), id="others-by-link"),
        pytest.param(lambda service: a_parent(service, ALICE, publish=False), id="unpublished"),
        pytest.param(_a_feat, id="a-feat"),
        pytest.param(lambda service: "hb-pppppppppp", id="unknown"),
    ],
)
def test_parent_archived_refused(service, store, make):
    """Review Focus 1: never a record without the parent's numbers."""
    parent_id = make(service)
    entry = service.create(ALICE, "species", subspecies(f"homebrew/species/{parent_id}"))

    result = service.publish(ALICE, entry.id)

    assert (result.n, result.changed) == (0, False)
    assert [(problem.path, problem.message_uk) for problem in result.problems] == [
        ("data.subrace_of", PARENT_UNAVAILABLE)
    ]
    assert store.latest(entry.id) is None


def test_parent_that_is_a_subspecies_refused(service, store):
    """dnd's wizard nests one level: a homebrew parent must be a base species."""
    base_id = a_parent(service)
    middle = service.create(ALICE, "species", subspecies(f"homebrew/species/{base_id}"))
    assert service.publish(ALICE, middle.id).problems == []
    service.set_sharing(ALICE, middle.id, Visibility.PUBLIC, True)
    entry = service.create(ALICE, "species", subspecies(f"homebrew/species/{middle.id}"))

    result = service.publish(ALICE, entry.id)

    assert [(problem.path, problem.message_uk) for problem in result.problems] == [
        ("data.subrace_of", PARENT_IS_SUBSPECIES)
    ]
    assert store.latest(entry.id) is None


def test_parent_is_subspecies_read_from_either_record(contract):
    on_data = replace(parent_species(), data={"size": "medium", "speed": 30, "subrace_of": "elf"})
    on_mechanics = parent_species(subrace_of="homebrew/species/hb-qqqqqqqqqq")
    draft = subspecies("homebrew/species/hb-pppppppppp")

    for parent in (on_data, on_mechanics):
        built = build_records(ENTRY_ID, "species", draft, contract, parent)
        assert problems_of(built) == [("data.subrace_of", PARENT_IS_SUBSPECIES)]
    assert isinstance(build_records(ENTRY_ID, "species", draft, contract, parent_species(subrace_of=None)), tuple)


def test_parent_archived_later_stops_the_next_publish(service, store):
    parent_id = a_parent(service)
    entry = service.create(ALICE, "species", subspecies(f"homebrew/species/{parent_id}"))
    assert service.publish(ALICE, entry.id).n == 1
    service.archive(ALICE, parent_id)
    renamed = replace(subspecies(f"homebrew/species/{parent_id}"), name_uk="Інша")
    service.edit(ALICE, entry.id, renamed, store.get(entry.id).draft_rev)

    result = service.publish(ALICE, entry.id)

    assert result.n == 1
    assert [problem.path for problem in result.problems] == ["data.subrace_of"]


def test_new_parent_version_changes_hash(service, store):
    parent_id = a_parent(service)
    entry = service.create(ALICE, "species", subspecies(f"homebrew/species/{parent_id}"))
    assert service.publish(ALICE, entry.id).n == 1
    before = service._draft_hash(store.get(entry.id))
    assert before.value == store.latest(entry.id).hash

    service.edit(ALICE, parent_id, species(darkvision=120), store.get(parent_id).draft_rev)
    assert service.publish(ALICE, parent_id).n == 2

    after = service._draft_hash(store.get(entry.id))
    assert after.value != before.value
    result = service.publish(ALICE, entry.id)
    assert (result.n, result.changed) == (2, True)
    assert store.latest(entry.id).compendium["data"]["homebrew"]["parent_version"] == 2
    assert store.latest(entry.id).mechanics["darkvision"] == 120
    assert store.latest(entry.id).hash == after.value


def test_imported_subspecies_merges_the_imported_parent(service, store):
    def source(key: str) -> EntrySource:
        return EntrySource(
            key, "toh", "Tome of Heroes", "Kobold Press", "A. Author", "5e-2014", "OGL-1.0a", "https://open5e.com/x"
        )

    parent = service.import_entry(source("species/toh/catfolk"), "species", species())
    ref = f"homebrew/species/{source_entry_id('species/toh/catfolk')}"
    draft = subspecies(ref, ability_fixed={"dex": 1})

    first = service.import_entry(source("species/toh/malkin"), "species", draft)
    again = service.import_entry(source("species/toh/malkin"), "species", draft)

    assert (parent.status, first.status, again.status) == ("created", "created", "unchanged")
    version = store.latest(first.entry_id)
    assert version.compendium["data"]["homebrew"]["parent_version"] == 1
    assert store.get(first.entry_id).author_sub == OPEN_MATERIALS_SUB


# --- subclass spell refs to a public entry that is no spell --------------------------


def test_a_public_feat_as_a_subclass_spell_is_not_a_spell(service):
    feat_id = _a_feat(service)
    draft = Draft.from_json(json.loads((FIXTURES / "subclass.json").read_text("utf-8")))
    by_level = {"1": [{"name_en": "Bless"}], "3": [{"homebrew": feat_id}]}
    draft = replace(draft, data={**draft.data, "subclass_spells": {"mode": "prepared", "by_level": by_level}})
    entry = service.create(ALICE, "subclass", draft)

    result = service.publish(ALICE, entry.id)

    [problem] = result.problems
    assert (problem.path, problem.code) == ("data.subclass_spells.by_level.3", SPELL_UNAVAILABLE)
    assert problem.message_uk.startswith(f"Запис {feat_id} — не закляття")


# --- dnd-sheet's wave-2 library, built exactly ---------------------------------------

#: The fixture's ids outside our alphabet (`build.ENTRY_ID`: a-z, 2-7), each swapped for one inside it, in the whole
#: fixture, so the builder can build the same records.
OUR_IDS = {
    "hb-a5hd0m3kwe": "hb-a5hdom3kwe",
    "hb-w9lt2pz6co": "hb-wslt2pz6co",
    "hb-ab12cd34ef": "hb-abz2cd34ef",
    "hb-q2kc8w5zrt": "hb-q2kcsw5zrt",
}
MUSHROOMFOLK, ACID_CAP, DEEP_HALFLING = "hb-g7ybfk2m4q", OUR_IDS["hb-q2kc8w5zrt"], "hb-d4nr6xh2ve"
#: What the subspecies say themselves (the fixture's records carry the merged numbers).
OWN = {
    ACID_CAP: {
        "data": {"size": None, "speed": None},
        "mechanics": {
            "size": [],
            "speed": None,
            "ability_fixed": {"str": 1},
            "languages": [],
            "darkvision": 0,
            "resistances": ["acid"],
        },
    },
    DEEP_HALFLING: {
        "data": {"size": None, "speed": None},
        "mechanics": {
            "size": [],
            "speed": None,
            "ability_fixed": {"con": 1},
            "languages": [],
            "resistances": ["poison"],
        },
    },
}


def library() -> dict[str, dict]:
    text = (repo_contract_dir() / "fixtures" / "homebrew" / "wave2-library.json").read_text(encoding="utf-8")
    for theirs, ours in OUR_IDS.items():
        text = text.replace(theirs, ours)
    return {item["id"]: item for item in json.loads(text)["entries"]}


def equivalent_draft(item: dict) -> Draft:
    """The draft an author writes for the fixture record: its data without the builder's block, its own mechanics,
    its features with their texts and uses, and the text before the features' headings."""
    compendium = item["compendium"]
    data = copy.deepcopy(compendium["data"])
    block = data.pop("homebrew")
    features = [
        {
            "name": feature["name"],
            "level": feature["level"],
            "text_uk": feature["text"],
            "uses": {"count": feature["uses"], "per": feature["per"]} if "uses" in feature else None,
        }
        for feature in block["features"]
    ]
    mechanics = None
    if item["mechanics"] is not None:
        skip = {"name_en", "source_id", "edition", "srd", "basic_rules", "own_ability_fixed"}
        mechanics = {key: value for key, value in item["mechanics"].items() if key not in skip}
    own = OWN.get(item["id"], {})
    data.update(own.get("data", {}))
    if mechanics is not None:
        mechanics.update(own.get("mechanics", {}))
    return Draft.from_json(
        {
            "name_uk": compendium["name_uk"],
            "name_en": compendium["name_en"],
            "text_uk": compendium["text_uk"].split("\n\n### ")[0],
            "data": data,
            "mechanics": mechanics,
            "features": features,
        }
    )


def parent_of(entry_id: str, items: dict[str, dict]) -> ParentSpecies | None:
    if entry_id == ACID_CAP:
        mushroomfolk = items[MUSHROOMFOLK]
        ref = f"homebrew/species/{MUSHROOMFOLK}"
        return ParentSpecies(ref, mushroomfolk["mechanics"], mushroomfolk["compendium"]["data"], 3)
    return dnd_parent("halfling") if entry_id == DEEP_HALFLING else None


@pytest.mark.parametrize("entry_id", sorted(library()), ids=str)
def test_fixture_records_match_builder(contract, entry_id):
    items = library()
    item = items[entry_id]

    built = build_records(entry_id, item["category"], equivalent_draft(item), contract, parent_of(entry_id, items))

    assert isinstance(built, tuple), built
    compendium, mechanics = built
    assert compendium == item["compendium"]
    assert mechanics == item["mechanics"]
    # Field by field and in the fixture's order, too.
    assert json.dumps(compendium, ensure_ascii=False) == json.dumps(item["compendium"], ensure_ascii=False)
    assert json.dumps(mechanics, ensure_ascii=False) == json.dumps(item["mechanics"], ensure_ascii=False)


def test_the_fixture_covers_every_shape():
    items = library()
    assert len(items) == 5
    assert {item["category"] for item in items.values()} == {"species", "subclass"}
    assert {item["compendium"]["data"].get("subrace_of") for item in items.values()} >= {
        None,
        "halfling",
        f"homebrew/species/{MUSHROOMFOLK}",
    }


# --- review 8b C1: the dnd-key rule holds the subspecies' own languages, not the parent's -------------------------


@pytest.mark.parametrize("parent", ["kenku", "tortle", "leonin"])
def test_a_subspecies_of_a_dnd_species_with_a_non_key_language_builds(contract, parent):
    """dnd's own kenku (`auran`), tortle (`aquan`) and leonin (`other`) say languages that are not dnd's keys: the
    merged record has them, but they are the parent's, which the author cannot change."""
    own = [language for language in dnd_parent(parent).mechanics["languages"] if language not in ("common",)]
    assert own, parent  # the parent really has a non-key language
    draft = subspecies(parent, **HALFLING_OWN)

    built = build_records(ENTRY_ID, "species", draft, contract, dnd_parent(parent))

    assert isinstance(built, tuple), built
    assert set(own) <= set(built[1]["languages"])


def test_a_subspecies_of_a_homebrew_parent_with_a_legacy_language_builds(contract):
    """A homebrew species published before dnd 528a87b with a free-text language: its subspecies still publishes."""
    parent = parent_species(languages=["common", "ignan"])
    draft = subspecies("homebrew/species/hb-pppppppppp", **{**HALFLING_OWN, "languages": ["elvish"]})

    built = build_records(ENTRY_ID, "species", draft, contract, parent)

    assert isinstance(built, tuple), built
    assert built[1]["languages"] == ["common", "ignan", "elvish"]


@pytest.mark.parametrize("parent", ["kenku", "halfling"])
def test_a_subspecies_own_non_key_language_is_still_refused(contract, parent):
    draft = subspecies(parent, **{**HALFLING_OWN, "languages": ["machine speech"]})

    built = build_records(ENTRY_ID, "species", draft, contract, dnd_parent(parent))

    assert isinstance(built, list), built
    index = len(dnd_parent(parent).mechanics["languages"])
    assert [problem.path for problem in built] == [f"mechanics.languages.{index}"]


def test_no_dnd_species_language_stops_a_subspecies(contract):
    """Every base species of the pin (the 16 with `auran`, `aquan`, `other`, `choose`, `terran` among them)."""
    found = {}
    for key, mechanics in dnd_reference._reference()["species"].items():
        if mechanics.get("subrace_of"):
            continue  # dnd's wizard nests one level: a subspecies is no parent
        built = build_records(ENTRY_ID, "species", subspecies(key, **HALFLING_OWN), contract, dnd_parent(key))
        if isinstance(built, list):
            found[key] = [problem.path for problem in built if problem.path.startswith("mechanics.languages")]
    assert {key: paths for key, paths in found.items() if paths} == {}


def test_the_parent_language_exemption_waits_for_a_clean_pin():
    """Follow-ups 2, item 2: dnd e78fb62 (its 3981722) keeps its own species' `languages` to dnd's keys, but the
    reference (`dnd_reference.json`) is still dnd 528a87b's: its source, dnd's `content/index/origin-mechanics.json`,
    is git-crypt encrypted, and a clone without the key cannot re-pin it. While the pinned base species say a language
    that is no dnd key, `build._inherited_languages` stays. Once a re-pin makes this fail, remove the exemption: the
    Open5e species (the public homebrew parents) already say dnd's keys only."""
    keys = set(dnd_reference.dnd_labels("languages"))
    non_keys = {
        key: sorted(set(mechanics.get("languages", [])) - keys)
        for key, mechanics in dnd_reference._reference()["species"].items()
        if not mechanics.get("subrace_of") and set(mechanics.get("languages", [])) - keys
    }
    assert dnd_reference._reference()["dnd_sheet_commit"].startswith("528a87b")
    assert {"kenku": ["auran"], "tortle": ["aquan"], "leonin": ["other"]}.items() <= non_keys.items()

    content = Path(__file__).parents[2] / "content" / "open5e" / "species"
    open5e = [
        record["draft"]["mechanics"].get("languages", [])
        for path in sorted(content.glob("*.uk.json"))
        for record in json.loads(path.read_text(encoding="utf-8"))["records"]
    ]
    assert len(open5e) == 32
    assert all(set(languages) <= keys for languages in open5e)
