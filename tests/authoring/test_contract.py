import copy
import hashlib
import json
import re
from pathlib import Path

import pytest

from homebrew.authoring.domain.build import CATEGORIES, build_compendium, build_mechanics
from homebrew.authoring.domain.contract import Problem
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, apply_overlay, repo_contract_dir

FIXTURES = Path(__file__).parent / "fixtures"
ENTRY_ID = "hb-abcdefgh23"
LONG_ABILITIES = ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")
CYRILLIC = re.compile("[а-яіїєґ]", re.IGNORECASE)

# SHA-256 of dnd-sheet `git show e78de08:contract/<file>`: the copies stay byte for byte.
DND_SHEET_E78DE08 = {
    "compendium-format.json": "7b361ee4df1bf7589ab34b5366eaf52b537f2d6319c77935f04706876b916a7e",
    "compendium-entry.schema.json": "5b8911e68d7e904de039731554db7a3cc8186c8761a457afc937ac5d7747faf1",
    "mechanics-format.json": "1526b5a9d80dab8decaf5da5cba24ab31cb7adfd57de36716ac5b07abe22da92",
}


@pytest.fixture(scope="module")
def contract() -> JsonFormatContract:
    return JsonFormatContract.load(repo_contract_dir())


def records(category: str, **draft_changes) -> tuple[dict, dict | None]:
    raw = json.loads((FIXTURES / f"{category}.json").read_text(encoding="utf-8"))
    raw.update(draft_changes)
    draft = Draft.from_json(raw)
    return build_compendium(ENTRY_ID, category, draft), build_mechanics(ENTRY_ID, category, draft)


def paths(problems: list[Problem]) -> list[str]:
    return [problem.path for problem in problems]


def test_contract_files_are_byte_copies_of_dnd_sheet():
    for name, digest in DND_SHEET_E78DE08.items():
        assert hashlib.sha256((repo_contract_dir() / name).read_bytes()).hexdigest() == digest, name


def test_readme_names_the_source_commit():
    first_line = (repo_contract_dir() / "README.md").read_text(encoding="utf-8").splitlines()[0]

    assert "e78de08" in first_line
    assert "dnd-sheet" in first_line


def test_fixture_per_category():
    assert sorted(path.stem for path in FIXTURES.glob("*.json")) == sorted(CATEGORIES)


@pytest.mark.parametrize("category", CATEGORIES)
def test_fixture_builds_without_problems(contract, category):
    compendium, mechanics = records(category)

    assert contract.problems(category, compendium, mechanics) == []


@pytest.mark.parametrize("progression", ["none", "full", "1/2", "1/3", "pact"])
def test_every_caster_progression_builds_without_problems(contract, progression):
    raw = json.loads((FIXTURES / "class.json").read_text(encoding="utf-8"))
    compendium, mechanics = records("class", mechanics={**raw["mechanics"], "caster_progression": progression})

    assert contract.problems("class", compendium, mechanics) == []


def test_subspecies_builds_without_problems(contract):
    raw = json.loads((FIXTURES / "species.json").read_text(encoding="utf-8"))
    compendium, mechanics = records(
        "species",
        name_en="Deep Frostborn",
        data={**raw["data"], "subrace_of": "Frostborn"},
        mechanics={**raw["mechanics"], "subrace_of": "frostborn"},
    )

    assert mechanics is not None
    assert contract.problems("species", compendium, mechanics) == []


def test_monster_refused(contract):
    compendium, _ = records("feat")
    compendium = {**compendium, "category": "monster", "id": f"homebrew/monster/{ENTRY_ID}"}

    problems = contract.problems("monster", compendium, None)

    assert paths(problems) == ["category"]
    assert "monster" in problems[0].message_uk


@pytest.mark.parametrize("hit_die", [3, 21])
def test_hit_die_bounds(contract, hit_die):
    compendium, mechanics = records("class")
    mechanics["hit_die"] = hit_die

    problems = contract.problems("class", compendium, mechanics)

    assert problems == [Problem("mechanics.hit_die", "Кістка хітів має бути від 4 до 20")]


@pytest.mark.parametrize("hit_die", [4, 20])
def test_hit_die_edges_pass(contract, hit_die):
    compendium, mechanics = records("class")
    mechanics["hit_die"] = hit_die

    assert contract.problems("class", compendium, mechanics) == []


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("speed", 130, "Швидкість має бути від 0 до 120"),
        ("speed", -5, "Швидкість має бути від 0 до 120"),
        ("darkvision", 150, "Темнозір має бути від 0 до 120"),
    ],
)
def test_species_bounds(contract, field, value, message):
    compendium, mechanics = records("species")
    mechanics[field] = value

    assert contract.problems("species", compendium, mechanics) == [Problem(f"mechanics.{field}", message)]


