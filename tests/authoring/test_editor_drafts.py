"""The drafts the SPA's class, subclass and species forms produce (`*-from-editor.json`, written and compared by the
form tests in frontend/src/features/editor/forms/) build into records the contract and R19 accept as they are."""

import json
from pathlib import Path

import pytest

from homebrew.authoring.domain.build import build_compendium, build_mechanics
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
