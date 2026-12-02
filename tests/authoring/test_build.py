import json
import re
from dataclasses import replace
from pathlib import Path

import pytest

from homebrew.authoring.domain.build import (
    CATEGORIES,
    FORMAT,
    build_compendium,
    build_mechanics,
    build_records,
    normalize_data,
    record_format,
    slot_tables,
)
from homebrew.authoring.domain.completeness import subclass_spells_problems
from homebrew.authoring.domain.draft import USES_SCALING, Draft, Feature, Uses
from homebrew.authoring.domain.entry import content_hash
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir

FIXTURES = Path(__file__).parent / "fixtures"
CYRILLIC = re.compile("[а-яіїєґ]", re.IGNORECASE)
ENTRY_ID = "hb-abcdefgh23"
ZEROS = [0] * 9


@pytest.fixture(scope="module")
def contract() -> JsonFormatContract:
    return JsonFormatContract.load(repo_contract_dir())


def fixture(category: str) -> Draft:
    return Draft.from_json(json.loads((FIXTURES / f"{category}.json").read_text(encoding="utf-8")))


def class_draft(progression: str) -> Draft:
    draft = fixture("class")
    return replace(draft, mechanics={**draft.mechanics, "caster_progression": progression})


@pytest.mark.parametrize("category", CATEGORIES)
def test_draft_round_trips_through_json(category):
    raw = json.loads((FIXTURES / f"{category}.json").read_text(encoding="utf-8"))

    assert Draft.from_json(raw).to_json() == raw


def test_slot_tables():
    tables = slot_tables()
    full, half, third = (tables["spell_slots"][key] for key in ("full", "1/2", "1/3"))
    pact = tables["pact_slots"]["pact"]

    assert full[19] == [4, 3, 3, 3, 3, 2, 2, 1, 1]
    assert half[0] == ZEROS
    assert half[1] == [2, 0, 0, 0, 0, 0, 0, 0, 0]
    assert third[0] == third[1] == ZEROS
    assert third[2] == [2, 0, 0, 0, 0, 0, 0, 0, 0]
    assert pact[10] == [3, 5]


