import json
from dataclasses import replace
from pathlib import Path

import pytest

from homebrew.authoring.domain.build import (
    CATEGORIES,
    build_compendium,
    build_mechanics,
    normalize_data,
    slot_tables,
)
from homebrew.authoring.domain.draft import Draft, Feature, Uses

FIXTURES = Path(__file__).parent / "fixtures"
ENTRY_ID = "hb-abcdefgh23"
ZEROS = [0] * 9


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
    assert record["data"]["homebrew"]["features"] == [
        {"name": "Перше", "level": 1, "uses": {"count": 2, "per": "long"}},
    ]
    assert mechanics["features"] == [{"name": "Перше", "level": 1}, {"name": "Друге", "level": 5}]


def test_no_homebrew_data_without_uses():
    draft = replace(fixture("species"), features=(Feature(name="Риса", level=1, text_uk="Текст.", uses=None),))

    assert "homebrew" not in build_compendium(ENTRY_ID, "species", draft)["data"]


def test_builder_owns_data_homebrew():
    draft = fixture("species")
    junk = replace(draft, features=(), data={**draft.data, "homebrew": {"features": "junk", "extra": 1}})
    with_uses = replace(junk, features=(Feature(name="Риса", level=1, text_uk="Т.", uses=Uses(count=1, per="short")),))

    assert "homebrew" not in build_compendium(ENTRY_ID, "species", junk)["data"]
    assert build_compendium(ENTRY_ID, "species", with_uses)["data"]["homebrew"] == {
        "features": [{"name": "Риса", "level": 1, "uses": {"count": 1, "per": "short"}}]
    }


def test_normalize_data_orders_keys_homebrew_last():
    data = {"homebrew": {}, "zzz": 1, "b": 2, "a": 3}

    assert list(normalize_data(data, ("a", "b", "c"))) == ["a", "b", "zzz", "homebrew"]
    assert data["a"] == 3


def test_subclass_features_go_to_text_without_mechanics():
    record = build_compendium(ENTRY_ID, "subclass", fixture("subclass"))

    assert "### Стіна щитів (3-й рівень)" in record["text_uk"]
    assert "### Таран (7-й рівень)" in record["text_uk"]
    assert record["data"]["class"] == "fighter"
    assert record["data"]["homebrew"]["features"] == [
        {"name": "Стіна щитів", "level": 3, "uses": {"count": 3, "per": "long"}},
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
        data={**draft.data, "subrace_of": "Frostborn"},
        mechanics={**draft.mechanics, "subrace_of": "frostborn"},
    )

    mechanics = build_mechanics(ENTRY_ID, "species", draft)

    assert mechanics["subrace_of"] == "frostborn"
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
