"""The catalog's facets of a record's kind (`kind_facets`): what authoring picks in SQL, made into the keys the filters
match; the filters each kind takes; a row's system and source (plan 2026-12-02-catalog-facets, Tasks 1 and 2)."""

import json
import re
from pathlib import Path

import pytest

from homebrew.authoring.infrastructure.json_contract import repo_contract_dir
from homebrew.cards.domain import facts
from homebrew.catalog.domain.catalog import KINDS
from homebrew.catalog.domain.effect_facets import COMMON_FILTERS, FILTERS, ITEM_FILTERS
from homebrew.catalog.domain.kind_facets import (
    ANY_FILTERS,
    CASTS,
    CLASSES,
    FEATURE_TYPES,
    ITEM_TYPES,
    KIND_FILTERS,
    SCHOOLS,
    SIZES,
    SPEED_MAX,
    SYSTEMS,
    cast_of,
    filters_of,
    kind_facets,
    source_of,
    system_of,
)
from homebrew.shared.system_authors import OPEN_MATERIALS_SUB

REPO = Path(__file__).resolve().parents[2]


def test_a_spell_has_its_school_classes_ritual_and_concentration() -> None:
    picked = {
        "level": 2,
        "school": " Evocation ",
        "classes": ["Wizard", "sorcerer", "wizard", " ", 7],
        "ritual": True,
        "concentration": False,
        "casting_time": "1 бонусна дія",
    }

    assert kind_facets("spell", picked) == {
        "level": 2,
        "school": "evocation",
        "classes": ["sorcerer", "wizard"],
        "ritual": True,
        "concentration": False,
        "cast": "bonus",
    }


def test_a_spell_without_flags_is_neither_ritual_nor_concentration_and_bad_values_are_left_out() -> None:
    assert kind_facets("spell", {"level": 0, "school": 3, "classes": "wizard", "ritual": "yes"}) == {
        "level": 0,
        "classes": ["wizard"],
        "ritual": False,
        "concentration": False,
        "cast": "other",
    }
    assert kind_facets("spell", {"classes": None}) == {"ritual": False, "concentration": False, "cast": "other"}


@pytest.mark.parametrize(
    ("casting_time", "expected"),
    [
        ("1 дія", "action"),
        ("1 Дія", "action"),
        ("  1  дія ", "action"),
        ("1 бонусна дія", "bonus"),
        ("1 реакція", "reaction"),
        ("1 реакція, яку ви виконуєте, коли опускаєтеся до 0 хітів", "reaction"),
        ("1 хвилина", "longer"),
        ("10 хвилин", "longer"),
        ("2 хвилини", "longer"),
        ("1 година", "longer"),
        ("8 годин", "longer"),
        ("24 години", "longer"),
        ("1 раунд", "other"),
        ("1 хід", "other"),
        ("1 тиждень", "other"),
        ("2 дії", "other"),
        ("1 діяння", "other"),
        ("дія", "other"),
        ("1 action", "other"),  # D4 reads the Ukrainian text only
        ("", "other"),
        (None, "other"),
        (5, "other"),
    ],
)
def test_a_spells_casting_time_by_its_prefix(casting_time: object, expected: str) -> None:
    """Decision D4: «1 дія», «1 бонусна дія», «1 реакція», a number of minutes or hours, anything else."""
    assert cast_of(casting_time) == expected
    assert expected in CASTS


#: The committed Open5e spells whose casting time is none of D4's four: listed, so a new one is noticed.
OTHER_CAST = {
    "a5e-ag_writhing-transformation": "1 тиждень",
    "deepm_sign-of-koth": "1 хід",
    "deepm_torrent-of-fire": "1 раунд",
    "toh_beast-within": "1 раунд",
}


def test_every_open5e_spell_has_a_cast_or_is_listed() -> None:
    """The D4 coverage over `content/open5e/spell/*.uk.json`: every committed spell gets a cast other than `other`,
    or is listed in `OTHER_CAST`."""
    found: dict[str, str] = {}
    other: dict[str, str] = {}
    for path in sorted((REPO / "content" / "open5e" / "spell").glob("*.uk.json")):
        for record in json.loads(path.read_text(encoding="utf-8"))["records"]:
            casting_time = record["draft"]["data"].get("casting_time")
            found[record["source_key"]] = cast = cast_of(casting_time)
            if cast == "other":
                other[record["source_key"]] = casting_time

    assert other == OTHER_CAST
    counts = {cast: list(found.values()).count(cast) for cast in CASTS}
    # 837 before the Kobold wave; deepmx, kp and wz (2026-12-04) add 138: 105 actions, 5 bonus, 3 reactions, 25 longer.
    # The A5E spells wave (2026-12-05) adds 137 (125 «(A5E)» + 12 DDG): 99 actions, 5 bonus, 2 reactions, 31 longer.
    assert counts == {"action": 838, "bonus": 69, "reaction": 50, "longer": 151, "other": 4}
    assert sum(counts.values()) == len(found) == 1112


def test_an_item_has_its_rarity_and_type_in_lower_case() -> None:
    assert kind_facets("item", {"rarity": "Very Rare", "type": "Wondrous  Item"}) == {
        "rarity": "very rare",
        "type": "wondrous item",
    }
    assert kind_facets("item", {}) == {}