def test_species_data_speed_bound(contract):
    compendium, mechanics = records("species")
    compendium["data"]["speed"] = 130

    assert contract.problems("species", compendium, mechanics) == [
        Problem("data.speed", "Швидкість має бути від 0 до 120"),
    ]


@pytest.mark.parametrize(("category", "level"), [("spell", 10), ("spell", -1), ("subclass", 0), ("subclass", 21)])
def test_data_level_bounds(contract, category, level):
    compendium, mechanics = records(category)
    compendium["data"]["level"] = level

    assert paths(contract.problems(category, compendium, mechanics)) == ["data.level"]


def test_class_level_bounds(contract):
    compendium, mechanics = records("class")
    mechanics["subclass_level"] = 21
    mechanics["features"][0]["level"] = 0
    mechanics["optional_features"] = {"Стиль бою": [[25, 1]]}

    assert paths(contract.problems("class", compendium, mechanics)) == [
        "mechanics.subclass_level",
        "mechanics.features.0.level",
        "mechanics.optional_features.Стиль бою.0",
    ]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("spell_slots", [[0] * 9] * 19),
        ("spell_slots", [[0] * 10] * 20),
        ("spell_slots", [[-1] + [0] * 8] * 20),
        ("pact_slots", [[1, 10]] * 20),
        ("pact_slots", [[1]] * 20),
        ("cantrips_known", [2] * 19),
        ("spells_known", [True] * 20),
    ],
)
def test_level_tables_shape(contract, field, value):
    compendium, mechanics = records("class")
    mechanics[field] = value

    assert paths(contract.problems("class", compendium, mechanics)) == [f"mechanics.{field}"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("saving_throws", ["con", "luck"]),
        ("spellcasting_ability", "wisdom"),
        ("multiclass_requirements", [{"con": 21}]),
        ("multiclass_requirements", [{"luck": 13}]),
        ("caster_progression", "1/4"),
    ],
)
def test_class_rules(contract, field, value):
    compendium, mechanics = records("class")
    mechanics[field] = value

    assert paths(contract.problems("class", compendium, mechanics)) == [f"mechanics.{field}"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("size", ["enormous"]),
        ("size", []),
        ("ability_fixed", {"luck": 2}),
        ("ability_choice", {"count": 1, "amount": 1, "from": ["luck"]}),
    ],
)
def test_species_rules(contract, field, value):
    compendium, mechanics = records("species")
    mechanics[field] = value

    assert paths(contract.problems("species", compendium, mechanics)) == [f"mechanics.{field}"]


def test_mechanics_required_fields(contract):
    compendium, mechanics = records("background")
    del mechanics["tools_any"]
    mechanics["favourite_colour"] = "green"

    problems = contract.problems("background", compendium, mechanics)

    assert paths(problems) == ["mechanics.tools_any", "mechanics.favourite_colour"]


def test_mechanics_constants_checked(contract):
    compendium, mechanics = records("background")
    mechanics.update(srd=True, edition="2014", source_id="phb", name_en="Other")

    assert paths(contract.problems("background", compendium, mechanics)) == [
        "mechanics.source_id",
        "mechanics.edition",
        "mechanics.srd",
        "mechanics.name_en",
    ]


def test_mechanics_missing_where_required(contract):
    compendium, _ = records("class")

    assert paths(contract.problems("class", compendium, None)) == ["mechanics"]


def test_mechanics_refused_where_not_in_format(contract):
    compendium, _ = records("subclass")

    assert paths(contract.problems("subclass", compendium, {"name_en": "x"})) == ["mechanics"]


def test_class_without_mechanics_lists_every_required_field(contract):
    compendium, mechanics = records("class", mechanics=None)

    found = paths(contract.problems("class", compendium, mechanics))

    assert "mechanics.hit_die" in found
    assert "mechanics.saving_throws" in found
    assert "mechanics.spell_slots" not in found