def test_slot_tables_agree_with_the_full_caster_table():
    """Paladin and eldritch knight rows equal the full caster's row at ⌈level/2⌉ and ⌈level/3⌉."""
    tables = slot_tables()
    full = tables["spell_slots"]["full"]
    for level in range(1, 21):
        half = full[-(-level // 2) - 1] if level >= 2 else ZEROS
        third = full[-(-level // 3) - 1] if level >= 3 else ZEROS
        assert tables["spell_slots"]["1/2"][level - 1] == half, level
        assert tables["spell_slots"]["1/3"][level - 1] == third, level
    assert all(len(table) == 20 for kind in tables.values() for table in kind.values())


@pytest.mark.parametrize("progression", ["full", "1/2", "1/3"])
def test_class_slots_come_from_the_table(progression):
    mechanics = build_mechanics(ENTRY_ID, "class", class_draft(progression))

    assert mechanics["caster_progression"] == progression
    assert mechanics["spell_slots"] == slot_tables()["spell_slots"][progression]
    assert mechanics["pact_slots"] == []


def test_non_caster_has_no_slots_and_null_progression():
    mechanics = build_mechanics(ENTRY_ID, "class", class_draft("none"))

    assert mechanics["caster_progression"] is None
    assert mechanics["spell_slots"] == []
    assert mechanics["pact_slots"] == []


def test_pact_caster_has_pact_slots_only():
    mechanics = build_mechanics(ENTRY_ID, "class", class_draft("pact"))

    assert mechanics["caster_progression"] == "pact"
    assert mechanics["spell_slots"] == []
    assert mechanics["pact_slots"] == slot_tables()["pact_slots"]["pact"]


def test_unknown_caster_progression_is_refused():
    with pytest.raises(ValueError, match="artificer"):
        build_mechanics(ENTRY_ID, "class", class_draft("artificer"))


def test_name_en_falls_back_to_uk():
    for name_en in (None, "", "   "):
        draft = replace(fixture("class"), name_en=name_en)

        assert build_compendium(ENTRY_ID, "class", draft)["name_en"] == "Вартовий бурі"
        assert build_mechanics(ENTRY_ID, "class", draft)["name_en"] == "Вартовий бурі"

    assert build_compendium(ENTRY_ID, "class", fixture("class"))["name_en"] == "Storm Warden"


def test_compendium_id_and_constants():
    record = build_compendium(ENTRY_ID, "spell", fixture("spell"))

    assert record["id"] == f"homebrew/spell/{ENTRY_ID}"
    assert record["schema"] == "compendium-entry/1"
    assert record["source_id"] == "homebrew"
    assert record["category"] == "spell"
    assert record["edition"] == "2014"
    assert record["license"] == "homebrew"
    assert record["status"] == "verified"
    assert record["url"] == f"https://homebrew.voronin.app/e/{ENTRY_ID}"
    assert record["page"] is None
    assert record["name_uk"] == "Іскристий ланцюг"
    assert record["text_en"] == record["text_uk"] == fixture("spell").text_uk
    assert record["data"] == fixture("spell").data
    assert list(record) == [
        "id",
        "schema",
        "source_id",
        "category",
        "name_en",
        "name_uk",
        "edition",
        "license",
        "url",
        "page",
        "text_en",
        "text_uk",
        "data",
        "status",
        "fetched_at",
        "notes",
    ]


def test_mechanics_constants():
    record = build_mechanics(ENTRY_ID, "background", fixture("background"))

    assert record["source_id"] == "homebrew"
    assert record["edition"] == "classic"
    assert record["srd"] is False
    assert record["basic_rules"] is False
    assert record["name_en"] == "Night Ferryman"
    assert record["feature"] == "Тиха переправа"


def test_feature_text_and_uses():
    draft = replace(
        fixture("class"),
        text_uk="Текст автора.",
        features=(
            Feature(name="Друге", level=5, text_uk="Пізніше вміння.", uses=None),
            Feature(name="Перше", level=1, text_uk="Раннє вміння.", uses=Uses(count=2, per="long")),
        ),
    )

    record = build_compendium(ENTRY_ID, "class", draft)
    mechanics = build_mechanics(ENTRY_ID, "class", draft)

    assert record["text_uk"] == (
        "Текст автора.\n\n### Перше (1-й рівень)\n\nРаннє вміння.\n\n### Друге (5-й рівень)\n\nПізніше вміння."
    )
    assert record["text_uk"].count("### ") == 2
    assert record["data"]["homebrew"] == {
        "format": 2,
        "features": [
            {"name": "Перше", "level": 1, "text": "Раннє вміння.", "uses": 2, "per": "long"},
            {"name": "Друге", "level": 5, "text": "Пізніше вміння."},
        ],
    }
    assert mechanics["features"] == [{"name": "Перше", "level": 1}, {"name": "Друге", "level": 5}]


@pytest.mark.parametrize("category", ["class", "subclass", "species"])
def test_every_feature_has_text_in_record(contract, category):
    features = (
        Feature(name="Без використань", level=2, text_uk="  Текст риси.\n", uses=None),
        Feature(name="Раз на відпочинок", level=1, text_uk="Інший текст.", uses=Uses(count=1, per="short")),
        Feature(name="Від майстерності", level=3, text_uk="", uses=Uses(count="proficiency_bonus", per="long")),
    )
    draft = replace(fixture(category), features=features)

    built = build_records(ENTRY_ID, category, draft, contract)

    assert isinstance(built, tuple), built
    assert built[0]["data"]["homebrew"]["features"] == [
        {"name": "Раз на відпочинок", "level": 1, "text": "Інший текст.", "uses": 1, "per": "short"},
        {"name": "Без використань", "level": 2, "text": "Текст риси."},
        {"name": "Від майстерності", "level": 3, "text": "", "uses": "proficiency_bonus", "per": "long"},
    ]


def test_builder_owns_data_homebrew():
    draft = fixture("species")
    junk = replace(draft, features=(), data={**draft.data, "homebrew": {"features": "junk", "extra": 1}})
    with_uses = replace(junk, features=(Feature(name="Риса", level=1, text_uk="Т.", uses=Uses(count=1, per="short")),))

    assert build_compendium(ENTRY_ID, "species", junk)["data"]["homebrew"] == {"format": 2, "features": []}
    assert build_compendium(ENTRY_ID, "species", with_uses)["data"]["homebrew"] == {
        "format": 2,
        "features": [{"name": "Риса", "level": 1, "text": "Т.", "uses": 1, "per": "short"}],
    }


@pytest.mark.parametrize("category", ["class", "subclass", "species"])
def test_record_format_marker_2(contract, category):
    built = build_records(ENTRY_ID, category, replace(fixture(category), features=()), contract)

    assert isinstance(built, tuple), built
    assert FORMAT == 2
    assert built[0]["data"]["homebrew"] == {"format": 2, "features": []}
    assert list(built[0]["data"])[-1] == "homebrew"
    assert record_format(built[0]) == 2


def test_record_format_1_of_older_and_other_records():
    records = json.loads((repo_contract_dir() / "fixtures" / "homebrew" / "records.json").read_text(encoding="utf-8"))
    older_class, spell = records

    assert record_format(older_class) == 1
    assert record_format(spell) == 1
    assert record_format(build_compendium(ENTRY_ID, "spell", fixture("spell"))) == 1
    assert record_format({"data": {"homebrew": {"format": True, "features": []}}}) == 1
    assert record_format({"data": None}) == 1


#: `content_hash` of the fixtures' records as wave 1's builder made them: the categories without features build byte
#: for byte the same, so no wave-1 entry gets a new version and no stored draft hash stops matching.
WAVE_1_HASHES = {
    "spell": "aeda409d9da4f00690f16b4e8c5526a3d42e963b204be045cc8120d8150156e6",
    "feat": "2a6dee484b9b183403cd7a9c95fb9b555eba78c71302849c93cefd6b792ec2cc",
    "optionalfeature": "db991b10ae057b0a8e1541aafe4a2b9eb15706b181ab2b7a650eb72538093f7f",
    "item": "43100e75a2567c24b0115f621f3711a3e55b473eba23e5dd3871fb47d2873faa",
    "background": "ae9c8ebcc231fd5754c14350b96b796f9821a540d1238cdc29c40f5c0eb12b8d",
}


@pytest.mark.parametrize("category", sorted(WAVE_1_HASHES))
def test_wave_1_categories_build_byte_identical(contract, category):
    built = build_records(ENTRY_ID, category, fixture(category), contract)

    assert isinstance(built, tuple), built
    assert "homebrew" not in built[0]["data"]
    assert content_hash(*built) == WAVE_1_HASHES[category]


def test_a_background_with_a_null_feature_builds_and_passes_the_contract(contract):
    raw = json.loads((FIXTURES / "background.json").read_text(encoding="utf-8"))
    raw["data"]["feature"] = None
    raw["mechanics"]["feature"] = None

    built = build_records(ENTRY_ID, "background", Draft.from_json(raw), contract)

    assert isinstance(built, tuple), built
    assert built[0]["data"]["feature"] is None
    assert built[1]["feature"] is None
    assert contract.problems("background", *built) == []


def test_old_drafts_with_uses_count_per_still_build(contract):
    raw = json.loads((FIXTURES / "subclass.json").read_text(encoding="utf-8"))
    assert raw["features"][0]["uses"] == {"count": 3, "per": "long"}  # as wave 1's editor saved it

    built = build_records(ENTRY_ID, "subclass", Draft.from_json(raw), contract)

    assert isinstance(built, tuple), built
    assert built[0]["data"]["homebrew"]["features"][0] == {
        "name": "Стіна щитів",
        "level": 3,
        "text": "Реакцією ви даєте союзнику поруч +2 до КЗ проти однієї атаки.",
        "uses": 3,
        "per": "long",
    }


@pytest.mark.parametrize("scaling", USES_SCALING)
def test_uses_scaling_enum_round_trips(scaling):
    raw = {"name": "Риса", "level": 2, "text_uk": "Т.", "uses": {"count": scaling, "per": "long"}}

    feature = Feature.from_json(raw)

    assert feature.uses == Uses(count=scaling, per="long")
    assert feature.to_json() == raw
    assert feature.uses.to_json() == {"count": scaling, "per": "long"}
    assert feature.uses.to_record() == {"uses": scaling, "per": "long"}
    assert Uses(count=2, per="short").to_record() == {"uses": 2, "per": "short"}


@pytest.mark.parametrize("count", ["wisdom_mod", "PROFICIENCY_BONUS", "level", "", "2", 0, -1, True, 1.5, None])
def test_uses_unknown_scaling_refused(count):
    raw = {"name_uk": "Н", "features": [{"name": "В", "level": 1, "uses": {"count": count, "per": "long"}}]}
    with pytest.raises(ValueError, match=r"uses\.count"):
        Uses(count=count, per="long")
    with pytest.raises(ValueError, match=r"uses\.count"):
        Draft.from_json(raw)


# --- subclass spells -------------------------------------------------------------

BLESS = {"name_en": "Bless"}


def subclass(**data) -> Draft:
    draft = fixture("subclass")
    return replace(draft, data={**draft.data, **data})


def spells(by_level: dict, mode: str = "prepared") -> dict:
    return {"mode": mode, "by_level": by_level}


def problem_paths(built) -> list[str]:
    assert isinstance(built, list), built
    return [problem.path for problem in built]


def test_subclass_spells_go_to_the_record(contract):
    by_level = {"5": [BLESS], "1": [{"homebrew": "hb-abcdefgh23"}]}
    draft = subclass(subclass_spells={"by_level": by_level, "mode": "expanded"})

    built = build_records(ENTRY_ID, "subclass", draft, contract)

    assert isinstance(built, tuple), built
    data = built[0]["data"]
    assert list(data) == ["class", "level", "subclass_spells", "homebrew"]
    assert data["subclass_spells"] == spells({"1": [{"homebrew": "hb-abcdefgh23"}], "5": [BLESS]}, "expanded")
    assert list(data["subclass_spells"]) == ["mode", "by_level"]
    assert list(data["subclass_spells"]["by_level"]) == ["1", "5"]


def test_subclass_spells_name_en_must_be_dnd_spell(contract):
    draft = subclass(subclass_spells=spells({"1": [BLESS, {"name_en": "Ember Thread"}], "3": [{"name_en": "bless"}]}))

    built = build_records(ENTRY_ID, "subclass", draft, contract)

    assert problem_paths(built) == ["data.subclass_spells.by_level.1", "data.subclass_spells.by_level.3"]
    assert "Ember Thread" in built[0].message_uk


@pytest.mark.parametrize(
    ("value", "path"),
    [
        (spells({"1": [BLESS]}, mode="known"), "data.subclass_spells.mode"),
        ({"mode": "prepared"}, "data.subclass_spells"),
        ({**spells({"1": [BLESS]}), "extra": 1}, "data.subclass_spells"),
        ([BLESS], "data.subclass_spells"),
        (spells([BLESS]), "data.subclass_spells.by_level"),
        (spells({}), "data.subclass_spells.by_level"),
        (spells({"0": [BLESS]}), "data.subclass_spells.by_level.0"),
        (spells({"21": [BLESS]}), "data.subclass_spells.by_level.21"),
        (spells({"01": [BLESS]}), "data.subclass_spells.by_level.01"),
        (spells({"1": []}), "data.subclass_spells.by_level.1"),
        (spells({"1": BLESS}), "data.subclass_spells.by_level.1"),
        (spells({"1": [{"name_en": "Bless", "homebrew": "hb-abcdefgh23"}]}), "data.subclass_spells.by_level.1"),
        (spells({"1": [{}]}), "data.subclass_spells.by_level.1"),
        (spells({"1": ["Bless"]}), "data.subclass_spells.by_level.1"),
        (spells({"1": [{"homebrew": "hb-short"}]}), "data.subclass_spells.by_level.1"),
        (spells({"1": [{"homebrew": "homebrew/spell/hb-abcdefgh23"}]}), "data.subclass_spells.by_level.1"),
        (spells({"1": [{"name_en": 5}]}), "data.subclass_spells.by_level.1"),
    ],
)
def test_subclass_spells_problems(value, path):
    problems = subclass_spells_problems(value)

    assert [problem.path for problem in problems] == [path], problems
    assert all(CYRILLIC.search(problem.message_uk) for problem in problems)


def test_subclass_spells_problems_none_for_good_spells():
    assert subclass_spells_problems(spells({"1": [BLESS], "20": [{"homebrew": "hb-abcdefgh23"}]})) == []


def test_subclass_spells_only_in_a_subclass(contract):
    draft = fixture("species")
    draft = replace(draft, data={**draft.data, "subclass_spells": spells({"1": [BLESS]})})

    assert problem_paths(build_records(ENTRY_ID, "species", draft, contract)) == ["data.subclass_spells"]


@pytest.mark.parametrize("parent", ["fighter", "artificer", "homebrew/class/hb-abcdefgh23"])
def test_subclass_of_a_dnd_or_homebrew_class_builds(contract, parent):
    assert isinstance(build_records(ENTRY_ID, "subclass", subclass(**{"class": parent}), contract), tuple)


@pytest.mark.parametrize("parent", ["Fighter", "marshal", "homebrew/species/hb-abcdefgh23", "homebrew/class/hb-x"])
def test_subclass_of_an_unknown_class_refused(contract, parent):
    built = build_records(ENTRY_ID, "subclass", subclass(**{"class": parent}), contract)

    assert problem_paths(built) == ["data.class"]
    assert parent in built[0].message_uk


def test_normalize_data_orders_keys_homebrew_last():
    data = {"homebrew": {}, "zzz": 1, "b": 2, "a": 3}

    assert list(normalize_data(data, ("a", "b", "c"))) == ["a", "b", "zzz", "homebrew"]
    assert data["a"] == 3


def test_normalize_data_puts_the_effects_keys_after_the_categorys():
    data = {"effects": {}, "homebrew": {}, "zzz": 1, "magic_bonus": 1, "b": 2, "item_base": {}, "a": 3}

    assert list(normalize_data(data, ("a", "b"))) == [
        "a",
        "b",
        "item_base",
        "magic_bonus",
        "effects",
        "zzz",
        "homebrew",
    ]


def test_effects_build_in_the_contracts_order_however_the_draft_was_stored(contract):
    effects = {
        "grants": [{"value": 1, "type": "bonus", "target": "saving_throws", "id": "saves"}],
        "coverage": "full",
        "format": 1,
    }
    draft = fixture("item")
    draft = replace(draft, data={"effects": effects, "item_base": {"key": "plate", "kind": "armor"}, **draft.data})

    compendium, _ = build_records(ENTRY_ID, "item", draft, contract)

    data = compendium["data"]
    assert list(data)[-2:] == ["item_base", "effects"]
    assert list(data["effects"]) == ["format", "grants", "coverage"]
    assert list(data["effects"]["grants"][0]) == ["id", "type", "target", "value"]
    assert list(data["item_base"]) == ["kind", "key"]


def test_subclass_features_go_to_text_without_mechanics():
    record = build_compendium(ENTRY_ID, "subclass", fixture("subclass"))

    assert "### Стіна щитів (3-й рівень)" in record["text_uk"]
    assert "### Таран (7-й рівень)" in record["text_uk"]
    assert record["data"]["class"] == "fighter"
    assert record["data"]["homebrew"]["features"] == [
        {
            "name": "Стіна щитів",
            "level": 3,
            "text": "Реакцією ви даєте союзнику поруч +2 до КЗ проти однієї атаки.",
            "uses": 3,
            "per": "long",
        },
        {"name": "Таран", "level": 7, "text": "Після ривка ви можете штовхнути щитом істоту на 3 метри."},
    ]
    assert build_mechanics(ENTRY_ID, "subclass", fixture("subclass")) is None


@pytest.mark.parametrize("category", ["subclass", "feat", "optionalfeature", "spell", "item"])
def test_categories_without_mechanics(category):
    assert build_mechanics(ENTRY_ID, category, fixture(category)) is None


def test_subspecies_has_mechanics():
    draft = fixture("species")
    draft = replace(
        draft,
        name_en="Deep Frostborn",
        data={**draft.data, "subrace_of": "halfling"},
        mechanics={**draft.mechanics, "subrace_of": "halfling"},
    )

    mechanics = build_mechanics(ENTRY_ID, "species", draft)

    assert mechanics["subrace_of"] == "halfling"
    assert mechanics["name_en"] == "Deep Frostborn"


def test_species_own_bonuses_follow_its_fixed_ones():
    draft = fixture("species")
    draft = replace(draft, mechanics={**draft.mechanics, "own_ability_fixed": {"str": 9}})

    mechanics = build_mechanics(ENTRY_ID, "species", draft)

    keys = list(mechanics)
    assert keys[keys.index("ability_fixed") + 1] == "own_ability_fixed"
    assert mechanics["own_ability_fixed"] == mechanics["ability_fixed"] == {"con": 2, "wis": 1}
    assert mechanics["own_ability_fixed"] is not mechanics["ability_fixed"]


def test_monster_refused():
    with pytest.raises(ValueError, match="monster"):
        build_compendium(ENTRY_ID, "monster", fixture("feat"))
    with pytest.raises(ValueError, match="monster"):
        build_mechanics(ENTRY_ID, "monster", fixture("feat"))


@pytest.mark.parametrize("entry_id", ["hb-short", "hb-ABCDEFGH23", "hb-abcdefgh01", "xx-abcdefgh23"])
def test_bad_entry_id_refused(entry_id):
    with pytest.raises(ValueError, match="id"):
        build_compendium(entry_id, "feat", fixture("feat"))


def test_features_only_for_class_subclass_species():
    draft = replace(fixture("feat"), features=(Feature(name="Х", level=1, text_uk="", uses=None),))

    with pytest.raises(ValueError, match="вмінь"):
        build_compendium(ENTRY_ID, "feat", draft)


def test_build_does_not_share_state_with_the_draft():
    draft = fixture("class")
    record = build_compendium(ENTRY_ID, "class", draft)
    mechanics = build_mechanics(ENTRY_ID, "class", draft)
    record["data"]["x"] = 1
    mechanics["starting_equipment"].clear()
    mechanics["spell_slots"][1][0] = 99

    assert "x" not in draft.data
    assert draft.mechanics["starting_equipment"]
    assert slot_tables()["spell_slots"]["1/2"][1][0] == 2


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ({"text_uk": ""}, "name_uk"),
        ({"name_uk": 5}, "name_uk"),
        ({"name_uk": "Н", "data": []}, "data"),
        ({"name_uk": "Н", "mechanics": []}, "mechanics"),
        ({"name_uk": "Н", "features": [{"name": "В", "level": 0, "text_uk": ""}]}, "рівень"),
        ({"name_uk": "Н", "features": [{"name": "В", "level": True, "text_uk": ""}]}, "рівень"),
        ({"name_uk": "Н", "features": [{"name": "В", "level": 1, "uses": {"count": 0, "per": "long"}}]}, "count"),
        ({"name_uk": "Н", "features": [{"name": "В", "level": 1, "uses": {"count": 1, "per": "day"}}]}, "per"),
    ],
)
def test_malformed_draft_refused(raw, message):
    with pytest.raises(ValueError, match=message):
        Draft.from_json(raw)


def test_draft_defaults():
    draft = Draft.from_json({"name_uk": "Назва"})

    assert draft == Draft(name_uk="Назва", name_en=None, text_uk="", data={}, mechanics=None, features=())