@pytest.mark.parametrize(
    ("picked", "expected"),
    [
        (
            {"format": 2, "size": "Medium", "speed": 30},
            {"format": 2, "subrace": "base", "size": "medium", "speed": 30},
        ),
        (
            {"subrace_of": "homebrew/species/hb-aaaaaaaaaa"},
            {"subrace_of": "homebrew/species/hb-aaaaaaaaaa", "subrace": "sub"},
        ),
        ({"subrace_of": "elf", "speed": True, "size": ""}, {"subrace_of": "elf", "subrace": "sub"}),
        ({"subrace_of": "  "}, {"subrace": "base"}),  # blank: no parent
    ],
)
def test_a_species_is_a_base_or_a_subspecies_with_its_size_and_speed(picked: dict, expected: dict) -> None:
    assert kind_facets("species", picked) == expected


def test_a_subclass_names_its_class() -> None:
    assert kind_facets("subclass", {"class": "Fighter", "format": 2}) == {"class": "fighter", "format": 2}
    assert kind_facets("subclass", {"class": "homebrew/class/hb-aaaaaaaaaa"}) == {
        "class": "homebrew/class/hb-aaaaaaaaaa"
    }


@pytest.mark.parametrize(
    ("prerequisite", "expected"),
    [(True, True), (False, False), (None, False)],
)
def test_a_feat_has_a_prerequisite_or_not(prerequisite: object, expected: bool) -> None:
    """Authoring picks whether the text is not blank, in SQL (`postgres_entries.PUBLIC`): a bool, never the text."""
    picked = {} if prerequisite is None else {"prerequisite": prerequisite}
    assert kind_facets("feat", picked) == {"prerequisite": expected}


def test_an_optional_feature_has_its_types() -> None:
    assert kind_facets("optionalfeature", {"feature_type": ["Eldritch Invocation", "maneuver"]}) == {
        "feature_type": ["eldritch invocation", "maneuver"]
    }
    assert kind_facets("optionalfeature", {"feature_type": "fighting style"}) == {"feature_type": ["fighting style"]}
    assert kind_facets("optionalfeature", {}) == {}


def test_kinds_without_own_facets_have_none() -> None:
    assert kind_facets("class", {"level": 3}) == {}
    assert kind_facets("background", {}) == {}


def test_system_a_users_entry_counts_as_the_2014_rules() -> None:
    assert system_of(None) == "5e-2014"
    assert system_of("a5e") == "a5e"
    assert set(SYSTEMS) == {"5e-2014", "a5e", "5e-2024"}


def test_source_open_materials_or_players() -> None:
    assert source_of(OPEN_MATERIALS_SUB, "5e-2014") == "open"
    assert source_of(OPEN_MATERIALS_SUB, None) == "open"
    assert source_of("sub-alice", "a5e") == "open"  # an import's system marks it, whoever holds it
    assert source_of("sub-alice", None) == "players"


def test_filters_of_each_kind() -> None:
    assert filters_of(None) == (*COMMON_FILTERS, *ANY_FILTERS)
    assert filters_of("spell") == ("school", "class", "ritual", "concentration", "cast", *ANY_FILTERS)
    assert filters_of("item") == (*COMMON_FILTERS, *ITEM_FILTERS, "type", *ANY_FILTERS)
    assert filters_of("class") == (*COMMON_FILTERS, *ANY_FILTERS)
    assert filters_of("subclass") == (*COMMON_FILTERS, "class", *ANY_FILTERS)
    assert filters_of("species") == (*COMMON_FILTERS, "subrace", "size", "speed", "darkvision", *ANY_FILTERS)
    assert filters_of("feat") == (*COMMON_FILTERS, "prerequisite", "ability", *ANY_FILTERS)
    assert filters_of("background") == (*COMMON_FILTERS, "skill", *ANY_FILTERS)
    assert filters_of("optionalfeature") == (*COMMON_FILTERS, "feature_type", *ANY_FILTERS)
    assert set(KIND_FILTERS) <= set(KINDS)
    assert all(set(filters_of(kind)) >= set(FILTERS.get(kind, ())) for kind in KINDS)


def test_the_value_sets_are_the_projects() -> None:
    """The words the card and the editor know, dnd's classes, the contract's sizes and speed bound."""
    reference = json.loads((repo_contract_dir() / "dnd-reference.json").read_text(encoding="utf-8"))
    rules = json.loads((repo_contract_dir() / "mechanics-format.json").read_text(encoding="utf-8"))["rules"]

    assert set(SCHOOLS) == set(facts.SCHOOLS)
    assert set(ITEM_TYPES) == set(facts.ITEM_TYPES)
    assert set(CLASSES) == set(reference["classes"])
    assert list(SIZES) == rules["sizes"]
    assert rules["speed"]["max"] == SPEED_MAX
    form = (REPO / "frontend" / "src" / "features" / "editor" / "forms" / "optionalfeature.tsx").read_text("utf-8")
    suggested = re.search(r"const TYPES = \[(.*?)\];", form, re.DOTALL)
    assert suggested is not None
    assert list(FEATURE_TYPES) == re.findall(r'"([^"]+)"', suggested.group(1))  # the editor's suggestions
