import copy
import hashlib
import json
import re
from pathlib import Path

import pytest

from homebrew.authoring.domain.build import CATEGORIES, build_compendium, build_mechanics
from homebrew.authoring.domain.contract import Problem
from homebrew.authoring.domain.draft import USES_SCALING, Draft
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir

FIXTURES = Path(__file__).parent / "fixtures"
ENTRY_ID = "hb-abcdefgh23"
LONG_ABILITIES = ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")
CYRILLIC = re.compile("[а-яіїєґ]", re.IGNORECASE)

# SHA-256 of dnd-sheet `git show 30fd265:contract/<file>`: the copies stay byte for byte.
DND_SHEET_F767EDB = {
    "compendium-format.json": "d146a0f209ef43b95d5c1890730f2699d368500b1676715aa694712da925f838",
    "compendium-entry.schema.json": "482cb4ce31dcb62e1822d58b8be8b241dbb499249e6348ebc0ccc4067a0f99c3",
    "mechanics-format.json": "4c39954fa1d4d6a0c5aa11f2b4bbd725fad4f1d67e7b4a2f6534626c56d51199",
    "fixtures/homebrew/records.json": "bddb47ca902695e1b59afb6b906b76af02f989414a17d7deda1e29091f4c9c63",
    "fixtures/homebrew/wave2-library.json": "032158da738169b060b295929d76cfef9d7b5c4214155a41bf5f99ace9475bac",
    "effects.schema.json": "6faeb65fab33672d53ee02a90dce09fc685f5c7a0007033865137f833bf58478",
    "fixtures/homebrew/effects-library.json": "d3b7fabbcbbaf8dbec88fd17b99364995151f108fc06e350193c5f655594d85d",
    "dnd-reference.json": "cbae8c00729679cbb4dddb2e73ff4bea0cd388f8d10b22d58d1de8de24981de8",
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
    for name, digest in DND_SHEET_F767EDB.items():
        assert hashlib.sha256((repo_contract_dir() / name).read_bytes()).hexdigest() == digest, name


def test_readme_names_the_source_commit():
    first_line = (repo_contract_dir() / "README.md").read_text(encoding="utf-8").splitlines()[0]

    assert "30fd265" in first_line
    assert "dnd-sheet" in first_line


def test_fixture_per_category():
    # `<category>-from-editor.json` are the SPA forms' output, checked in test_editor_drafts.py.
    stems = [path.stem for path in FIXTURES.glob("*.json") if not path.stem.endswith("-from-editor")]

    assert sorted(stems) == sorted(CATEGORIES)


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
        data={**raw["data"], "subrace_of": "halfling"},
        mechanics={**raw["mechanics"], "subrace_of": "halfling"},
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


def test_only_the_homebrew_license_passes(contract):
    compendium, mechanics = records("feat")

    assert contract.problems("feat", {**compendium, "license": "homebrew"}, mechanics) == []
    for license_ in ("srd", "proprietary", "mine"):
        assert paths(contract.problems("feat", {**compendium, "license": license_}, mechanics)) == ["license"]


def test_the_schema_has_the_homebrew_license_itself():
    schema = json.loads((repo_contract_dir() / "compendium-entry.schema.json").read_text(encoding="utf-8"))

    assert "homebrew" in schema["properties"]["license"]["enum"]
    assert not (repo_contract_dir() / "homebrew-overlay.json").exists()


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
    def snapshot() -> dict[str, bytes]:
        return {str(path): path.read_bytes() for path in repo_contract_dir().rglob("*") if path.is_file()}

    before = snapshot()
    JsonFormatContract.load(repo_contract_dir())

    assert snapshot() == before


# --- the homebrew block of compendium-format.json ------------------------------

HB_FEATURE = {"name": "Лють", "level": 3, "uses": {"count": 2, "per": "long"}}


def with_homebrew(block, category="subclass"):
    compendium, mechanics = records(category)
    compendium["data"]["homebrew"] = block
    return compendium, mechanics


def test_data_homebrew_features_pass(contract):
    compendium, mechanics = with_homebrew({"features": [HB_FEATURE]})

    assert contract.problems("subclass", compendium, mechanics) == []


@pytest.mark.parametrize(
    ("block", "path"),
    [
        ({"features": [HB_FEATURE], "spells": []}, "data.homebrew.spells"),
        ({}, "data.homebrew.features"),
        ({"features": []}, "data.homebrew.features"),
        ({"features": "x"}, "data.homebrew.features"),
        ({"features": [{**HB_FEATURE, "extra": 1}]}, "data.homebrew.features.0"),
        ({"features": [{"name": "Лють", "level": 3}]}, "data.homebrew.features.0"),
        ({"features": [{**HB_FEATURE, "name": " "}]}, "data.homebrew.features.0.name"),
        ({"features": [{**HB_FEATURE, "level": 21}]}, "data.homebrew.features.0.level"),
        ({"features": [{**HB_FEATURE, "level": True}]}, "data.homebrew.features.0.level"),
        ({"features": [{**HB_FEATURE, "uses": {"count": 2}}]}, "data.homebrew.features.0.uses"),
        ({"features": [{**HB_FEATURE, "uses": None}]}, "data.homebrew.features.0.uses"),
        ({"features": [{**HB_FEATURE, "uses": {"count": 0, "per": "long"}}]}, "data.homebrew.features.0.uses.count"),
        (
            {"features": [{**HB_FEATURE, "uses": {"count": True, "per": "long"}}]},
            "data.homebrew.features.0.uses.count",
        ),
        ({"features": [{**HB_FEATURE, "uses": {"count": 1, "per": "day"}}]}, "data.homebrew.features.0.uses.per"),
        ({"features": [HB_FEATURE, {**HB_FEATURE, "name": ""}]}, "data.homebrew.features.1.name"),
    ],
)
def test_data_homebrew_refused(contract, block, path):
    compendium, mechanics = with_homebrew(block)

    problems = contract.problems("subclass", compendium, mechanics)

    assert paths(problems) == [path]
    assert CYRILLIC.search(problems[0].message_uk)


def test_homebrew_constants_are_the_blocks(contract):
    compendium, mechanics = records("feat")
    compendium.update(source_id="phb", status="draft")

    assert sorted(paths(contract.problems("feat", compendium, mechanics))) == ["source_id", "status"]


@pytest.mark.parametrize(
    "bad",
    [
        "homebrew/feat/hb-abcdefgh2",
        "homebrew/feat/HB-abcdefgh23",
        "homebrew/feat/hb-abcdefgh2!",
        "homebrew/spell/hb-abcdefgh23",
    ],
)
def test_the_id_pattern_is_the_blocks(contract, bad):
    compendium, mechanics = records("feat")

    assert paths(contract.problems("feat", {**compendium, "id": bad}, mechanics)) == ["id"]


def test_ids_dnd_sheet_accepts_are_accepted(contract):
    # Our own ids are a-z2-7; the contract (and dnd-sheet's examples) also allow 0, 1, 8 and 9.
    compendium, mechanics = records("feat")

    assert contract.problems("feat", {**compendium, "id": "homebrew/feat/hb-k3x9q2m7p0"}, mechanics) == []


def test_the_block_names_our_eight_categories():
    spec = json.loads((repo_contract_dir() / "compendium-format.json").read_text(encoding="utf-8"))

    assert sorted(spec["homebrew"]["categories"]) == sorted(CATEGORIES)


def test_version_keys_of_a_published_version_match_dnd_sheet():
    spec = json.loads((repo_contract_dir() / "compendium-format.json").read_text(encoding="utf-8"))

    assert spec["homebrew"]["version_key"] == "hb:<id>@<n>"
    assert re.fullmatch(r"hb:hb-[a-z0-9]{10}@[1-9][0-9]*", f"hb:{ENTRY_ID}@3")


# --- dnd-sheet's own homebrew examples -----------------------------------------


def dnd_records() -> list[dict]:
    return json.loads((repo_contract_dir() / "fixtures" / "homebrew" / "records.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("record", dnd_records(), ids=lambda record: record["id"])
def test_dnd_sheets_homebrew_examples_pass(contract, record):
    # The examples carry the compendium record only; the mechanics half is ours to build.
    problems = contract.problems(record["category"], record, None)

    assert [problem for problem in problems if not problem.path.startswith("mechanics")] == []


# --- skills of mechanics-format.json -------------------------------------------


def test_rules_list_twenty_skills_culture_and_engineering_after_religion(contract):
    assert len(contract.skills) == 20
    religion = contract.skills.index("religion")
    assert contract.skills[religion + 1 : religion + 3] == ("culture", "engineering")


@pytest.mark.parametrize(
    ("category", "field", "value", "path"),
    [
        (
            "class",
            "skill_choices",
            [{"count": 2, "from": ["athletics", "stealing"]}],
            "mechanics.skill_choices.0.from.1",
        ),
        ("class", "skill_choices", [{"count": 1, "from": ["Athletics"]}], "mechanics.skill_choices.0.from.0"),
        ("species", "skill_proficiencies", ["survival", "hiding"], "mechanics.skill_proficiencies.1"),
        ("background", "skill_proficiencies", ["stealth", "lockpicking"], "mechanics.skill_proficiencies.1"),
    ],
)
def test_unknown_skill_refused(contract, category, field, value, path):
    compendium, mechanics = records(category)
    mechanics[field] = value

    problems = contract.problems(category, compendium, mechanics)

    assert paths(problems) == [path]
    assert CYRILLIC.search(problems[0].message_uk)


def test_every_known_skill_passes(contract):
    skills = list(contract.skills)
    compendium, mechanics = records("species")
    mechanics["skill_proficiencies"] = skills
    compendium_class, mechanics_class = records("class")
    mechanics_class["skill_choices"] = [{"count": 2, "from": skills}]

    assert contract.problems("species", compendium, mechanics) == []
    assert contract.problems("class", compendium_class, mechanics_class) == []


# --- format 2: dnd-sheet's wave-2 library examples ------------------------------


def wave2_library() -> list[dict]:
    path = repo_contract_dir() / "fixtures" / "homebrew" / "wave2-library.json"
    return json.loads(path.read_text(encoding="utf-8"))["entries"]


def wave2(entry_id: str) -> dict:
    return copy.deepcopy(next(item for item in wave2_library() if item["id"] == entry_id))


@pytest.mark.parametrize("item", wave2_library(), ids=lambda item: item["id"])
def test_dnd_sheets_wave2_examples_pass(contract, item):
    assert contract.problems(item["category"], item["compendium"], item["mechanics"]) == []


def test_the_wave2_species_without_a_parent_says_null(contract):
    item = wave2("hb-g7ybfk2m4q")
    assert item["compendium"]["data"]["subrace_of"] is None
    del item["compendium"]["data"]["subrace_of"]

    assert paths(contract.problems("species", item["compendium"], item["mechanics"])) == ["data.subrace_of"]


def test_format_1_records_still_pass(contract):
    compendium, mechanics = with_homebrew({"features": [HB_FEATURE]})

    assert contract.problems("subclass", compendium, mechanics) == []


ASH = "hb-a5hd0m3kwe"
ACID = "hb-q2kc8w5zrt"
DEEP = "hb-d4nr6xh2ve"
SPELLS_1 = ("subclass_spells", "by_level", "1")


def ash_problems(contract, change) -> list[Problem]:
    record = wave2(ASH)["compendium"]
    change(record["data"])
    return contract.problems("subclass", record, None)


def spells_at(data: dict, level: str) -> list:
    return data["subclass_spells"]["by_level"][level]


@pytest.mark.parametrize(
    ("change", "path"),
    [
        (lambda d: d["homebrew"].update(format=3), "data.homebrew.format"),
        (lambda d: d["homebrew"].update(format=True), "data.homebrew.format"),
        (lambda d: d["homebrew"].update(spells=[]), "data.homebrew.spells"),
        (lambda d: d["homebrew"]["features"][0].pop("text"), "data.homebrew.features.0"),
        (lambda d: d["homebrew"]["features"][0].update(extra=1), "data.homebrew.features.0"),
        (lambda d: d["homebrew"]["features"][0].update(text=None), "data.homebrew.features.0.text"),
        (lambda d: d["homebrew"]["features"][0].update(level=21), "data.homebrew.features.0.level"),
        (lambda d: d["homebrew"]["features"][1].pop("per"), "data.homebrew.features.1"),
        (lambda d: d["homebrew"]["features"][1].pop("uses"), "data.homebrew.features.1"),
        (lambda d: d["homebrew"]["features"][1].update(uses="wisdom_mod"), "data.homebrew.features.1.uses"),
        (lambda d: d["homebrew"]["features"][1].update(uses=0), "data.homebrew.features.1.uses"),
        (lambda d: d["homebrew"]["features"][1].update(uses=True), "data.homebrew.features.1.uses"),
        (
            lambda d: d["homebrew"]["features"][1].update(uses={"count": 1, "per": "long"}),
            "data.homebrew.features.1.uses",
        ),
        (lambda d: d["homebrew"]["features"][1].update(per="day"), "data.homebrew.features.1.per"),
        (lambda d: d["homebrew"].update(features="x"), "data.homebrew.features"),
        (lambda d: d["homebrew"].update(parent_version=2), "data.homebrew.parent_version"),
        (lambda d: d["subclass_spells"].update(mode="known"), "data.subclass_spells.mode"),
        (lambda d: d["subclass_spells"].update(extra=1), "data.subclass_spells"),
        (lambda d: d["subclass_spells"].update(by_level=[]), "data.subclass_spells.by_level"),
        (
            lambda d: d["subclass_spells"]["by_level"].update({"21": [{"name_en": "Wish"}]}),
            "data.subclass_spells.by_level.21",
        ),
        (
            lambda d: d["subclass_spells"]["by_level"].update({"01": [{"name_en": "Wish"}]}),
            "data.subclass_spells.by_level.01",
        ),
        (lambda d: d["subclass_spells"]["by_level"].update({"5": []}), "data.subclass_spells.by_level.5"),
        (lambda d: spells_at(d, "1").append({"homebrew": "Burning"}), "data.subclass_spells.by_level.1"),
        (lambda d: spells_at(d, "1").append({"name_en": " "}), "data.subclass_spells.by_level.1"),
        (
            lambda d: spells_at(d, "1").append({"name_en": "Bless", "homebrew": "hb-ab12cd34ef"}),
            "data.subclass_spells.by_level.1",
        ),
        (lambda d: d.update({"class": "Cleric"}), "data.class"),
        (lambda d: d.update({"class": "homebrew/spell/hb-ab12cd34ef"}), "data.class"),
        (lambda d: d.update({"class": "homebrew/species/hb-ab12cd34ef"}), "data.class"),
    ],
)
def test_format_2_refused(contract, change, path):
    problems = ash_problems(contract, change)

    assert paths(problems) == [path], problems
    assert all(CYRILLIC.search(problem.message_uk) for problem in problems)


@pytest.mark.parametrize("parent", ["cleric", "homebrew/class/hb-k3x9q2m7pa"])
def test_format_2_parent_keys_pass(contract, parent):
    assert ash_problems(contract, lambda d: d.update({"class": parent})) == []


def test_format_2_features_may_be_empty(contract):
    assert ash_problems(contract, lambda d: d["homebrew"].update(features=[])) == []


def test_format_1_features_may_not_be_empty(contract):
    compendium, mechanics = with_homebrew({"features": []})

    assert paths(contract.problems("subclass", compendium, mechanics)) == ["data.homebrew.features"]


def test_format_1_parent_is_not_checked(contract):
    # dnd reads a format-1 record's `data.class` as it always has; the parent rule is format 2's.
    compendium, mechanics = with_homebrew({"features": [HB_FEATURE]})
    compendium["data"]["class"] = "Fighter"

    assert contract.problems("subclass", compendium, mechanics) == []


def test_subclass_spells_only_on_a_format_2_subclass(contract):
    spells = wave2(ASH)["compendium"]["data"]["subclass_spells"]
    old, mechanics = with_homebrew({"features": [HB_FEATURE]})
    old["data"]["subclass_spells"] = spells
    species = wave2(DEEP)
    species["compendium"]["data"]["subclass_spells"] = spells

    assert paths(contract.problems("subclass", old, mechanics)) == ["data.subclass_spells"]
    assert paths(contract.problems("species", species["compendium"], species["mechanics"])) == ["data.subclass_spells"]


def test_parent_version_only_on_a_subspecies_of_a_homebrew_parent(contract):
    acid = wave2(ACID)
    acid["compendium"]["data"]["homebrew"]["parent_version"] = 0
    deep = wave2(DEEP)
    deep["compendium"]["data"]["homebrew"]["parent_version"] = 1
    old = wave2(ACID)
    del old["compendium"]["data"]["homebrew"]["format"]
    old["compendium"]["data"]["homebrew"]["features"] = [HB_FEATURE]

    assert paths(contract.problems("species", acid["compendium"], acid["mechanics"])) == [
        "data.homebrew.parent_version"
    ]
    assert paths(contract.problems("species", deep["compendium"], deep["mechanics"])) == [
        "data.homebrew.parent_version"
    ]
    assert paths(contract.problems("species", old["compendium"], old["mechanics"])) == ["data.homebrew.parent_version"]


@pytest.mark.parametrize("parent", ["Halfling", "homebrew/class/hb-ab12cd34ef", "homebrew/spell/hb-ab12cd34ef"])
def test_subrace_of_is_a_parent_key_on_format_2(contract, parent):
    deep = wave2(DEEP)
    deep["compendium"]["data"]["subrace_of"] = parent

    problems = contract.problems("species", deep["compendium"], deep["mechanics"])

    assert paths(problems) == ["data.subrace_of"]
    assert "homebrew/species/hb-" in problems[0].message_uk


@pytest.mark.parametrize("parent", ["halfling", "homebrew/species/hb-ab12cd34ef"])
def test_subrace_of_a_dnd_or_homebrew_species_passes(contract, parent):
    deep = wave2(DEEP)
    deep["compendium"]["data"]["subrace_of"] = parent
    deep["mechanics"]["subrace_of"] = parent

    assert contract.problems("species", deep["compendium"], deep["mechanics"]) == []


@pytest.mark.parametrize(
    ("spell_id", "ok"),
    [
        ("hb-ab12cd34ef", True),  # dnd's alphabet (a-z, 0-9), wider than the ids we make
        ("hb-abcdefgh23", True),
        ("hb-ABCDEFGH23", False),
        ("hb-abcdefgh2", False),
        ("hb-abcdefgh234", False),
        ("spell/hb-abcdefgh23", False),
        ("homebrew/spell/hb-abcdefgh23", False),
        ("class/hb-abcdefgh23", False),
        ("", False),
        (None, False),
        (12, False),
    ],
)
def test_homebrew_spell_ref_is_an_id_of_a_homebrew_spell_record(contract, spell_id, ok):
    """A ref's id is what makes `homebrew/spell/<id>` match the contract's record id pattern, nothing else."""
    problems = ash_problems(contract, lambda d: spells_at(d, "1").append({"homebrew": spell_id}))

    assert paths(problems) == ([] if ok else ["data.subclass_spells.by_level.1"])


def test_species_mechanics_need_own_ability_fixed(contract):
    deep = wave2(DEEP)
    del deep["mechanics"]["own_ability_fixed"]

    assert paths(contract.problems("species", deep["compendium"], deep["mechanics"])) == [
        "mechanics.own_ability_fixed"
    ]


def test_own_ability_fixed_is_checked_like_ability_fixed(contract):
    deep = wave2(DEEP)
    deep["mechanics"]["own_ability_fixed"] = {"luck": 1}

    assert paths(contract.problems("species", deep["compendium"], deep["mechanics"])) == [
        "mechanics.own_ability_fixed"
    ]


def test_species_tools_any_is_optional(contract):
    deep = wave2(DEEP)
    del deep["mechanics"]["tools_any"]

    assert contract.problems("species", deep["compendium"], deep["mechanics"]) == []


def test_the_uses_scaling_is_the_contracts():
    spec = json.loads((repo_contract_dir() / "compendium-format.json").read_text(encoding="utf-8"))
    item = spec["homebrew"]["data_extra"]["homebrew"]["features"]["item"]

    assert item["uses?"].startswith("int >= 1 | proficiency_bonus | <str|dex|con|int|wis|cha>_mod")
    expected = ("proficiency_bonus", *(f"{ability}_mod" for ability in ("str", "dex", "con", "int", "wis", "cha")))
    assert expected == USES_SCALING


# --- effects: compendium-format.json → effects, effects.schema.json -----------------


def effects_library() -> list[dict]:
    path = repo_contract_dir() / "fixtures" / "homebrew" / "effects-library.json"
    return json.loads(path.read_text(encoding="utf-8"))["entries"]


def effects_record(name_en: str) -> dict:
    return copy.deepcopy(next(item for item in effects_library() if item["compendium"]["name_en"] == name_en))


@pytest.mark.parametrize("item", effects_library(), ids=lambda item: item["id"])
def test_dnd_sheets_effects_examples_pass(contract, item):
    assert contract.problems(item["category"], item["compendium"], item["mechanics"]) == []


def test_the_effects_schema_is_checked_in_data(contract):
    item = effects_record("Dawnforged Plate")
    data = item["compendium"]["data"]
    data["magic_bonus"] = 4
    data["item_base"] = {"kind": "armor", "key": "longsword"}
    data["effects"]["grants"][0]["damage"] = ["sunlight"]

    found = contract.problems("item", item["compendium"], None)

    assert [(problem.path, problem.code) for problem in found] == [
        ("data.effects.grants.0.damage.0", "effect_invalid"),
        ("data.item_base.key", "effect_invalid"),
        ("data.magic_bonus", "effect_invalid"),
    ]


def test_the_effects_schema_is_checked_in_a_format_2_feature(contract):
    item = effects_record("Silent Watch")
    feature = item["compendium"]["data"]["homebrew"]["features"][0]
    feature["effects"]["grants"][1]["range"] = 1000
    del feature["effects"]["coverage"]

    found = contract.problems("subclass", item["compendium"], None)

    assert [problem.path for problem in found] == [
        "data.homebrew.features.0.effects.coverage",
        "data.homebrew.features.0.effects.grants.1.range",
    ]
    assert found[1].message_uk == "Має бути не більше 300"


@pytest.mark.parametrize(
    ("category", "key"),
    [("spell", "effects"), ("class", "effects"), ("feat", "item_base"), ("background", "magic_bonus")],
)
def test_effects_keys_only_where_the_contract_puts_them(contract, category, key):
    compendium, mechanics = records(category)
    compendium["data"][key] = {"format": 1, "grants": [], "coverage": "full"} if key == "effects" else 1

    assert (f"data.{key}", "Невідоме поле: у форматі категорії його немає") in [
        (problem.path, problem.message_uk) for problem in contract.problems(category, compendium, mechanics)
    ]


def test_feature_effects_only_in_the_feature_categories(contract):
    item = effects_record("Silent Watch")
    feature = item["compendium"]["data"]["homebrew"]["features"][0]
    feature["foo"] = 1

    found = contract.problems("subclass", item["compendium"], None)

    assert [problem.path for problem in found] == ["data.homebrew.features.0"]
    assert "можна effects" in found[0].message_uk


# --- dnd 2a1ff49: Culture, Engineering, Thieves' Cant ---------------------------


def test_a_background_with_culture_and_thieves_cant_builds(contract):
    compendium, mechanics = records("background")
    mechanics["skill_proficiencies"] = ["culture", "engineering"]
    mechanics["languages"] = ["thieves' cant"]

    assert contract.problems("background", compendium, mechanics) == []


def test_an_effect_choosing_culture_passes_the_schema(contract):
    compendium, mechanics = records("background")
    grant = {
        "id": "skill",
        "type": "proficiency",
        "category": "skill",
        "choose": {"count": 1, "from": ["culture", "insight"]},
    }
    language = {"id": "cant", "type": "proficiency", "category": "language", "keys": ["thieves' cant"]}
    compendium["data"]["effects"] = {"format": 1, "grants": [grant, language], "coverage": "full"}

    assert contract.problems("background", compendium, mechanics) == []


# --- starting_equipment of a background (compendium-format.json → homebrew.background_mechanics) ------------------

#: dnd-sheet's starting_equipment.py reads it all: a plain group, a choice of three, a kind with an exception, money.
GOOD_EQUIPMENT = [
    {
        "_": [
            {"item": "common clothes"},
            {"item": "torch", "quantity": 10},
            {"special": "letter of introduction", "text_uk": "letter of introduction"},
            {"equipment_type": "toolArtisan", "except": ["alchemist's supplies"], "text_uk": "artisan's tools"},
            {"money": {"gp": 10, "sp": 5}},
        ]
    },
    {
        "a": [{"item": "book"}],
        "b": [{"special": "prayer wheel", "text_uk": "prayer wheel"}],
        "c": [{"item": "dagger"}],
    },
    {"a": [{"equipment_type": "instrumentMusical"}], "b": [{"equipment_type": "setGaming", "quantity": 1}]},
]


def equipment_problems(contract, equipment) -> list[str]:
    compendium, mechanics = records("background")
    mechanics["starting_equipment"] = equipment
    return paths(contract.problems("background", compendium, mechanics))


def test_starting_equipment_in_dnds_shape_passes(contract):
    assert equipment_problems(contract, GOOD_EQUIPMENT) == []
    assert equipment_problems(contract, []) == []


@pytest.mark.parametrize(
    ("equipment", "path"),
    [
        ({"_": []}, "mechanics.starting_equipment"),
        ([[]], "mechanics.starting_equipment.0"),
        ([{}], "mechanics.starting_equipment.0"),
        ([{"_": []}], "mechanics.starting_equipment.0._"),
        ([{"a": [{"item": "book"}]}], "mechanics.starting_equipment.0"),
        ([{"a": [{"item": "book"}], "c": [{"item": "dagger"}]}], "mechanics.starting_equipment.0"),
        ([{"_": [{"item": "book"}], "a": [{"item": "dagger"}]}], "mechanics.starting_equipment.0"),
        ([{"_": ["book"]}], "mechanics.starting_equipment.0._.0"),
        ([{"_": [{"item": "book", "special": "book", "text_uk": "x"}]}], "mechanics.starting_equipment.0._.0"),
        ([{"_": [{"quantity": 1}]}], "mechanics.starting_equipment.0._.0"),
        ([{"_": [{"item": "book", "colour": "red"}]}], "mechanics.starting_equipment.0._.0"),
        ([{"_": [{"item": "Book"}]}], "mechanics.starting_equipment.0._.0"),
        ([{"_": [{"item": "book "}]}], "mechanics.starting_equipment.0._.0"),
        ([{"_": [{"item": " "}]}], "mechanics.starting_equipment.0._.0"),
        ([{"_": [{"item": "book", "quantity": 0}]}], "mechanics.starting_equipment.0._.0"),
        ([{"_": [{"item": "book", "quantity": 1001}]}], "mechanics.starting_equipment.0._.0"),
        ([{"_": [{"item": "book", "quantity": True}]}], "mechanics.starting_equipment.0._.0"),
        ([{"_": [{"item": "book", "except": ["dagger"]}]}], "mechanics.starting_equipment.0._.0"),
        ([{"_": [{"equipment_type": "toolAny"}]}], "mechanics.starting_equipment.0._.0"),
        ([{"_": [{"equipment_type": "toolArtisan", "except": []}]}], "mechanics.starting_equipment.0._.0"),
        ([{"_": [{"equipment_type": "toolArtisan", "except": [""]}]}], "mechanics.starting_equipment.0._.0"),
        ([{"_": [{"special": "mule"}]}], "mechanics.starting_equipment.0._.0"),
        ([{"_": [{"special": "mule", "text_uk": " "}]}], "mechanics.starting_equipment.0._.0"),
        ([{"_": [{"money": {}}]}], "mechanics.starting_equipment.0._.0"),
        ([{"_": [{"money": {"gp": 0}}]}], "mechanics.starting_equipment.0._.0"),
        ([{"_": [{"money": {"zm": 1}}]}], "mechanics.starting_equipment.0._.0"),
        ([{"_": [{"money": {"gp": 1}, "quantity": 2}]}], "mechanics.starting_equipment.0._.0"),
        ([{"a": [{"money": {"gp": 1}}], "b": [{"item": "book"}]}], "mechanics.starting_equipment.0.a.0"),
    ],
)
def test_starting_equipment_dnd_would_drop_is_refused(contract, equipment, path):
    """Each is a record dnd-sheet's `characters/domain/starting_equipment.py` (2a1ff49) refuses, so dnd would drop
    the whole background: refused here first, with the place it is wrong."""
    compendium, mechanics = records("background")
    mechanics["starting_equipment"] = equipment

    problems = contract.problems("background", compendium, mechanics)

    assert paths(problems) == [path]
    assert CYRILLIC.search(problems[0].message_uk)


def test_a_class_starting_equipment_is_not_the_backgrounds(contract):
    compendium, mechanics = records("class")
    mechanics["starting_equipment"] = [{"_": [{"special": "mule"}]}]

    assert "mechanics.starting_equipment.0._.0" not in paths(contract.problems("class", compendium, mechanics))


# --- dnd 528a87b: own languages (compendium-format.json → homebrew.languages) -------------------------------------

MACHINE = {"name_en": "Machine Speech", "name_uk": "машинна мова"}
DEAD = {"count": 3, "text_uk": "мертві мови", "text_en": "dead languages"}


@pytest.mark.parametrize("category", ["species", "background"])
def test_own_languages_in_dnds_shape_pass(contract, category):
    compendium, mechanics = records(category)
    mechanics["languages"] = ["common", "thieves' cant"]
    mechanics["languages_custom"] = [MACHINE, {"name_en": "Void Speech", "name_uk": "мова Порожнечі"}]
    mechanics["languages_custom_any"] = [DEAD, {"count": 1, "text_uk": "рідна мова духа"}]

    assert contract.problems(category, compendium, mechanics) == []


@pytest.mark.parametrize("category", ["species", "background"])
def test_empty_own_languages_pass(contract, category):
    compendium, mechanics = records(category)
    mechanics["languages_custom"] = []
    mechanics["languages_custom_any"] = []

    assert contract.problems(category, compendium, mechanics) == []


def test_own_languages_are_not_a_class_field(contract):
    compendium, mechanics = records("class")
    mechanics["languages_custom"] = [MACHINE]

    assert paths(contract.problems("class", compendium, mechanics)) == ["mechanics.languages_custom"]


@pytest.mark.parametrize("category", ["species", "background"])
@pytest.mark.parametrize(
    ("field", "value", "path"),
    [
        ("languages", ["common", "machine speech"], "mechanics.languages.1"),
        ("languages", ["Common"], "mechanics.languages.0"),
        ("languages", "common", "mechanics.languages"),
        ("languages_custom", MACHINE, "mechanics.languages_custom"),
        ("languages_custom", ["machine speech"], "mechanics.languages_custom.0"),
        ("languages_custom", [{"name_en": "Machine Speech"}], "mechanics.languages_custom.0.name_uk"),
        ("languages_custom", [{**MACHINE, "name_en": ""}], "mechanics.languages_custom.0.name_en"),
        ("languages_custom", [{**MACHINE, "name_uk": "  "}], "mechanics.languages_custom.0.name_uk"),
        ("languages_custom", [{**MACHINE, "name_uk": 7}], "mechanics.languages_custom.0.name_uk"),
        ("languages_custom", [{**MACHINE, "name_uk": "м" * 61}], "mechanics.languages_custom.0.name_uk"),
        ("languages_custom", [{**MACHINE, "note": "x"}], "mechanics.languages_custom.0"),
        ("languages_custom_any", DEAD, "mechanics.languages_custom_any"),
        ("languages_custom_any", [3], "mechanics.languages_custom_any.0"),
        ("languages_custom_any", [{**DEAD, "count": 0}], "mechanics.languages_custom_any.0.count"),
        ("languages_custom_any", [{**DEAD, "count": 11}], "mechanics.languages_custom_any.0.count"),
        ("languages_custom_any", [{**DEAD, "count": True}], "mechanics.languages_custom_any.0.count"),
        ("languages_custom_any", [{**DEAD, "count": "2"}], "mechanics.languages_custom_any.0.count"),
        ("languages_custom_any", [{"count": 2}], "mechanics.languages_custom_any.0.text_uk"),
        ("languages_custom_any", [{**DEAD, "text_uk": ""}], "mechanics.languages_custom_any.0.text_uk"),
        ("languages_custom_any", [{**DEAD, "text_uk": "м" * 61}], "mechanics.languages_custom_any.0.text_uk"),
        ("languages_custom_any", [{**DEAD, "text_en": 7}], "mechanics.languages_custom_any.0.text_en"),
        ("languages_custom_any", [{**DEAD, "name_uk": "x"}], "mechanics.languages_custom_any.0"),
    ],
)
def test_a_language_form_dnd_refuses_is_refused(contract, category, field, value, path):
    """dnd's `shared/rules.py` (`custom_languages`, `custom_language_picks`, 528a87b) refuses a record with a wrong
    language form, and `languages` holds dnd's keys only: refused here first, with the place it is wrong."""
    compendium, mechanics = records(category)
    mechanics[field] = value

    problems = contract.problems(category, compendium, mechanics)

    assert paths(problems) == [path]
    assert CYRILLIC.search(problems[0].message_uk)


@pytest.mark.parametrize("text_en", ["", " ", "the book's own hint, " * 5])
def test_text_en_is_any_string_as_dnd_never_reads_it(contract, text_en):
    """dnd's `custom_language_picks` ignores `text_en` and `limits` names only name_en, name_uk, text_uk: the book's
    English hint may be long or blank."""
    compendium, mechanics = records("background")
    mechanics["languages_custom_any"] = [{**DEAD, "text_en": text_en}]

    assert contract.problems("background", compendium, mechanics) == []


def test_sixty_characters_and_ten_picks_are_the_bounds(contract):
    compendium, mechanics = records("background")
    mechanics["languages_custom"] = [{"name_en": "e" * 60, "name_uk": "м" * 60}]
    mechanics["languages_custom_any"] = [{"count": 10, "text_uk": "м" * 60, "text_en": "e" * 60}]

    assert contract.problems("background", compendium, mechanics) == []


CUSTOM_VOID = {"custom": {"name_en": "Void Speech", "name_uk": "мова Порожнечі"}}


def language_grant_problems(contract, **grant) -> list[str]:
    compendium, mechanics = records("background")
    language = {"id": "speech", "type": "proficiency", "category": "language", **grant}
    compendium["data"]["effects"] = {"format": 1, "grants": [language], "coverage": "full"}
    return paths(contract.problems("background", compendium, mechanics))


def test_a_language_grant_may_name_an_own_language(contract):
    assert language_grant_problems(contract, keys=["abyssal", CUSTOM_VOID]) == []
    assert language_grant_problems(contract, choose={"count": 1, "from": ["infernal", CUSTOM_VOID]}) == []
    assert language_grant_problems(contract, choose={"count": 2, "from": "any"}) == []


@pytest.mark.parametrize(
    "custom",
    [
        {"name_en": "Void Speech"},
        {"name_en": "Void Speech", "name_uk": ""},
        {"name_en": "Void Speech", "name_uk": "м" * 61},
        {"name_en": "Void Speech", "name_uk": "мова Порожнечі", "note": "x"},
    ],
)
def test_a_wrong_own_language_in_a_grant_is_refused(contract, custom):
    assert language_grant_problems(contract, keys=["abyssal", {"custom": custom}]) == ["data.effects.grants.0.keys.1"]
    from_ = {"count": 1, "from": ["abyssal", {"custom": custom}]}
    assert language_grant_problems(contract, choose=from_) == ["data.effects.grants.0.choose.from"]


def test_an_own_language_is_a_language_grants_only(contract):
    grant = {"id": "s", "type": "proficiency", "category": "skill", "keys": [CUSTOM_VOID]}
    compendium, mechanics = records("background")
    compendium["data"]["effects"] = {"format": 1, "grants": [grant], "coverage": "full"}

    assert paths(contract.problems("background", compendium, mechanics)) == ["data.effects.grants.0.keys.0"]
