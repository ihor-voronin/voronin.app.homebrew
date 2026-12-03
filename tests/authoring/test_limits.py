"""How long a draft's names, one-line values and texts may be before it is published (`limits.length_problems`)."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from homebrew.authoring.domain.build import CATEGORIES, build_records
from homebrew.authoring.domain.contract import Problem
from homebrew.authoring.domain.draft import Draft, Feature
from homebrew.authoring.domain.limits import (
    LONG_TEXT_KEYS,
    MAX_NAME,
    MAX_SHORT,
    MAX_TEXT,
    length_problems,
    too_long,
)
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir

FIXTURES = Path(__file__).parent / "fixtures"
ENTRY_ID = "hb-abcdefgh23"


def fixture(category: str) -> Draft:
    return Draft.from_json(json.loads((FIXTURES / f"{category}.json").read_text(encoding="utf-8")))


def paths(draft: Draft) -> list[str]:
    return [problem.path for problem in length_problems(draft)]


@pytest.fixture(scope="module")
def contract() -> JsonFormatContract:
    return JsonFormatContract.load(repo_contract_dir())


def test_the_limits() -> None:
    assert (MAX_NAME, MAX_SHORT, MAX_TEXT) == (120, 300, 20_000)
    assert LONG_TEXT_KEYS == ("at_higher_levels",)


@pytest.mark.parametrize("category", CATEGORIES)
def test_the_fixtures_are_within_every_limit(category: str) -> None:
    assert length_problems(fixture(category)) == []


def test_the_message_says_the_limit_and_how_much_to_cut() -> None:
    assert too_long(135, 120) == "Не довше 120 символів: зараз 135, скоротіть на 15"
    assert too_long(20_001, 20_000) == "Не довше 20 000 символів: зараз 20 001, скоротіть на 1"


@pytest.mark.parametrize("key", ["name_uk", "name_en"])
def test_a_name_is_up_to_120_characters(key: str) -> None:
    assert length_problems(replace(fixture("spell"), **{key: "я" * 120})) == []
    assert length_problems(replace(fixture("spell"), **{key: "я" * 135})) == [
        Problem(key, "Не довше 120 символів: зараз 135, скоротіть на 15")
    ]


def test_characters_are_code_points_as_typed() -> None:
    """An emoji is one character (not two UTF-16 units), a combining mark one more; spaces at the ends count."""
    assert length_problems(replace(fixture("spell"), name_uk="😀" * 120)) == []
    assert paths(replace(fixture("spell"), name_uk="е́" * 61)) == ["name_uk"]
    assert paths(replace(fixture("spell"), name_uk=" " + "я" * 120)) == ["name_uk"]


def test_the_text_is_up_to_20000_characters() -> None:
    assert length_problems(replace(fixture("spell"), text_uk="я" * MAX_TEXT)) == []
    assert paths(replace(fixture("spell"), text_uk="я" * (MAX_TEXT + 1))) == ["text_uk"]


def test_a_one_line_value_of_data_is_up_to_300_characters() -> None:
    spell = fixture("spell")
    within = replace(spell, data={**spell.data, "casting_time": "я" * 300, "range": "я" * 300})
    over = replace(spell, data={**spell.data, "casting_time": "я" * 301, "duration": "я" * 400})

    assert length_problems(within) == []
    assert length_problems(over) == [
        Problem("data.casting_time", "Не довше 300 символів: зараз 301, скоротіть на 1"),
        Problem("data.duration", "Не довше 300 символів: зараз 400, скоротіть на 100"),
    ]


def test_each_string_of_a_list_is_a_one_line_value() -> None:
    spell = fixture("spell")
    draft = replace(spell, data={**spell.data, "classes": ["wizard", "я" * 301, "я" * 300]})

    assert paths(draft) == ["data.classes.1"]


def test_at_higher_levels_is_a_long_text() -> None:
    spell = fixture("spell")

    assert length_problems(replace(spell, data={**spell.data, "at_higher_levels": "я" * MAX_TEXT})) == []
    assert paths(replace(spell, data={**spell.data, "at_higher_levels": "я" * (MAX_TEXT + 1)})) == [
        "data.at_higher_levels"
    ]


def test_a_one_line_value_of_mechanics_is_up_to_300_characters() -> None:
    klass = fixture("class")
    draft = replace(klass, mechanics={**klass.mechanics, "subclass_title": "я" * 301, "tool_training": ["я" * 301]})

    assert paths(draft) == ["mechanics.tool_training.0", "mechanics.subclass_title"]  # in the record's order


def test_a_value_mirrored_in_mechanics_is_named_once_under_data() -> None:
    """A background's feature lives in both records (the form writes both): the field shows `data.feature`."""
    background = fixture("background")
    long = "я" * 301
    draft = replace(
        background, data={**background.data, "feature": long}, mechanics={**background.mechanics, "feature": long}
    )

    assert paths(draft) == ["data.feature"]


def test_a_feature_name_and_text_are_limited_at_the_features_place() -> None:
    klass = fixture("class")
    first, second = klass.features
    draft = replace(
        klass, features=(replace(first, text_uk="я" * (MAX_TEXT + 1)), replace(second, name="я" * (MAX_NAME + 1)))
    )

    assert paths(draft) == ["features.0.text_uk", "features.1.name"]


def test_the_effects_and_anything_not_a_string_are_left_to_the_contract() -> None:
    item = fixture("item")
    long = "я" * 5000
    effects = {"format": 1, "grants": [{"id": "a", "kind": "note", "text_uk": long}], "coverage": "partial"}
    data = {
        **item.data,
        "effects": effects,
        "item_base": {"kind": "armor", "name_en": long},
        "magic_bonus": 1,
        "homebrew": {"features": [{"name": long}]},
        "weight": None,
        "nested": {"text": long},
        "rows": [{"text": long}, 3, None],
    }
    feature = Feature("Вміння", 1, "", effects=None)

    assert length_problems(replace(item, data=data, features=(feature,))) == []


def test_publishing_refuses_an_over_long_draft_with_the_fields_problems(contract) -> None:
    spell = fixture("spell")
    draft = replace(spell, name_uk="я" * 121, data={**spell.data, "casting_time": "я" * 301})

    built = build_records(ENTRY_ID, "spell", draft, contract)

    assert isinstance(built, list)
    assert [problem.path for problem in built] == ["name_uk", "data.casting_time"]


def test_an_over_long_draft_also_lists_what_else_is_missing(contract) -> None:
    spell = fixture("spell")
    draft = replace(spell, name_uk="я" * 121, data={**spell.data, "level": None})

    built = build_records(ENTRY_ID, "spell", draft, contract)

    assert [problem.path for problem in built] == ["data.level", "name_uk"]