@pytest.mark.parametrize(
    ("category", "key", "value"),
    [
        ("spell", "ritual", None),
        ("spell", "level", True),
        ("spell", "level", "2"),
        ("spell", "school", 5),
        ("spell", "school", ""),
        ("spell", "classes", ["wizard", "sorcerer"]),
        ("spell", "classes", ["Wizard"]),
        ("spell", "classes", []),
        ("spell", "classes", "wizard"),
        ("item", "rarity", "Uncommon"),
        ("item", "magical", "так"),
        ("species", "size", "enormous"),
        ("species", "ability_increases", {"strength": 1}),
        ("species", "ability_increases", {**dict.fromkeys(LONG_ABILITIES), "charisma": "1"}),
    ],
)
def test_data_types(contract, category, key, value):
    compendium, mechanics = records(category)
    compendium["data"][key] = value

    assert paths(contract.problems(category, compendium, mechanics)) == [f"data.{key}"]


@pytest.mark.parametrize(
    ("category", "key"),
    [
        ("spell", "classes"),
        ("spell", "school"),
        ("spell", "level"),
        ("item", "rarity"),
        ("optionalfeature", "feature_type"),
    ],
)
def test_unknown_values_are_null(contract, category, key):
    compendium, mechanics = records(category)
    compendium["data"][key] = None

    assert contract.problems(category, compendium, mechanics) == []


def test_data_keys_are_the_categorys(contract):
    compendium, mechanics = records("spell")
    del compendium["data"]["duration"]
    compendium["data"]["damage"] = "2к8"

    assert paths(contract.problems("spell", compendium, mechanics)) == ["data.damage", "data.duration"]


def test_data_homebrew_must_be_an_object(contract):
    compendium, mechanics = records("feat")
    compendium["data"]["homebrew"] = []

    assert paths(contract.problems("feat", compendium, mechanics)) == ["data.homebrew"]


def test_schema_problems_have_dotted_paths(contract):
    compendium, mechanics = records("feat")
    compendium["name_en"] = ""
    compendium["page"] = "12"
    compendium["extra"] = 1
    del compendium["status"]

    found = paths(contract.problems("feat", compendium, mechanics))

    assert sorted(found) == ["extra", "name_en", "page", "status"]


def test_overlay_adds_only_the_homebrew_license(contract):
    compendium, mechanics = records("feat")

    assert contract.problems("feat", {**compendium, "license": "homebrew"}, mechanics) == []
    assert contract.problems("feat", {**compendium, "license": "srd"}, mechanics) == []
    assert paths(contract.problems("feat", {**compendium, "license": "mine"}, mechanics)) == ["license"]


def test_overlay_adds_one_license_value():
    schema = json.loads((repo_contract_dir() / "compendium-entry.schema.json").read_text(encoding="utf-8"))
    overlay = json.loads((repo_contract_dir() / "homebrew-overlay.json").read_text(encoding="utf-8"))

    merged = apply_overlay(schema, overlay)

    assert merged["properties"]["license"]["enum"] == [*schema["properties"]["license"]["enum"], "homebrew"]
    assert {**merged, "properties": {**merged["properties"], "license": schema["properties"]["license"]}} == schema


def test_overlay_with_other_keys_is_refused():
    schema = json.loads((repo_contract_dir() / "compendium-entry.schema.json").read_text(encoding="utf-8"))

    with pytest.raises(ValueError, match="status"):
        apply_overlay(schema, {"license": "homebrew", "status": "homebrew"})


def test_category_must_match(contract):
    compendium, mechanics = records("feat")

    assert "category" in paths(contract.problems("spell", compendium, mechanics))


def test_id_must_be_a_homebrew_id(contract):
    compendium, mechanics = records("feat")
    compendium["id"] = "phb-2014/feat/sentinel"

    assert paths(contract.problems("feat", compendium, mechanics)) == ["id"]


def test_empty_uk_name_is_a_problem(contract):
    compendium, mechanics = records("feat", name_uk="")

    assert "name_uk" in paths(contract.problems("feat", compendium, mechanics))


def test_messages_are_ukrainian(contract):
    compendium, mechanics = records("class")
    broken = copy.deepcopy(compendium)
    broken.update(name_en="", page="x", extra=1, data={"x": 1}, license="mine")
    mechanics = {**mechanics, "hit_die": 2, "speed": 1}
    del mechanics["saving_throws"]

    problems = contract.problems("class", broken, mechanics)

    assert len(problems) >= 7
    assert all(CYRILLIC.search(problem.message_uk) for problem in problems), problems


def test_loading_does_not_change_the_files():
    before = {path.name: path.read_bytes() for path in repo_contract_dir().iterdir()}
    JsonFormatContract.load(repo_contract_dir())

    assert {path.name: path.read_bytes() for path in repo_contract_dir().iterdir()} == before
