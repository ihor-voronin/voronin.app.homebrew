"""The catalog's facets of a record's kind (`kind_facets`): what authoring picks in SQL, made into the keys the filters
match; the filters each kind takes; a row's system and source (plan 2026-12-02-catalog-facets, Task 1)."""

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
    CLASSES,
    FEATURE_TYPES,
    ITEM_TYPES,
    KIND_FILTERS,
    SCHOOLS,
    SIZES,
    SPEED_MAX,
    SYSTEMS,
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
    }

    assert kind_facets("spell", picked) == {
        "level": 2,
        "school": "evocation",
        "classes": ["sorcerer", "wizard"],
        "ritual": True,
        "concentration": False,
    }


def test_a_spell_without_flags_is_neither_ritual_nor_concentration_and_bad_values_are_left_out() -> None:
    assert kind_facets("spell", {"level": 0, "school": 3, "classes": "wizard", "ritual": "yes"}) == {
        "level": 0,
        "classes": ["wizard"],
        "ritual": False,
        "concentration": False,
    }
    assert kind_facets("spell", {"classes": None}) == {"ritual": False, "concentration": False}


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
    [("Сила 13 або вище", True), ("  \n", False), (None, False), (5, False)],
)
def test_a_feat_has_a_prerequisite_or_not(prerequisite: object, expected: bool) -> None:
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
    assert filters_of("spell") == ("school", "class", "ritual", "concentration", *ANY_FILTERS)
    assert filters_of("item") == (*COMMON_FILTERS, *ITEM_FILTERS, "type", *ANY_FILTERS)
    assert filters_of("class") == (*COMMON_FILTERS, *ANY_FILTERS)
    assert filters_of("subclass") == (*COMMON_FILTERS, "class", *ANY_FILTERS)
    assert filters_of("species") == (*COMMON_FILTERS, "subrace", "size", "speed", *ANY_FILTERS)
    assert filters_of("feat") == (*COMMON_FILTERS, "prerequisite", *ANY_FILTERS)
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
