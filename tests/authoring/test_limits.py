"""How long a draft's names, one-line values and texts may be before it is published (`limits.length_problems`)."""

import json
import re
from dataclasses import replace
from pathlib import Path

import pytest

from homebrew.authoring.domain.build import (
    CATEGORIES,
    LANGUAGE_PICKS,
    OWN_LANGUAGES,
    PARENT_UNAVAILABLE,
    build_records,
    dnd_parent,
)
from homebrew.authoring.domain.completeness import completeness_problems
from homebrew.authoring.domain.contract import Problem
from homebrew.authoring.domain.draft import Draft, Feature
from homebrew.authoring.domain.effects import parse_effects
from homebrew.authoring.domain.limits import (
    CONTRACT_TEXTS,
    LONG_TEXT_KEYS,
    MAX_NAME,
    MAX_SHORT,
    MAX_TEXT,
    TOO_LONG,
    excerpt,
    length_problems,
    too_long,
)
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir

FIXTURES = Path(__file__).parent / "fixtures"
#: The editor's copy of the limits (`limits.ts`): the two must agree.
EDITOR_LIMITS = Path(__file__).parents[2] / "frontend" / "src" / "features" / "editor" / "limits.ts"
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


def test_the_editor_mirrors_the_limits() -> None:
    """`limits.ts` says the same numbers and long-text keys (it says it mirrors this module)."""
    source = EDITOR_LIMITS.read_text(encoding="utf-8")

    def number(name: str) -> int:
        match = re.search(rf"export const {name} = ([\d_]+);", source)
        assert match, name
        return int(match[1].replace("_", ""))

    keys = re.search(r"export const LONG_TEXT_KEYS: readonly string\[\] = \[([^\]]*)\];", source)
    assert keys
    assert (number("MAX_NAME"), number("MAX_SHORT"), number("MAX_TEXT")) == (MAX_NAME, MAX_SHORT, MAX_TEXT)
    assert tuple(re.findall(r'"([^"]+)"', keys[1])) == LONG_TEXT_KEYS


@pytest.mark.parametrize("category", CATEGORIES)
def test_the_fixtures_are_within_every_limit(category: str) -> None:
    assert length_problems(fixture(category)) == []


def test_the_message_says_the_limit_and_how_much_to_cut() -> None:
    assert too_long(135, 120) == "Не довше 120 символів: зараз 135, скоротіть на 15"
    assert too_long(20_001, 20_000) == "Не довше 20\u00a0000 символів: зараз 20\u00a0001, скоротіть на 1"


@pytest.mark.parametrize("key", ["name_uk", "name_en"])
def test_a_name_is_up_to_120_characters(key: str) -> None:
    assert length_problems(replace(fixture("spell"), **{key: "я" * 120})) == []
    assert length_problems(replace(fixture("spell"), **{key: "я" * 135})) == [
        Problem(key, "Не довше 120 символів: зараз 135, скоротіть на 15", TOO_LONG)
    ]
    assert TOO_LONG == "too_long"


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
        Problem("data.casting_time", "Не довше 300 символів: зараз 301, скоротіть на 1", TOO_LONG),
        Problem("data.duration", "Не довше 300 символів: зараз 400, скоротіть на 100", TOO_LONG),
    ]


def test_each_string_of_a_list_is_a_one_line_value() -> None:
    spell = fixture("spell")
    draft = replace(spell, data={**spell.data, "classes": ["wizard", "я" * 301, "я" * 300]})

    assert paths(draft) == ["data.classes.1"]


def test_an_item_of_a_list_is_named_by_its_place_and_its_start() -> None:
    """The editor shows the whole list's problems under the list: the message says which item."""
    spell = fixture("spell")
    item = "Дуже довга назва класу, яку вставили з буфера " * 7
    draft = replace(spell, data={**spell.data, "classes": ["wizard", item]})

    assert length_problems(draft) == [
        Problem(
            "data.classes.1",
            f"Пункт 2 («Дуже довга назва класу,…»): не довше 300 символів: зараз {len(item)}, "
            f"скоротіть на {len(item) - 300}",
            TOO_LONG,
        )
    ]


