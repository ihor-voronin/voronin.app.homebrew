"""The drafts the SPA's class, subclass, species and subspecies forms produce (`*-from-editor.json`, written and
compared by the form tests in frontend/src/features/editor/forms/) build into records the contract and R19 accept as
they are."""

import json
from pathlib import Path

import pytest

from homebrew.authoring.domain.build import build_compendium, build_mechanics, build_records, dnd_parent
from homebrew.authoring.domain.completeness import completeness_problems
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir

FIXTURES = Path(__file__).parent / "fixtures"
ENTRY_ID = "hb-abcdefgh23"


@pytest.fixture(scope="module")
def contract() -> JsonFormatContract:
    return JsonFormatContract.load(repo_contract_dir())


def editor_draft(category: str) -> Draft:
    return Draft.from_json(json.loads((FIXTURES / f"{category}-from-editor.json").read_text(encoding="utf-8")))


@pytest.mark.parametrize("category", ["class", "subclass", "species"])
def test_editor_draft_passes_the_contract(contract: JsonFormatContract, category: str) -> None:
    draft = editor_draft(category)
    compendium = build_compendium(ENTRY_ID, category, draft)
    mechanics = build_mechanics(ENTRY_ID, category, draft)

    assert contract.problems(category, compendium, mechanics) == []
    assert completeness_problems(category, draft) == []


def test_editor_class_is_a_caster_with_its_tables() -> None:
    draft = editor_draft("class")
    mechanics = build_mechanics(ENTRY_ID, "class", draft)

    assert mechanics["caster_progression"] == "1/2"
    assert mechanics["spell_slots"][1] == [2, 0, 0, 0, 0, 0, 0, 0, 0]
    assert len(mechanics["cantrips_known"]) == 20
    assert mechanics["features"] == [{"name": f.name, "level": f.level} for f in draft.features]
    assert any(feature.uses is not None for feature in draft.features)


def test_editor_species_says_size_and_speed_once() -> None:
    draft = editor_draft("species")

    assert [draft.data["size"]] == draft.mechanics["size"]
    assert draft.data["speed"] == draft.mechanics["speed"]
    assert draft.data["subrace_of"] == draft.mechanics["subrace_of"]


def test_editor_subclass_gives_spells_and_scaled_uses() -> None:
    compendium = build_compendium(ENTRY_ID, "subclass", editor_draft("subclass"))

    assert compendium["data"]["subclass_spells"] == {
        "mode": "prepared",
        "by_level": {"3": [{"name_en": "Shield of Faith"}, {"homebrew": "hb-stormbolta"}]},
    }
    assert compendium["data"]["homebrew"]["features"][0]["uses"] == "proficiency_bonus"


def test_editor_subspecies_says_its_own_numbers_and_merges_with_dnds_halfling(contract: JsonFormatContract) -> None:
    draft = editor_draft("subspecies")

    built = build_records(ENTRY_ID, "species", draft, contract, dnd_parent("halfling"))

    assert not isinstance(built, list), built
    compendium, mechanics = built
    assert mechanics["subrace_of"] == "halfling"
    assert mechanics["size"] == ["small"]
    assert mechanics["speed"] == 25
    assert mechanics["ability_fixed"] == {"dex": 2, "con": 1}
    assert mechanics["own_ability_fixed"] == {"con": 1}
    assert mechanics["languages"] == ["common", "halfling", "primordial"]
    assert compendium["data"]["size"] == "small"
    assert compendium["data"]["speed"] == 25


def test_editor_species_own_languages_reach_the_mechanics_in_dnds_order() -> None:
    mechanics = build_mechanics(ENTRY_ID, "species", editor_draft("species"))

    assert mechanics["languages"] == ["common", "primordial"]
    assert mechanics["languages_custom"] == [{"name_uk": "мова попелу", "name_en": "Ashspeech"}]
    assert mechanics["languages_custom_any"] == [{"count": 1, "text_uk": "мова вулкана"}]
    order = list(mechanics)
    assert order[order.index("languages_any_standard") + 1 : order.index("darkvision")] == [
        "languages_custom",
        "languages_custom_any",
    ]