def test_an_excerpt_is_cut_with_an_ellipsis() -> None:
    assert excerpt("коротко", 24) == "коротко"
    assert excerpt("я" * 30, 24) == "я" * 23 + "…"
    assert excerpt("слово " * 10, 24) == ("слово " * 4).rstrip() + "…"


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
        "rows": [3, None, True, {"count": 2}],
    }
    feature = Feature("Вміння", 1, "", effects=None)

    assert length_problems(replace(item, data=data, features=(feature,))) == []


def test_a_string_nested_in_an_object_or_its_lists_is_a_one_line_value() -> None:
    """A starting-equipment item's name and a multiclass proficiency are typed too: each at its own path."""
    klass = fixture("class")
    long = "я" * 301
    mechanics = {
        **klass.mechanics,
        "multiclass_gained": {"armor": ["light"], "weapons": ["simple", long], "tools": []},
        "starting_equipment": [
            {"a": [{"item": "chain mail", "quantity": 1}], "b": [{"item": long, "quantity": 1}]},
            {"_": [{"item": "explorer's pack", "quantity": 1}, {"special": "x", "text_uk": long}]},
        ],
    }

    assert paths(replace(klass, mechanics=mechanics)) == [
        "mechanics.multiclass_gained.weapons.1",
        "mechanics.starting_equipment.0.b.0.item",
        "mechanics.starting_equipment.1._.1.text_uk",
    ]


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


def test_a_subspecies_without_its_parent_lists_its_lengths_too(contract) -> None:
    species = fixture("species")
    draft = replace(species, name_uk="я" * 200, data={**species.data, "subrace_of": "halfling"})

    built = build_records(ENTRY_ID, "species", draft, contract)  # no parent given

    assert [(problem.path, problem.message_uk) for problem in built] == [
        ("data.subrace_of", PARENT_UNAVAILABLE),
        ("name_uk", "Не довше 120 символів: зараз 200, скоротіть на 80"),
    ]


def test_a_subspecies_with_an_unknown_over_long_parent_names_it_once_and_shortly(contract) -> None:
    species = fixture("species")
    ref = "x" * 400
    draft = replace(species, name_uk="я" * 200, data={**species.data, "subrace_of": ref})

    built = build_records(ENTRY_ID, "species", draft, contract, dnd_parent("halfling"))

    assert [problem.path for problem in built] == ["data.subrace_of", "name_uk"]
    assert "x" * 60 not in built[0].message_uk
    assert len(built[0].message_uk) < 160


def test_a_builder_error_lists_the_lengths_too(contract) -> None:
    klass = fixture("class")
    draft = replace(klass, name_uk="я" * 121, mechanics={**klass.mechanics, "caster_progression": "weird"})

    built = build_records(ENTRY_ID, "class", draft, contract)

    assert [problem.path for problem in built] == ["draft", "name_uk"]


def test_completeness_never_echoes_a_whole_long_value() -> None:
    subclass = fixture("subclass")
    long = "z" * 5000
    spells = {"mode": "prepared", "by_level": {"3": [{"name_en": long}, {"homebrew": long}]}}
    draft = replace(subclass, data={**subclass.data, "class": long, "subclass_spells": spells})

    messages = [problem.message_uk for problem in completeness_problems("subclass", draft)]

    assert len(messages) == 3
    assert all(len(message) < 200 for message in messages)


# --- the contract's own limits (the effects, own languages): coded the same, said the same ---


def test_an_effect_text_over_the_contracts_limit_is_a_length_problem_at_its_field(contract) -> None:
    """The editor does not cut an effect's text: the contract refuses it on publish, under that field, and the editor
    drops the problem once the field is edited (`too_long`)."""
    item = fixture("item")
    note = {"id": "note-a", "type": "note", "place": "defenses", "text": "я" * 600}
    draft = replace(item, data={**item.data, "effects": {"format": 1, "grants": [note], "coverage": "partial"}})

    built = build_records(ENTRY_ID, "item", draft, contract)

    assert isinstance(built, list)
    assert [(p.path, p.message_uk, p.code) for p in built if p.path.endswith(".text")] == [
        ("data.effects.grants.0.text", "Не довше 500 символів: зараз 600, скоротіть на 100", TOO_LONG)
    ]


def test_a_feature_effects_name_over_the_contracts_limit_is_named_at_the_drafts_feature(contract) -> None:
    klass = fixture("class")
    first, *rest = klass.features
    grant = {"id": "feat-a", "type": "feature", "name": "я" * 130, "text": "Текст."}
    effects = parse_effects({"format": 1, "grants": [grant], "coverage": "partial"})
    draft = replace(klass, features=(replace(first, effects=effects), *rest))

    built = build_records(ENTRY_ID, "class", draft, contract)

    assert isinstance(built, list)
    assert [(p.path, p.message_uk, p.code) for p in built if p.path.endswith(".name")] == [
        ("features.0.effects.grants.0.name", "Не довше 120 символів: зараз 130, скоротіть на 10", TOO_LONG)
    ]


def test_an_own_language_over_its_limit_is_a_length_problem(contract) -> None:
    background = fixture("background")
    mechanics = {**background.mechanics, "languages_custom": [{"name_en": "Machine Speech", "name_uk": "м" * 61}]}

    built = build_records(ENTRY_ID, "background", replace(background, mechanics=mechanics), contract)

    assert isinstance(built, list)
    assert [(p.path, p.message_uk, p.code) for p in built] == [
        ("mechanics.languages_custom.0.name_uk", "Не довше 60 символів: зараз 61, скоротіть на 1", TOO_LONG)
    ]


def test_a_blank_own_language_is_no_length_problem(contract) -> None:
    background = fixture("background")
    mechanics = {**background.mechanics, "languages_custom": [{"name_en": "Machine Speech", "name_uk": " "}]}

    built = build_records(ENTRY_ID, "background", replace(background, mechanics=mechanics), contract)

    assert [(p.path, p.code) for p in built] == [("mechanics.languages_custom.0.name_uk", None)]


def test_an_own_language_is_counted_by_its_own_rule_only(contract) -> None:
    """Its names and a pick's hint have dnd's 60 characters without end spaces (the contract's, as the editor counts
    them): never also the one-line 300, which would say another number."""
    background = fixture("background")
    mechanics = {
        **background.mechanics,
        "languages_custom": [{"name_en": "Machine Speech", "name_uk": "м" * 350}],
        "languages_custom_any": [{"count": 1, "text_uk": "р" * 320}],
    }

    built = build_records(ENTRY_ID, "background", replace(background, mechanics=mechanics), contract)

    assert isinstance(built, list)
    assert [(p.path, p.message_uk) for p in built] == [
        ("mechanics.languages_custom.0.name_uk", "Не довше 60 символів: зараз 350, скоротіть на 290"),
        ("mechanics.languages_custom_any.0.text_uk", "Не довше 60 символів: зараз 320, скоротіть на 260"),
    ]


def test_an_own_language_padded_with_spaces_is_counted_without_them(contract) -> None:
    background = fixture("background")
    padded = " " * 250 + "м" * 55
    mechanics = {**background.mechanics, "languages_custom": [{"name_en": "Machine Speech", "name_uk": padded}]}

    assert length_problems(replace(background, mechanics=mechanics)) == []
    assert isinstance(build_records(ENTRY_ID, "background", replace(background, mechanics=mechanics), contract), tuple)


def test_the_own_language_texts_are_the_builders_keys() -> None:
    assert set(CONTRACT_TEXTS) == {OWN_LANGUAGES, LANGUAGE_PICKS}
