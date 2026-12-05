"""`tools.open5e.map` on records recorded from the Open5e API (`fixtures/open5e/`); no test reaches the network."""

import copy
import json
import re
from collections import Counter
from pathlib import Path

import pytest

from homebrew.authoring.domain.build import PARENT_UNAVAILABLE, build_records
from homebrew.authoring.domain.dnd_reference import dnd_class
from homebrew.authoring.domain.entry import source_entry_id
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.imports.open5e import parse_record
from tools.open5e.backgrounds import BACKGROUND_FIXES, Choice, read_benefits
from tools.open5e.common import (
    AUTHORS,
    DND_NAMES,
    HELD_OUT,
    INCLUDED,
    KIND_BY_ENDPOINT,
    NO_NOTICE,
    OUT_DIR,
    V1_DOCUMENTS,
    V1_SPELLS,
    write_json,
)
from tools.open5e.map import (
    A5E_RENAMED_SUFFIX,
    OWN_LANGUAGE_WORDS,
    SpellBook,
    Unmappable,
    V1BookMismatch,
    check_record,
    header_paragraph,
    load_a5e_spells,
    load_documents,
    map_background,
    map_class,
    map_feat,
    map_item,
    map_species,
    map_spell,
    map_subclass,
    normalise_prerequisite,
    read_species,
    read_uses,
    run_map,
    source_of,
    v1_classes,
    with_pdf_fill,
)
from tools.open5e.map import CLASSES as V2_SPELL_CLASSES

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "open5e"
CONTRACT = JsonFormatContract.load(repo_contract_dir())


def recorded(endpoint: str) -> dict[str, dict]:
    records = json.loads((FIXTURES / f"{endpoint}.json").read_text(encoding="utf-8"))
    return {record["key"]: record for record in records}


SPELLS, ITEMS, FEATS = recorded("spells"), recorded("magicitems"), recorded("feats")


def spell(key: str, **changes) -> dict:
    return {**copy.deepcopy(SPELLS[key]), **changes}


def variant(record: dict, key: str, document: str, **changes) -> dict:
    """A copy of a recorded record under another key and document (for cases the data has no example of)."""
    return {**copy.deepcopy(record), "key": key, "document": {**record["document"], "key": document}, **changes}


def documents() -> dict:
    """The recorded documents, with A5E's Dungeon Delver's Guide and Gate Pass Gazette as copies of its Adventurer's
    Guide (same publisher, licenses and system; the backgrounds fixture has records of both)."""
    found = json.loads((FIXTURES / "documents.json").read_text(encoding="utf-8"))
    for key, title in (("a5e-ddg", "Dungeon Delver's Guide"), ("a5e-gpg", "Gate Pass Gazette")):
        found[key] = {**found["a5e-ag"], "name": title, "display_name": title}
    return found


def raw_dir(
    tmp_path: Path,
    *,
    spells=None,
    items=None,
    feats=None,
    species=None,
    classes=None,
    backgrounds=None,
    v1_spells=None,
) -> Path:
    """The fetch's layout (`documents.json`, `<endpoint>/<document>.json`, `v1/spells/<document>.json`) made of the
    given records (`v1_spells`: v1's spells by the v2 document they are of)."""
    raw = tmp_path / "raw"
    write_json(raw / "documents.json", documents())
    for document, found in (v1_spells or {}).items():
        write_json(raw / V1_SPELLS / f"{document}.json", {"document": document, "results": found})
    kinds = (
        ("spells", spells),
        ("magicitems", items),
        ("feats", feats),
        ("species", species),
        ("classes", classes),
        ("backgrounds", backgrounds),
    )
    for endpoint, records in kinds:
        by_document: dict[str, list] = {}
        for record in records if records is not None else []:
            by_document.setdefault(record["document"]["key"], []).append(record)
        for document, found in by_document.items():
            write_json(
                raw / endpoint / f"{document}.json", {"document": document, "endpoint": endpoint, "results": found}
            )
    return raw


def run(tmp_path: Path, a5e_spells: dict | None = None, a5e_fill: dict | None = None, **records):
    """The mapper over the given records, with the fixture's dnd-sheet names, `a5e_spells` as the decisions on
    the A5E spells dnd-sheet has a name of (none: every such spell skipped, as before the decisions) and `a5e_fill`
    as what the A5E SRD gives the `a5e-ag` spells (none: they map as Open5e has them)."""
    out = tmp_path / "out"
    decisions, fill = tmp_path / "a5e_spells.json", tmp_path / "a5e_spell_fill.json"
    if a5e_spells is not None:
        write_json(decisions, a5e_spells)
    if a5e_fill is not None:
        write_json(fill, a5e_fill)
    return run_map(raw_dir(tmp_path, **records), out, FIXTURES / "dnd_names.json", decisions, fill), out


def batch(out: Path, relative: str) -> list[dict]:
    return json.loads((out / relative).read_text(encoding="utf-8"))["records"]


# --- spells -------------------------------------------------------------------


def test_spell_maps_level_school_time_range_components_duration_classes_higher_levels():
    draft = map_spell(SPELLS["deepm_abhorrent-apparition"])
    assert draft["name_en"] == draft["name_uk"] == "Abhorrent Apparition"
    assert draft["text_uk"].startswith("You imbue a terrifying visage onto a gourd")
    assert not draft["text_uk"].endswith("\n")
    assert draft["data"] == {
        "level": 4,
        "school": "illusion",
        "ritual": False,
        "concentration": False,
        "casting_time": "1 action",
        "range": "60 feet",
        "components": "M (a gourd with a face carved on it)",
        "duration": "Instantaneous",
        "classes": ["bard", "sorcerer", "wizard"],
        "at_higher_levels": "If you cast this spell using a spell slot of 5th level or higher, the damage "
        "increases by 1d8 for each slot level above 4th.",
    }
    assert draft["mechanics"] is None and draft["features"] == []


def test_spell_concentration_ritual_and_long_casting_time():
    data = map_spell(SPELLS["deepm_avronins-astral-assembly"])["data"]
    assert data["ritual"] is True and data["concentration"] is True
    assert data["duration"] == "Concentration, up to 1 hour"
    assert data["casting_time"] == "10 minutes"
    assert data["components"] == "V, M (a spool of fine copper wire and a gem worth at least 100 gp for each target)"
    assert data["classes"] == ["warlock", "wizard"]
    assert data["at_higher_levels"] is None


def test_spell_reaction_keeps_its_trigger():
    data = map_spell(SPELLS["a5e-ag_arcane-riposte"])["data"]
    assert data["casting_time"] == "1 reaction, which you take when a creature makes a melee attack against you"
    assert data["components"] == "V, S"
    spaced = spell("a5e-ag_arcane-riposte", reaction_condition=" when  you are hit ")
    assert map_spell(spaced)["data"]["casting_time"] == "1 reaction, when you are hit"
    assert data["classes"] is None  # A5E spells list no classes: null, never an empty list


def test_spell_unknown_class_is_dropped():
    record = spell("deepm_blood-armor")
    record["classes"] = [*record["classes"], {"name": "Herald", "key": "a5e-ag_herald"}]
    assert map_spell(record)["data"]["classes"] == ["sorcerer", "warlock", "wizard"]


def v1_spell(name: str, level: int, dnd_class: str, document: str = "a5e", school: str = "Evocation") -> dict:
    """An Open5e v1 spell as fetch keeps it (the fields the mapper reads, and a few it does not)."""
    slug = name.lower().replace(" ", "-")
    return {
        "slug": slug,
        "name": name,
        "level_int": level,
        "school": school,
        "dnd_class": dnd_class,
        "document__slug": document,
    }


def test_v1_classes_are_split_trimmed_their_typos_fixed_and_unknown_words_kept_apart():
    assert v1_classes("Sorceror, Warlock, Wizard") == (["sorcerer", "warlock", "wizard"], [])
    assert v1_classes(" wizard ,Artificer,  CLERIC") == (["artificer", "cleric", "wizard"], [])
    assert v1_classes("Cleric, Anti-Paladin, Anti-Paladin") == (["cleric"], ["Anti-Paladin"])
    # A5E's Herald is the Paladin (owner-side ruling, 2026-12-05)
    assert v1_classes("Cleric, Herald, Herald") == (["cleric", "paladin"], [])
    assert v1_classes("") == ([], [])
    assert v1_classes(", ,") == ([], [])


def test_v2_class_keys_name_dnd_classes_only():
    assert V2_SPELL_CLASSES and all(dnd_class(name) for name in V2_SPELL_CLASSES.values())


def test_spell_without_v2_classes_takes_v1s():
    record = SPELLS["a5e-ag_arcane-riposte"]
    assert map_spell(record, "Bard, Sorceror, Herald")["data"]["classes"] == ["bard", "paladin", "sorcerer"]
    assert map_spell(record, "Anti-Paladin")["data"]["classes"] is None  # no class dnd-sheet has: null, not []
    assert map_spell(record, "")["data"]["classes"] is None


def test_spell_with_v2_classes_keeps_them_whatever_v1_says():
    assert map_spell(SPELLS["deepm_blood-armor"], "Druid")["data"]["classes"] == ["sorcerer", "warlock", "wizard"]


def test_spell_with_v2_classes_gets_paladin_from_v1_and_nothing_else():
    record = SPELLS["deepm_blood-armor"]  # v2: sorcerer, warlock, wizard
    assert map_spell(record, "Paladin, Sorcerer, Warlock, Wizard")["data"]["classes"] == [
        "paladin",
        "sorcerer",
        "warlock",
        "wizard",
    ]
    assert map_spell(record, "Paladin")["data"]["classes"] == ["paladin", "sorcerer", "warlock", "wizard"]
    assert map_spell(record, "Herald")["data"]["classes"] == ["paladin", "sorcerer", "warlock", "wizard"]
    for other in ("Druid", "Anti-Paladin", "Ranger, Sorcerer", ""):  # any other difference stays v2's
        assert map_spell(record, other)["data"]["classes"] == ["sorcerer", "warlock", "wizard"]
    assert map_spell(record, None)["data"]["classes"] == ["sorcerer", "warlock", "wizard"]


def test_v2_classes_naming_no_dnd_class_count_as_none_and_v1_gives_them_in_full(tmp_path: Path):
    blood = SPELLS["deepm_blood-armor"]
    odd = variant(blood, "deepm_odd", "deepm", name="Odd", classes=[{"name": "Herald", "key": "a5e-ag_herald"}])
    lost = variant(blood, "deepm_lost", "deepm", name="Lost", classes=[{"name": "Herald", "key": "a5e-ag_herald"}])
    assert map_spell(odd, "Paladin, Ranger")["data"]["classes"] == ["paladin", "ranger"]
    level, school = blood["level"], str(blood["school"]["key"]).capitalize()
    fillers = [variant(blood, f"deepm_filler-{n}", "deepm", name=f"Filler {n}") for n in range(20)]
    v1 = {
        "deepm": [
            v1_spell("Odd", level, "Paladin, Ranger, Anti-Paladin", "dmag", school),
            *(v1_spell(f"Filler {n}", level, "Wizard", "dmag", school) for n in range(20)),
        ]
    }
    outcomes, _ = run(tmp_path, spells=[odd, lost, *fillers], v1_spells=v1)
    by_key = {o.key: o for o in outcomes}
    assert by_key["deepm_odd"].record["draft"]["data"]["classes"] == ["paladin", "ranger"]
    assert by_key["deepm_odd"].classes_from == "v1"
    assert by_key["deepm_odd"].unknown_classes == ("Anti-Paladin",)
    assert by_key["deepm_lost"].record["draft"]["data"]["classes"] is None
    assert by_key["deepm_lost"].classes_from == ""  # as an empty list: no v1 spell, a remark
    assert "no Open5e v1 spell" in by_key["deepm_lost"].remark


def test_v2_listed_spell_whose_name_two_v1_spells_share_gets_no_paladin_and_no_remark(tmp_path: Path):
    blood = SPELLS["deepm_blood-armor"]
    level, school = blood["level"], str(blood["school"]["key"]).capitalize()
    fillers = [variant(blood, f"deepm_filler-{n}", "deepm", name=f"Filler {n}") for n in range(20)]
    v1 = {
        "deepm": [
            v1_spell("Blood Armor", level, "Paladin, Wizard", "dmag", school),
            v1_spell("Blood  Armor", level, "Paladin", "dmag", school),
            *(v1_spell(f"Filler {n}", level, "Wizard", "dmag", school) for n in range(20)),
        ]
    }
    outcomes, _ = run(tmp_path, spells=[blood, *fillers], v1_spells=v1)
    by_key = {o.key: o for o in outcomes}
    assert by_key["deepm_blood-armor"].record["draft"]["data"]["classes"] == ["sorcerer", "warlock", "wizard"]
    assert by_key["deepm_blood-armor"].remark == ""
    assert by_key["deepm_blood-armor"].classes_from == "v2"


def test_run_adds_paladin_from_the_same_spell_of_the_same_book_only(tmp_path: Path):
    blood = SPELLS["deepm_blood-armor"]  # level and school as in the recorded record; v2 has classes
    level, school = blood["level"], str(blood["school"]["key"]).capitalize()
    fillers = [variant(blood, f"deepm_filler-{n}", "deepm", name=f"Filler {n}") for n in range(20)]
    other_level = variant(blood, "deepm_other-level", "deepm", name="Other Level")
    other_school = variant(blood, "deepm_other-school", "deepm", name="Other School")
    absent = variant(blood, "deepm_absent", "deepm", name="Absent")
    ranger = variant(blood, "deepm_ranger-too", "deepm", name="Ranger Too")
    v1 = {
        "deepm": [
            v1_spell("Blood Armor", level, "Paladin, Sorcerer, Warlock, Wizard", "dmag", school),
            *(v1_spell(f"Filler {n}", level, "Wizard", "dmag", school) for n in range(20)),
            v1_spell("Other Level", level + 1, "Paladin", "dmag", school),
            v1_spell(
                "Other School", level, "Paladin", "dmag", "Abjuration" if school != "Abjuration" else "Evocation"
            ),
            v1_spell("Ranger Too", level, "Paladin, Ranger, Herald, Sorcerer", "dmag", school),
        ]
    }
    outcomes, out = run(tmp_path, spells=[blood, *fillers, other_level, other_school, absent, ranger], v1_spells=v1)
    by_key = {o.key: o for o in outcomes}
    classes = {key: o.record["draft"]["data"]["classes"] for key, o in by_key.items()}
    assert classes["deepm_blood-armor"] == ["paladin", "sorcerer", "warlock", "wizard"]
    assert classes["deepm_ranger-too"] == ["paladin", "sorcerer", "warlock", "wizard"]  # not ranger
    for key in ("deepm_other-level", "deepm_other-school", "deepm_absent", "deepm_filler-0"):
        assert classes[key] == ["sorcerer", "warlock", "wizard"]  # no match: v2's own
    assert {o.remark for o in outcomes} == {""}  # a spell with v2 classes gets no remark, matched or not
    assert by_key["deepm_blood-armor"].classes_from == "v2+v1 paladin"
    assert by_key["deepm_filler-0"].classes_from == "v2"
    assert by_key["deepm_ranger-too"].unknown_classes == ()  # v1's Herald is not looked at here
    report = (out / "report.md").read_text(encoding="utf-8")
    section = report.split("## Spell classes from Open5e v1", 1)[1].split("\n## ", 1)[0]
    assert "| deepm | 25 | 23 | 2 | 0 | 0 | 0 |" in section
    assert "(not taken: 0)" in section


def test_run_takes_v1_classes_of_the_same_spell_of_the_same_book_only(tmp_path: Path):
    riposte = SPELLS["a5e-ag_arcane-riposte"]  # level 1, evocation
    chute = variant(riposte, "toh_ambush-chute", "toh", name="Ambush Chute")
    # deepm: 20 spells v1 has alike, so the book is v1's (21 of 23 by name and level: at least 90%), and three
    # it does not match.
    fillers = [variant(riposte, f"deepm_filler-{n}", "deepm", name=f"Filler {n}") for n in range(20)]
    lower = variant(riposte, "deepm_lower-spell", "deepm", name="Lower Spell")
    abjured = variant(riposte, "deepm_abjured", "deepm", name="Abjured")
    missing = variant(riposte, "deepm_missing", "deepm", name="Missing")
    v1 = {
        "a5e-ag": [v1_spell("Arcane Riposte", 1, "Bard, Herald, Sorceror"), v1_spell("Other", 1, "Druid")],
        "deepm": [
            *(v1_spell(f"Filler {n}", 1, "Wizard", "dmag", "evocation") for n in range(20)),
            # The same name in another book's v1 list is not this spell: Ambush Chute stays without classes.
            v1_spell("Ambush Chute", 1, "Wizard", "dmag"),
            v1_spell("Lower Spell", 2, "Wizard", "dmag"),
            v1_spell("Abjured", 1, "Wizard", "dmag", "abjuration"),
        ],
    }
    spells = [riposte, chute, *fillers, lower, abjured, missing]
    outcomes, out = run(tmp_path, spells=spells, v1_spells=v1)
    by_key = {outcome.key: outcome for outcome in outcomes}
    assert all(outcome.status == "mapped" for outcome in outcomes)
    classes = {key: o.record["draft"]["data"]["classes"] for key, o in by_key.items() if o.record is not None}
    assert classes == {
        "a5e-ag_arcane-riposte": ["bard", "paladin", "sorcerer"],  # v1's Herald is the Paladin
        "toh_ambush-chute": None,
        **{f"deepm_filler-{n}": ["wizard"] for n in range(20)},
        "deepm_lower-spell": None,
        "deepm_abjured": None,
        "deepm_missing": None,
    }
    assert "level 2" in by_key["deepm_lower-spell"].remark  # same name, another level: not the same spell
    assert "abjuration" in by_key["deepm_abjured"].remark  # same name and level, another school: not either
    assert "no Open5e v1 spell" in by_key["deepm_missing"].remark  # v1 lost or renamed it: shown, not silent
    assert by_key["toh_ambush-chute"].remark == ""  # no v1 list for the book at all: nothing to say
    report = (out / "report.md").read_text(encoding="utf-8")
    section = report.split("## Spell classes from Open5e v1", 1)[1].split("\n## ", 1)[0]
    assert "| a5e-ag | 1 | 0 | 0 | 1 | 0 | 0 |" in section
    assert "| toh | 1 | 0 | 0 | 0 | 0 | 1 |" in section
    assert "| deepm | 23 | 0 | 0 | 20 | 0 | 3 |" in section
    assert "(not taken: 0)" in section  # Herald is the Paladin: no class word left out
    assert "## Imported with a remark (3)" in report  # the three deepm spells v1 does not match, counted


def test_a_v1_book_that_is_not_the_v2_book_is_an_error(tmp_path: Path):
    riposte = SPELLS["a5e-ag_arcane-riposte"]
    spells = [riposte, *(variant(riposte, f"a5e-ag_s-{n}", "a5e-ag", name=f"S {n}") for n in range(9))]
    # 9 of v2's 10 by name and level (90%): the same book; 8 of 10: not.
    same = [v1_spell("Arcane Riposte", 1, "Bard"), *(v1_spell(f"S {n}", 1, "Bard") for n in range(8))]
    run(tmp_path / "same", spells=spells, v1_spells={"a5e-ag": same})
    other = [v1_spell("Arcane Riposte", 1, "Bard"), *(v1_spell(f"S {n}", 1, "Bard") for n in range(7))]
    with pytest.raises(V1BookMismatch, match="a5e-ag: 8 of 10"):
        run(tmp_path / "other", spells=spells, v1_spells={"a5e-ag": other})


def test_run_without_v1_spells_keeps_v2_classes_only(tmp_path: Path):
    outcomes, _ = run(tmp_path, spells=[SPELLS["a5e-ag_arcane-riposte"], SPELLS["deepm_blood-armor"]])
    classes = {o.key: o.record["draft"]["data"]["classes"] for o in outcomes if o.record is not None}
    assert classes == {"a5e-ag_arcane-riposte": None, "deepm_blood-armor": ["sorcerer", "warlock", "wizard"]}


def test_spell_material_text_without_the_material_flag_is_kept():
    assert map_spell(SPELLS["deepm_blood-armor"])["data"]["components"] == (
        "V, S, M (you must have just struck a foe with a melee weapon)"
    )


@pytest.mark.parametrize(
    ("material", "cost", "consumed", "components"),
    [
        ("a ruby", "50.00", True, "M (a ruby worth at least 50 gp, which the spell consumes)"),
        ("a ruby", None, True, "M (a ruby, which the spell consumes)"),
        ("a ruby worth 50 gp", "50.00", False, "M (a ruby worth 50 gp)"),  # the book says it already
        ("treasure, which is not consumed", None, True, "M (treasure, which is not consumed)"),
        ("a pinch of dust", "0.00", False, "M (a pinch of dust)"),
    ],
)
def test_material_cost_and_consumption_go_into_the_components(material, cost, consumed, components):
    record = spell("kp_ambush", material_specified=material, material_cost=cost, material_consumed=consumed)
    assert map_spell(record)["data"]["components"] == "S, " + components


def test_spell_material_without_text_and_any_range():
    data = map_spell(SPELLS["kp_ambush"])["data"]
    assert data["components"] == "S, M"
    assert data["duration"] == "Concentration, up to 1 hour"
    assert map_spell(SPELLS["spells-that-dont-suck_mind-link"])["data"]["range"] == "Unlimited"


def test_spell_casting_options_fill_higher_levels_only_when_the_book_text_is_missing():
    record = SPELLS["spells-that-dont-suck_adaptation"]
    assert map_spell(record)["data"]["at_higher_levels"] == record["higher_level"]
    without = spell("spells-that-dont-suck_adaptation", higher_level="")
    lines = map_spell(without)["data"]["at_higher_levels"].split("\n")
    assert (
        lines[0]
        == "- **Spell slot level 4:** Natural weapon bonus increases to +2. Target can select 1 additional option."
    )
    assert len(lines) == 6


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"school": {"name": "Chronomancy", "key": "chronomancy"}}, "unknown school 'chronomancy'"),
        ({"school": None}, "no school"),
        ({"level": None}, "level"),
        ({"casting_time": "fortnight"}, "unknown casting time 'fortnight'"),
        ({"name": "  "}, "no name"),
    ],
)
def test_spell_that_cannot_be_mapped_says_why(changes: dict, reason: str):
    with pytest.raises(Unmappable, match=reason):
        map_spell(spell("deepm_abhorrent-apparition", **changes))


# --- magic items --------------------------------------------------------------


def test_weapon_item_maps_type_rarity_attunement_and_weapon_stats():
    draft = map_item(ITEMS["vom_anchor-of-striking"])
    assert draft["name_en"] == "Anchor of Striking"
    assert draft["data"] == {
        "item_type": "weapon",
        "rarity": "rare",
        "magical": True,
        "attunement": True,
        "base_item": "War Pick",
        "group": "martial weapon",
        "cost": None,
        "weight": None,
        "armor_class": None,
        "damage": "1d8 piercing",
        "properties": None,
        "stealth": None,
        "strength": None,
    }


def test_armor_item_maps_armor_stats_onto_flat_fields():
    data = map_item(ITEMS["vom_animated-chain-mail"])["data"]
    assert data["item_type"] == "armor"
    assert data["attunement"] is False
    assert (data["base_item"], data["group"], data["armor_class"]) == ("Chain mail", "heavy armor", "16")
    assert (data["stealth"], data["strength"], data["weight"]) == ("Disadvantage", "Str 13", "55 lb.")


def test_weapon_properties_with_details_and_cost():
    record = copy.deepcopy(ITEMS["vom_anchor-of-striking"])
    record["weapon"]["properties"] = [
        {"property": {"name": "Finesse", "type": None, "desc": "…"}, "detail": None},
        {"property": {"name": "Thrown", "type": None, "desc": "…"}, "detail": "range 20/60"},
    ]
    record["cost"] = "1500.00"
    data = map_item(record)["data"]
    assert data["properties"] == "Finesse, Thrown (range 20/60)"
    assert data["cost"] == "1,500 gp"


@pytest.mark.parametrize(
    ("key", "item_type", "rarity"),
    [
        ("vom_ash-of-the-ebon-birch", "potion", "uncommon"),
        ("vom_adamantine-spearbiter", "shield", "rare"),
        ("vom_accursed-idol", "wondrous item", "uncommon"),
    ],
)
def test_item_types_and_rarities(key: str, item_type: str, rarity: str):
    data = map_item(ITEMS[key])["data"]
    assert (data["item_type"], data["rarity"]) == (item_type, rarity)


def test_very_rare_and_attunement_detail_kept_in_the_text():
    record = copy.deepcopy(ITEMS["vom_accursed-idol"])
    record["rarity"] = {"name": "Very Rare", "key": "very-rare", "rank": 4}
    record["requires_attunement"] = True
    record["attunement_detail"] = "by a warlock"
    draft = map_item(record)
    assert draft["data"]["rarity"] == "very rare"
    assert draft["text_uk"].endswith("\n\n*Requires attunement by a warlock.*")


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"category": {"name": "Vehicle", "key": "vehicle"}}, "unknown item category 'vehicle'"),
        ({"category": None}, "no item category"),
        ({"rarity": {"name": "Mythic", "key": "mythic", "rank": 9}}, "unknown rarity 'mythic'"),
    ],
)
def test_item_that_cannot_be_mapped_says_why(changes: dict, reason: str):
    with pytest.raises(Unmappable, match=reason):
        map_item({**copy.deepcopy(ITEMS["vom_accursed-idol"]), **changes})


# --- feats --------------------------------------------------------------------


def test_feat_maps_prerequisite_and_text_with_benefits():
    draft = map_feat(FEATS["toh_boundless-reserves"])
    assert draft["data"] == {"prerequisite": "Wisdom 13 or higher and the Ki class feature"}
    description, benefits = draft["text_uk"].split("\n\n")  # the benefits are one tight list
    assert description.startswith("You have learned to harness your inner vitality")
    first, second = benefits.split("\n")
    assert first == "- Increase your Wisdom score by 1, to a maximum of 20."
    assert second.startswith("- When you start your turn and have no ki points remaining")


def test_feat_without_description_is_its_benefits():
    text = map_feat(FEATS["a5e-ag_crossbow-expertise"])["text_uk"]
    assert text.startswith("- ") and text.count("\n- ") == 2 and "\n\n" not in text


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("*N/A*", None),
        ("", None),
        ("  Proficiency with a type of vehicle ", "Proficiency with a type of vehicle"),
        (
            "*The Shadow Traveler shadow fey trait or the ability to cast the* misty step *spell*",
            "The Shadow Traveler shadow fey trait or the ability to cast the misty step spell",
        ),
    ],
)
def test_prerequisite_normalised(raw: str, expected: str | None):
    assert normalise_prerequisite(raw) == expected


def test_feat_prerequisites_of_recorded_feats():
    assert map_feat(FEATS["tdcs_rapid-drinker"])["data"]["prerequisite"] is None
    assert map_feat(FEATS["a5e-ag_ace-driver"])["data"]["prerequisite"] == "Proficiency with a type of vehicle"


# --- provenance ---------------------------------------------------------------


def test_source_names_the_document_license_system_and_page(tmp_path: Path):
    documents = load_documents(raw_dir(tmp_path))
    deepm = source_of(KIND_BY_ENDPOINT["spells"], SPELLS["deepm_abhorrent-apparition"], documents["deepm"])
    assert deepm == {
        "document_key": "deepm",
        "document_title": "Deep Magic for 5th Edition",
        "publisher": "Kobold Press",
        "authors": "Dan Dillon, Chris Harris, and Jeff Lee",
        "game_system": "5e-2014",
        "license": "OGL-1.0a",
        "url": "https://open5e.com/spells/deepm_abhorrent-apparition",
    }
    a5e = source_of(KIND_BY_ENDPOINT["feats"], FEATS["a5e-ag_ace-driver"], documents["a5e-ag"])
    assert (a5e["license"], a5e["game_system"], a5e["url"]) == (
        "CC-BY-4.0",  # dual-licensed: CC-BY-4.0 and OGL 1.0a
        "a5e",
        "https://open5e.com/feats/a5e-ag_ace-driver",
    )
    item = source_of(KIND_BY_ENDPOINT["magicitems"], ITEMS["vom_accursed-idol"], documents["vom"])
    assert item["url"] == "https://open5e.com/magic-items/vom_accursed-idol"
    toh = source_of(KIND_BY_ENDPOINT["feats"], FEATS["toh_harrier"], documents["toh"])
    assert toh["authors"] == "Kelly Pawlik, Ben McFarland, and Brian Suskind"  # Open5e's typos fixed


# --- the run: dedupe, report, batches -----------------------------------------


def test_name_dnd_sheet_has_is_skipped_and_reported(tmp_path: Path):
    outcomes, out = run(tmp_path, spells=[SPELLS["a5e-ag_fireball"], SPELLS["kp_ambush"]])
    by_key = {outcome.key: outcome for outcome in outcomes}
    assert by_key["a5e-ag_fireball"].status == "skipped-dnd"
    assert by_key["kp_ambush"].status == "mapped"
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "`a5e-ag_fireball` Fireball" in report
    assert [record["source_key"] for record in batch(out, "spell/kp-001.en.json")] == ["kp_ambush"]
    assert not (out / "spell" / "a5e-ag-001.en.json").exists()


def test_reprint_in_another_document_is_imported_once_from_the_original_book(tmp_path: Path):
    reprint = variant(FEATS["toh_harrier"], "kp_harrier", "kp")
    outcomes, out = run(tmp_path, feats=[reprint, FEATS["toh_harrier"]])
    by_key = {outcome.key: outcome for outcome in outcomes}
    assert by_key["toh_harrier"].status == "mapped"  # `kp` (the compilation) is last, though its key sorts first
    assert by_key["kp_harrier"].status == "skipped-dup"
    assert by_key["kp_harrier"].reason.startswith("a reprint of `toh_harrier` (toh), kept there: texts 100% alike")
    assert "`kp_harrier`" in (out / "report.md").read_text(encoding="utf-8")


def test_same_name_with_different_content_imports_both(tmp_path: Path):
    """Benediction in Deep Magic and in Spells That Don't Suck are two different cantrips."""
    outcomes, out = run(tmp_path, spells=[SPELLS["spells-that-dont-suck_benediction"], SPELLS["deepm_benediction"]])
    by_key = {outcome.key: outcome for outcome in outcomes}
    assert by_key["deepm_benediction"].status == by_key["spells-that-dont-suck_benediction"].status == "mapped"
    assert by_key["spells-that-dont-suck_benediction"].note.startswith(
        "same name, different content: `deepm_benediction` (deepm, level 0 abjuration; texts "
    )
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "## Imported although the name is shared (each keeps its own name) (2)" in report
    assert "- `spells-that-dont-suck_benediction` Benediction: same name, different content" in report


def test_alike_text_with_other_facts_is_no_reprint(tmp_path: Path):
    """A copy of the text at another level is a different spell (the facts check the ratio)."""
    revised = variant(SPELLS["deepm_benediction"], "kp_benediction", "kp", level=1)
    outcomes, _ = run(tmp_path, spells=[SPELLS["deepm_benediction"], revised])
    assert [outcome.status for outcome in outcomes] == ["mapped", "mapped"]
    assert "level 1 abjuration; texts 100% alike" in outcomes[0].note


def test_names_split_or_joined_differently_are_the_same(tmp_path: Path):
    """Open5e's «Eye bite» is the SRD's Eyebite; the same holds between taken documents."""
    eye_bite = variant(SPELLS["kp_ambush"], "kp_eye-bite", "kp", name="Eye bite")
    outcomes, _ = run(tmp_path, spells=[eye_bite])
    assert outcomes[0].status == "skipped-dnd"
    assert outcomes[0].reason == "dnd-sheet has a spell named 'Eyebite'"
    joined = variant(SPELLS["deepm_benediction"], "kp_bene-diction", "kp", name="Bene Diction")
    outcomes, _ = run(tmp_path / "2", spells=[SPELLS["deepm_benediction"], joined])
    assert [outcome.status for outcome in outcomes] == ["mapped", "skipped-dup"]


def test_listed_same_name_items_are_imported_and_reported(tmp_path: Path):
    """vom's Feather Token and Spider Staff are other items than dnd-sheet's of the same name."""
    token = variant(ITEMS["vom_accursed-idol"], "vom_feather-token", "vom", name="Feather Token")
    other = variant(ITEMS["vom_accursed-idol"], "vom_bag", "vom", name="Bag of Holding")
    outcomes, out = run(tmp_path, items=[token, other])
    by_key = {outcome.key: outcome for outcome in outcomes}
    assert by_key["vom_feather-token"].status == "mapped"
    assert by_key["vom_bag"].status == "skipped-dnd"
    report = (out / "report.md").read_text(encoding="utf-8")
    assert (
        "- `vom_feather-token` Feather Token: dnd-sheet has a item named 'Feather Token', but this is another"
        in report
    )
    assert [record["source_key"] for record in batch(out, "item/vom-001.en.json")] == ["vom_feather-token"]


def test_open5e_s_transformation_school_is_transmutation():
    """Open5e's A5E Haste (v1 and v2) is of the school «transformation», which neither 5e nor A5E has."""
    assert map_spell(SPELLS["a5e-ag_haste"])["data"]["school"] == "transmutation"


def test_unmappable_records_go_to_the_report_never_to_a_batch(tmp_path: Path):
    too_high = variant(SPELLS["kp_ambush"], "kp_too-high", "kp", name="Too High", level=12)
    haste = variant(
        SPELLS["a5e-ag_haste"], "a5e-ag_haste", "a5e-ag", school={"name": "Chronomancy", "key": "chronomancy"}
    )
    outcomes, out = run(tmp_path, spells=[haste, too_high, SPELLS["kp_ambush"]])
    by_key = {outcome.key: outcome for outcome in outcomes}
    assert by_key["a5e-ag_haste"].status == "unmappable"
    assert "chronomancy" in by_key["a5e-ag_haste"].reason
    # Mapped, but the real builder and contract refuse it: unmappable too.
    assert by_key["kp_too-high"].status == "unmappable"
    assert "data.level" in by_key["kp_too-high"].reason
    keys = [
        record["source_key"]
        for path in out.rglob("*.en.json")
        for record in json.loads(path.read_text("utf-8"))["records"]
    ]
    assert keys == ["kp_ambush"]
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "`a5e-ag_haste` Haste: unknown school 'chronomancy'" in report
    assert "`kp_too-high`" in report


def test_every_batch_record_is_accepted_by_the_import_command_and_builds(tmp_path: Path):
    _, out = run(tmp_path, spells=list(SPELLS.values()), items=list(ITEMS.values()), feats=list(FEATS.values()))
    files = sorted(out.rglob("*.en.json"))
    assert {path.parent.name for path in files} == {"spell", "item", "feat"}
    for path in files:
        for raw in batch(out, path.relative_to(out).as_posix()):
            record = parse_record(raw)
            built = build_records(source_entry_id(raw["source_key"]), record.category, record.draft, CONTRACT)
            assert isinstance(built, tuple), (raw["source_key"], built)
            assert raw["kind"] == path.parent.name


def test_batches_hold_40_records_sorted_by_key_and_runs_are_stable(tmp_path: Path):
    many = [
        variant(SPELLS["deepm_abhorrent-apparition"], f"deepm_spell-{n:02d}", "deepm", name=f"Spell {n:02d}")
        for n in reversed(range(41))
    ]
    _, out = run(tmp_path, spells=many)
    first = batch(out, "spell/deepm-001.en.json")
    assert [record["source_key"] for record in first] == [f"deepm_spell-{n:02d}" for n in range(40)]
    assert [record["source_key"] for record in batch(out, "spell/deepm-002.en.json")] == ["deepm_spell-40"]
    before = {path: path.read_bytes() for path in out.rglob("*") if path.is_file()}
    assert b"\r\n" not in before[out / "spell" / "deepm-001.en.json"]
    run_map(tmp_path / "raw", out, FIXTURES / "dnd_names.json")
    assert {path: path.read_bytes() for path in out.rglob("*") if path.is_file()} == before


def test_the_books_taken_on_2026_12_04_come_after_the_others_the_compilation_last():
    """deepmx, wz and kp (owner's decision 2026-12-04): a name they share with a book taken before them stays that
    book's (`INCLUDED` order), kp (a compilation) last; their spells' classes from Open5e v1 where v2 has none."""
    assert INCLUDED[-3:] == ("deepmx", "wz", "kp")
    assert INCLUDED.index("open5e") < INCLUDED.index("deepmx")
    assert not {"deepmx", "wz", "kp"} & set(NO_NOTICE)
    assert {key: V1_DOCUMENTS[key] for key in ("deepmx", "wz", "kp")} == {
        "deepmx": "dmag-e",
        "wz": "warlock",
        "kp": "kp",
    }


def test_a_held_out_record_is_mapped_but_kept_out_of_the_batches(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("tools.open5e.map.HELD_OUT", {"kp_ambush": "same name as `x`, other content"})
    outcomes, out = run(tmp_path, spells=[SPELLS["kp_ambush"], SPELLS["deepm_benediction"]])
    by_key = {outcome.key: outcome for outcome in outcomes}
    assert (by_key["kp_ambush"].status, by_key["kp_ambush"].reason) == ("held", "same name as `x`, other content")
    assert by_key["kp_ambush"].record is None
    assert by_key["deepm_benediction"].status == "mapped"
    assert not (out / "spell" / "kp-001.en.json").exists()
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "| kp | spell | 1 | 0 | 0 | 0 | 0 | 1 |" in report
    assert "## Held out until the owner decides (1)" in report
    assert "- `kp_ambush` Ambush: same name as `x`, other content" in report


#: A made-up A5E spell under a name the fixture's dnd-sheet names have (made-up text: no dnd-sheet text in tests).
MADE_UP_FIREBALL = variant(
    SPELLS["a5e-ag_fireball"],
    "a5e-ag_fireball",
    "a5e-ag",
    desc="A made-up burst: each creature takes 5d6 fire damage.",
)


def test_an_a5e_spell_the_list_takes_is_imported_as_a5e_with_a_note(tmp_path: Path):
    """An `a5e-ag` spell whose name dnd-sheet has and whose rules `a5e_spells.json` says differ: «<Name> (A5E)»."""
    decisions = {"a5e-ag_fireball": {"name": "Fireball", "take": True, "reason": "5d6 fire, not 8d6 (made up)"}}
    outcomes, out = run(tmp_path, a5e_spells=decisions, spells=[MADE_UP_FIREBALL])
    found = outcomes[0]
    assert (found.status, found.name) == ("mapped", f"Fireball{A5E_RENAMED_SUFFIX}")
    assert found.note == (
        "dnd-sheet has a spell named 'Fireball', but A5E's rules differ, imported as «Fireball (A5E)»: "
        "5d6 fire, not 8d6 (made up)"
    )
    (record,) = batch(out, "spell/a5e-ag-001.en.json")
    assert record["source_key"] == "a5e-ag_fireball"  # the key stays Open5e's
    draft = record["draft"]
    assert draft["name_en"] == draft["name_uk"] == "Fireball (A5E)" and draft["mechanics"] is None
    assert draft["text_uk"] == "A made-up burst: each creature takes 5d6 fire damage."
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "- `a5e-ag_fireball` Fireball (A5E): dnd-sheet has a spell named 'Fireball', but A5E's rules" in report


def test_an_a5e_spell_the_list_skips_keeps_the_list_s_reason(tmp_path: Path):
    decisions = {"a5e-ag_fireball": {"name": "Fireball", "take": False, "reason": "same blast (made up)"}}
    outcomes, out = run(tmp_path, a5e_spells=decisions, spells=[MADE_UP_FIREBALL])
    assert (outcomes[0].status, outcomes[0].reason) == (
        "skipped-dnd",
        "dnd-sheet has a spell named 'Fireball'; same blast (made up)",
    )
    assert not list(out.glob("spell/*.en.json"))


def test_an_a5e_spell_the_list_does_not_name_is_skipped_with_a_warning(tmp_path: Path, caplog):
    outcomes, _ = run(tmp_path, a5e_spells={}, spells=[MADE_UP_FIREBALL])
    assert (outcomes[0].status, outcomes[0].reason) == ("skipped-dnd", "dnd-sheet has a spell named 'Fireball'")
    assert "a5e-ag_fireball: not in a5e_spells.json" in caplog.text


def test_the_list_takes_only_a5e_ag_spells_dnd_sheet_has_a_name_of(tmp_path: Path):
    """Another document's same-name spell, and an A5E spell dnd-sheet has no name of, are as before the list."""
    decisions = {
        "kp_fireball": {"name": "Fireball", "take": True, "reason": "x"},
        "a5e-ag_arcane-riposte": {"name": "Arcane Riposte", "take": True, "reason": "x"},
    }
    kp = variant(MADE_UP_FIREBALL, "kp_fireball", "kp")
    outcomes, _ = run(tmp_path, a5e_spells=decisions, spells=[kp, SPELLS["a5e-ag_arcane-riposte"]])
    by_key = {outcome.key: outcome for outcome in outcomes}
    assert by_key["kp_fireball"].status == "skipped-dnd"
    assert (by_key["a5e-ag_arcane-riposte"].status, by_key["a5e-ag_arcane-riposte"].name) == (
        "mapped",
        "Arcane Riposte",
    )


@pytest.mark.parametrize(
    ("decision", "message"),
    [({"name": "F", "reason": "r"}, "no `take`"), ({"name": "F", "take": True, "reason": " "}, "no `reason`")],
)
def test_a_decision_without_take_or_reason_is_refused(tmp_path: Path, decision: dict, message: str):
    path = tmp_path / "a5e_spells.json"
    write_json(path, {"a5e-ag_fireball": decision})
    with pytest.raises(ValueError, match=message):
        load_a5e_spells(path)
    assert load_a5e_spells(tmp_path / "missing.json") == {}


def test_the_committed_a5e_spell_list_is_read_and_its_taken_spells_are_in_new_batches():
    """`tools/open5e/a5e_spells.json` (written by `tools.a5esrd.spell_dedupe`): 316 decisions; the taken ones in
    `spell/a5e-ag-003` on (the 55 of wave 1 keep `a5e-ag-001`, `-002`), each named «<Name> (A5E)»."""
    decisions = load_a5e_spells()
    assert len(decisions) == 316 and all(key.startswith("a5e-ag_") for key in decisions)
    taken = {key for key, decision in decisions.items() if decision["take"]}
    batched = {}
    for path in sorted((OUT_DIR / "spell").glob("a5e-ag-*.en.json")):
        for record in batch(OUT_DIR, f"spell/{path.name}"):
            batched[record["source_key"]] = (path.name, record["draft"]["name_en"])
    assert taken <= set(batched)
    assert all(batched[key][0] >= "a5e-ag-003" for key in taken)
    assert all(batched[key][1].endswith(A5E_RENAMED_SUFFIX) for key in taken)
    assert not set(decisions) - taken & set(batched)


def test_a_record_held_out_that_would_not_map_keeps_its_own_outcome(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("tools.open5e.map.HELD_OUT", {"a5e-ag_fireball": "held"})
    outcomes, _ = run(tmp_path, spells=[SPELLS["a5e-ag_fireball"]])
    assert outcomes[0].status == "skipped-dnd"


def test_the_committed_report_holds_out_every_held_out_record():
    """`HELD_OUT` names no record the last run did not hold out (a stale entry shows here)."""
    report = (OUT_DIR / "report.md").read_text(encoding="utf-8")
    held = report.split("## Held out until the owner decides", 1)[1].split("\n## ", 1)[0]
    assert sorted(re.findall(r"^- `([^`]+)`", held, flags=re.M)) == sorted(HELD_OUT)


def spells_named(numbers) -> list[dict]:
    return [
        variant(SPELLS["deepm_abhorrent-apparition"], f"deepm_spell-{n:02d}", "deepm", name=f"Spell {n:02d}")
        for n in numbers
    ]


def test_a_record_already_in_a_batch_stays_there_and_a_new_one_goes_to_a_new_batch(tmp_path: Path):
    """A batch may be translated (`.uk.json` beside it): a re-map never moves its records to another file. A new
    record goes to a new file after the document's last one, even where it sorts before them or a batch has room;
    a record no longer mapped leaves its batch, and a batch left empty is removed."""
    _, out = run(tmp_path, spells=spells_named([2, 4, 6]))
    assert [r["source_key"] for r in batch(out, "spell/deepm-001.en.json")] == [
        "deepm_spell-02",
        "deepm_spell-04",
        "deepm_spell-06",
    ]
    _, out = run(tmp_path / "2", spells=spells_named([1, 2, 6]))  # fresh: the plain sorted split
    assert batch(out, "spell/deepm-001.en.json")[0]["source_key"] == "deepm_spell-01"
    out = tmp_path / "out"
    run_map(raw_dir(tmp_path / "3", spells=spells_named([1, 2, 6])), out, FIXTURES / "dnd_names.json")
    assert [r["source_key"] for r in batch(out, "spell/deepm-001.en.json")] == ["deepm_spell-02", "deepm_spell-06"]
    assert [r["source_key"] for r in batch(out, "spell/deepm-002.en.json")] == ["deepm_spell-01"]
    before = {path: path.read_bytes() for path in out.rglob("*.en.json")}
    run_map(tmp_path / "3" / "raw", out, FIXTURES / "dnd_names.json")
    assert {path: path.read_bytes() for path in out.rglob("*.en.json")} == before
    run_map(raw_dir(tmp_path / "4", spells=spells_named([1])), out, FIXTURES / "dnd_names.json")
    assert not (out / "spell" / "deepm-001.en.json").exists()
    assert [r["source_key"] for r in batch(out, "spell/deepm-002.en.json")] == ["deepm_spell-01"]


def test_new_records_after_a_document_s_last_batch_take_the_batch_size(tmp_path: Path):
    out = tmp_path / "out"
    run_map(raw_dir(tmp_path / "1", spells=spells_named(range(40, 81))), out, FIXTURES / "dnd_names.json")
    assert [path.name for path in sorted((out / "spell").glob("*.en.json"))] == [
        "deepm-001.en.json",
        "deepm-002.en.json",
    ]
    run_map(raw_dir(tmp_path / "2", spells=spells_named(range(81))), out, FIXTURES / "dnd_names.json")
    assert [r["source_key"] for r in batch(out, "spell/deepm-002.en.json")] == ["deepm_spell-80"]
    assert len(batch(out, "spell/deepm-003.en.json")) == 40
    assert batch(out, "spell/deepm-003.en.json")[0]["source_key"] == "deepm_spell-00"


def test_stale_english_batches_are_removed_translations_kept(tmp_path: Path):
    out = tmp_path / "out"
    stale, translated = out / "spell" / "gone-001.en.json", out / "spell" / "gone-001.uk.json"
    for path in (stale, translated):
        write_json(path, {"records": []})
    run_map(raw_dir(tmp_path, spells=[SPELLS["kp_ambush"]]), out, FIXTURES / "dnd_names.json")
    assert not stale.exists() and translated.exists()


def test_report_counts_per_document_and_kind(tmp_path: Path):
    _, out = run(
        tmp_path,
        spells=[
            SPELLS["a5e-ag_fireball"],
            variant(SPELLS["a5e-ag_haste"], "a5e-ag_haste", "a5e-ag", school={"key": "chronomancy"}),
            SPELLS["a5e-ag_arcane-riposte"],
        ],
        feats=[FEATS["a5e-ag_ace-driver"]],
    )
    report = (out / "report.md").read_text(encoding="utf-8")
    # document | kind | fetched | mapped | skipped (dnd-sheet) | skipped (duplicate) | unmappable | held out
    # (the last column since 2026-12-04, `HELD_OUT`)
    assert "| a5e-ag | spell | 3 | 1 | 1 | 0 | 1 | 0 |" in report
    assert "| a5e-ag | feat | 1 | 1 | 0 | 0 | 0 | 0 |" in report
    assert "| **all** | **spell** | **3** | **1** | **1** | **0** | **1** | **0** |" in report
    assert "dnd-sheet `fixture`" in report


def test_dnd_names_come_from_dnds_contract_reference():
    """The mapper's names are the distinct English names of `contract/dnd-reference.json` (dnd 30fd265): `spells`
    and `names.item`, `names.feat`, `names.background`, stripped and sorted."""
    from tools.open5e.dnd import mapper_names

    reference = {
        "spells": [["Вогняна куля", "Fireball"], [None, " Fireball "], ["Благословення", "Bless"]],
        "names": {
            "item": [[None, "Bag of Holding"]],
            "feat": [],
            "background": [["Послушник", "Acolyte"], [None, "Sage"], ["Мудрець", "Sage"]],
            "species": [["Ельф", "Elf"]],
        },
    }
    assert mapper_names(reference) == {
        "spell": ["Bless", "Fireball"],
        "item": ["Bag of Holding"],
        "feat": [],
        "background": ["Acolyte", "Sage"],
    }


def test_the_pinned_mapper_names_are_dnds_reference_at_its_commit():
    """`dnd_names/names.json` is `mapper_names` of the contract's byte copy of dnd's reference, at dnd f767edb; no
    kind has fewer names than the content/ pin of 528a87b had (spell 519, item 1136, feat 109, background 94: the
    origin mechanics' only; the reference adds the compendium's 20)."""
    from tools.open5e.dnd import mapper_names

    pinned = json.loads(DND_NAMES.read_text(encoding="utf-8"))
    reference = json.loads((repo_contract_dir() / "dnd-reference.json").read_text(encoding="utf-8"))

    assert pinned.pop("dnd_sheet_commit") == "f767edbc9f2a0b71a158cdd27803521d4ef2bafd"
    assert pinned.pop("source") == "contract/dnd-reference.json"
    assert pinned == mapper_names(reference)
    assert {kind: len(names) for kind, names in pinned.items()} == {
        "spell": 519,
        "item": 1136,
        "feat": 109,
        "background": 114,
    }


def test_srd_name_of_a_spell_dnd_sheet_has_under_its_book_name_is_skipped(tmp_path: Path):
    """The SRD drops the wizards' names (Bigby’s Hand is Arcane Hand there): a reprint under the SRD name is dnd's."""
    arcane_hand = variant(SPELLS["a5e-ag_arcane-riposte"], "a5e-ag_arcane-hand", "a5e-ag", name="Arcane Hand")
    outcomes, _ = run(tmp_path, spells=[arcane_hand])
    assert outcomes[0].status == "skipped-dnd"
    assert outcomes[0].reason == "dnd-sheet has a spell named 'Bigby’s Hand' (the SRD calls it 'Arcane Hand')"


TAG = re.compile(r"</?[a-zA-Z][^>]*>")


def test_html_in_open5e_text_becomes_markdown():
    """Spells That Don't Suck has HTML tables, headings and lists in its text: the site shows text, not HTML."""
    data = map_spell(SPELLS["spells-that-dont-suck_alter-weather"])
    text = data["text_uk"] + "\n" + (data["data"]["at_higher_levels"] or "")
    assert not TAG.search(text)
    assert "| Stage | Condition | Effects |\n|---|---|---|\n| 1 | Clear | — |" in text
    assert "##### Temperature" in text
    higher = map_spell(SPELLS["spells-that-dont-suck_reanimation"])["data"]["at_higher_levels"]
    assert not TAG.search(higher)
    assert "##### Skeleton Template" in higher
    assert "\n- Its type becomes Undead." in higher
    assert "**Undead Fortitude**" in higher


@pytest.mark.parametrize(
    ("html", "markdown"),
    [
        ("a <em><strong>Slam.</strong></em> b", "a ***Slam.*** b"),
        ("x<br>y", "x\ny"),
        ("<p>one</p><p>two</p>", "one\n\ntwo"),
        ("<blockquote>quoted</blockquote>after", "> quoted\n\nafter"),
        ("<table><tr><td>a|b</td><td> c </td></tr></table>", "| a\\|b | c |\n|---|---|"),
        ("5 < 6 and 7 > 3", "5 < 6 and 7 > 3"),
    ],
)
def test_html_fragments(html: str, markdown: str):
    from tools.open5e.map import html_to_markdown

    assert html_to_markdown(html) == markdown


def test_unknown_html_is_unmappable():
    record = spell("kp_ambush", desc="Look: <iframe src='x'></iframe>")
    with pytest.raises(Unmappable, match="unsupported HTML <iframe>"):
        map_spell(record)


def test_report_lists_the_cards_authors_and_source_quirks(tmp_path: Path):
    _, out = run(tmp_path, spells=[SPELLS["kp_ambush"]], feats=[FEATS["toh_harrier"]])
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "## Authors and source text" in report
    assert "- toh: Kelly Pawlik, Ben McFarland, and Brian Suskind (`AUTHORS`)" in report
    # Open5e's placeholders for kp («Various») and deepmx («Not sure.») show no author on the card (2026-12-04)
    assert "- kp: (none) (`AUTHORS`)" in report


def test_the_authors_cards_show_for_the_books_taken_on_2026_12_04():
    """Open5e names no authors for deepmx and kp (placeholders) and misspells wz's: the card shows none for the
    first two (`SourceBlock` leaves an empty one out) and the name spelt right for wz."""
    assert {key: AUTHORS[key] for key in ("deepmx", "wz", "kp")} == {
        "deepmx": "",
        "wz": "Wolfgang Baur and others",
        "kp": "",
    }


# --- wave 2: species ----------------------------------------------------------

SPECIES, CLASSES = recorded("species"), recorded("classes")


def species(key: str, **changes) -> dict:
    return {**copy.deepcopy(SPECIES[key]), **changes}


def with_trait(record: dict, name: str, desc: str) -> dict:
    """`record` with the trait `name` reading `desc`."""
    record = copy.deepcopy(record)
    record["traits"] = [{**trait, "desc": desc} if trait["name"] == name else trait for trait in record["traits"]]
    return record


def test_species_numbers_come_from_the_trait_prose():
    draft, parent = map_species(SPECIES["toh_alseid"])
    assert parent is None
    assert draft["name_en"] == draft["name_uk"] == "Alseid"
    assert draft["mechanics"] == {
        "subrace_of": None,
        "size": ["medium"],
        "speed": 40,
        "ability_fixed": {"dex": 2, "wis": 1},
        "ability_choice": None,
        "skill_proficiencies": ["stealth"],
        "skill_any": 0,
        "weapon_proficiencies": ["spear", "shortbow"],  # `SPECIES_FIXES`
        "tool_proficiencies": [],
        "languages": ["common", "elvish"],
        "languages_any_standard": 0,
        "darkvision": 60,
        "resistances": [],
        "shared_cantrips": [],
        "cantrip_choice": None,
        "granted_spells": [],
    }
    assert draft["data"] == {
        "ability_increases": {
            "strength": 0,
            "dexterity": 2,
            "constitution": 0,
            "intelligence": 0,
            "wisdom": 1,
            "charisma": 0,
        },
        "size": "medium",
        "speed": 40,
        "subrace_of": None,
    }
    assert draft["features"] == []
    # Every trait stays in the text, those read into numbers too (the sheet's readers want the whole species).
    assert draft["text_uk"].startswith("Your alseid character has certain characteristics in common")
    assert "\n\n**Speed.** Alseid are fast for their size, with a base walking speed of 40 feet." in draft["text_uk"]
    assert "\n\n**Quadruped.** The mundane details" in draft["text_uk"]


def test_species_mechanics_hold_exactly_the_contracts_species_fields():
    contract = json.loads((repo_contract_dir() / "mechanics-format.json").read_text(encoding="utf-8"))
    required = contract["files"]["origin"]["required_species"]
    # The builder's own constants, and `own_ability_fixed` (from `ability_fixed`, or the merge with the parent).
    built_by_homebrew = {"name_en", "source_id", "edition", "own_ability_fixed"}
    assert list(map_species(SPECIES["toh_alseid"])[0]["mechanics"]) == [
        key for key in required if key not in built_by_homebrew
    ]


def test_species_two_skills_size_without_a_full_stop_and_one_language():
    mechanics = map_species(SPECIES["toh_catfolk"])[0]["mechanics"]
    assert mechanics["skill_proficiencies"] == ["perception", "stealth"]
    assert (mechanics["size"], mechanics["speed"], mechanics["darkvision"]) == (["medium"], 30, 60)
    assert mechanics["languages"] == ["common"]


def test_a_language_choice_and_resistances_and_superior_darkvision():
    mechanics = map_species(SPECIES["toh_derro"])[0]["mechanics"]
    assert mechanics["languages"] == ["dwarvish"]  # «your choice of Common or Undercommon» stays text
    assert (mechanics["size"], mechanics["darkvision"]) == (["small"], 120)
    fungoid = map_species(SPECIES["toh_acid-cap"])[0]["mechanics"]
    assert fungoid["resistances"] == ["acid"] and fungoid["skill_proficiencies"] == ["athletics"]


def test_a_subspecies_holds_only_its_own_numbers_and_names_its_parent():
    draft, parent = map_species(SPECIES["toh_malkin"])
    assert parent == "toh_catfolk"
    mechanics = draft["mechanics"]
    assert (mechanics["subrace_of"], mechanics["size"], mechanics["speed"]) == (None, [], None)
    assert mechanics["ability_fixed"] == {"int": 1}
    assert mechanics["skill_proficiencies"] == ["investigation"]
    assert (mechanics["languages"], mechanics["darkvision"]) == ([], 0)
    assert draft["data"]["subrace_of"] is None
    assert (draft["data"]["size"], draft["data"]["speed"]) == (None, None)
    assert draft["data"]["ability_increases"]["intelligence"] == 1


@pytest.mark.parametrize(
    ("key", "fixed", "choice"),
    [
        ("toh_erina", {"dex": 2}, {"count": 1, "amount": 1, "from": ["wis", "cha"]}),
        ("toh_gearforged", {}, {"count": 2, "amount": 1, "from": ["str", "dex", "con", "int", "wis", "cha"]}),
        ("toh_human-chassis", {}, {"count": 1, "amount": 1, "from": ["str", "dex", "con", "int", "wis", "cha"]}),
        ("toh_delver", {}, {"count": 1, "amount": 1, "from": ["str", "dex"]}),
    ],
)
def test_ability_score_choices(key: str, fixed: dict, choice: dict):
    mechanics = read_species(SPECIES[key])["mechanics"]
    assert (mechanics["ability_fixed"], mechanics["ability_choice"]) == (fixed, choice)


def test_an_ability_choice_with_an_exception():
    record = with_trait(
        SPECIES["toh_human-chassis"],
        "Ability Score Increase",
        "One ability score of your choice, other than Constitution, increases by 2.",
    )
    choice = map_species(record)[0]["mechanics"]["ability_choice"]
    assert choice == {"count": 1, "amount": 2, "from": ["str", "dex", "int", "wis", "cha"]}


@pytest.mark.parametrize(
    "desc",
    [
        "Your Wisdum score increases by 2.",  # a typo Open5e's data does not confirm: an unknown ability
        "Your Strength score increases by 1, and one other ability score increases by 1.",
        "Your Strength score increases by 1 at 5th level.",
    ],
)
def test_an_ability_score_increase_not_read_whole_is_unmappable(desc: str):
    record = with_trait(SPECIES["toh_malkin"], "Ability Score Increase", desc)
    with pytest.raises(Unmappable, match="ability score increase not read"):
        map_species(record)


def test_two_different_speeds_are_unmappable():
    record = copy.deepcopy(SPECIES["toh_catfolk"])
    record["traits"].append({"name": "Fleet", "desc": "Your base walking speed is 35 feet."})
    with pytest.raises(Unmappable, match="walking speed: 30 or 35"):
        map_species(record)


@pytest.mark.parametrize(("key", "name"), [("toh_catfolk", "Darkvision"), ("toh_derro", "Superior Darkvision")])
def test_a_darkvision_trait_without_its_range_is_unmappable(key: str, name: str):
    record = with_trait(SPECIES[key], name, "Your darkvision has a radius of 120 feet.")  # not «see in dim light»
    with pytest.raises(Unmappable, match=f"darkvision range not read: «{name}»"):
        map_species(record)


def test_a_base_species_without_size_or_speed_is_unmappable():
    no_size = with_trait(SPECIES["toh_catfolk"], "Size", "Catfolk come in many sizes.")
    with pytest.raises(Unmappable, match="no size"):
        map_species(no_size)  # only the three families of `SPECIES_DEFAULTS` take Open5e's defaults
    no_speed = with_trait(SPECIES["toh_catfolk"], "Speed", "You are quick.")
    with pytest.raises(Unmappable, match="no walking speed"):
        map_species(no_speed)


def test_a_species_without_traits_is_unmappable():
    with pytest.raises(Unmappable, match="no traits"):
        map_species(SPECIES["toh_shade"])


def test_a_trait_with_anchored_uses_becomes_a_feature():
    draft = map_species(SPECIES["toh_acid-cap"])[0]
    assert draft["features"] == [
        {
            "name": "Acid Spores",
            "level": 1,
            "text_uk": SPECIES["toh_acid-cap"]["traits"][2]["desc"],
            "uses": {"count": "con_mod", "per": "long"},
        }
    ]
    assert "Acid Spores" not in draft["text_uk"]  # the builder writes the feature into the text itself
    assert map_species(SPECIES["toh_pantheran"])[0]["features"][0]["uses"] == {
        "count": "proficiency_bonus",
        "per": "long",
    }
    # dnd-sheet has the Minotaur (skipped-dnd: never read in a run); its «Minotaur» language is no own language of
    # `OWN_LANGUAGE_WORDS`, so only its traits but «Languages» are read here.
    minotaur = copy.deepcopy(SPECIES["toh_minotaur"])
    minotaur["traits"] = [trait for trait in minotaur["traits"] if not trait["name"].startswith("Language")]
    charge = read_species(minotaur)["features"][0]
    assert (charge["name"], charge["uses"]) == ("Charge", {"count": "con_mod", "per": "long"})


@pytest.mark.parametrize(
    ("desc", "uses"),
    [
        ("Once you use this feature, you can't use it again until you finish a short or long rest.", (1, "short")),
        ("Once you use this trait, you can't use it again until you finish a long rest.", (1, "long")),
        (
            "You can use it a number of times equal to your proficiency bonus. You regain all expended uses when "
            "you finish a short or long rest.",
            ("proficiency_bonus", "short"),
        ),
        (
            "You can use it a number of times equal to your Wisdom modifier (minimum of once), and you regain all "
            "expended uses when you finish a long rest.",
            ("wis_mod", "long"),
        ),
        ("You can use it a number of times equal to your proficiency bonus.", None),  # no rest given
        ("You can't use this trait again until you finish a short or long rest.", None),  # not an anchored phrase
        (
            "You can use it a number of times equal to your Charisma modifier (a minimum of 1) + your proficiency "
            "bonus. You regain expended uses when you finish a long rest.",
            None,
        ),
        (
            "You can use it a number of times equal to your proficiency bonus, and you regain all expended uses of "
            "it when you finish a long rest. At 10th level, you regain all expended uses of this feature when you "
            "finish a short or long rest.",
            None,  # two rests: ambiguous
        ),
    ],
)
def test_uses_only_from_anchored_phrases(desc: str, uses):
    expected = None if uses is None else {"count": uses[0], "per": uses[1]}
    assert read_uses(desc) == expected


def run2(tmp_path: Path, spells=None, species=None, classes=None):
    out = tmp_path / "out"
    raw = raw_dir(tmp_path, spells=spells, species=species, classes=classes)
    return run_map(raw, out, FIXTURES / "dnd_names.json"), out


def test_species_the_dnd_sheet_offers_are_skipped_with_their_subspecies(tmp_path: Path):
    keys = ["toh_minotaur", "toh_bhain-kwai", "toh_drow", "toh_delver", "open5e_stoor-halfling"]
    outcomes, out = run2(tmp_path, species=[SPECIES[key] for key in keys])
    by_key = {outcome.key: outcome for outcome in outcomes}
    assert {key: by_key[key].status for key in keys} == dict.fromkeys(keys, "skipped-dnd")
    assert "Dark Elf (Drow)" in by_key["toh_delver"].reason
    assert "Stout Halfling" in by_key["open5e_stoor-halfling"].reason
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "- `toh_bhain-kwai` Bhain Kwai:" in report


def test_a_subspecies_of_a_species_not_imported_is_not_imported(tmp_path: Path):
    gearforged = with_trait(SPECIES["toh_gearforged"], "Languages", "You can speak Common and Gnomish Whistle.")
    outcomes, _ = run2(tmp_path, species=[gearforged, SPECIES["toh_human-chassis"]])
    by_key = {outcome.key: outcome for outcome in outcomes}
    assert by_key["toh_gearforged"].status == "unmappable"
    assert by_key["toh_human-chassis"].status == "unmappable"
    assert by_key["toh_human-chassis"].reason.startswith(
        "its parent `toh_gearforged` is not imported: language not read: «Gnomish Whistle»"
    )


def test_species_and_subspecies_go_to_one_batch_with_the_parent_key(tmp_path: Path):
    keys = ["toh_catfolk", "toh_malkin", "toh_alseid", "toh_shade", "toh_derro", "toh_far-touched"]
    outcomes, out = run2(tmp_path, species=[SPECIES[key] for key in keys])
    by_key = {outcome.key: outcome for outcome in outcomes}
    assert by_key["toh_shade"].status == "unmappable"
    assert by_key["toh_malkin"].status == "mapped", by_key["toh_malkin"].reason
    records = batch(out, "species/toh-001.en.json")
    assert [record["source_key"] for record in records] == [
        "toh_alseid",
        "toh_catfolk",
        "toh_derro",
        "toh_far-touched",
        "toh_malkin",
    ]
    malkin = next(record for record in records if record["source_key"] == "toh_malkin")
    assert list(malkin) == ["source_key", "kind", "draft", "source", "parent_key"]
    assert (malkin["kind"], malkin["parent_key"]) == ("species", "toh_catfolk")
    assert malkin["source"]["url"] == "https://open5e.com/species/toh_malkin"
    assert "parent_key" not in records[0]
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "| toh | species | 6 | 5 | 0 | 0 | 1 | 0 |" in report  # held out: the last column (2026-12-04)


def test_species_batches_hold_20_records(tmp_path: Path):
    many = [variant(SPECIES["toh_catfolk"], f"toh_people-{n:02d}", "toh", name=f"People {n:02d}") for n in range(21)]
    _, out = run2(tmp_path, species=many)
    assert len(batch(out, "species/toh-001.en.json")) == 20
    assert len(batch(out, "species/toh-002.en.json")) == 1


def test_a_species_name_dnd_has_is_skipped(tmp_path: Path):
    halfling = variant(SPECIES["toh_catfolk"], "toh_halfling", "toh", name="Halfling")
    outcomes, _ = run2(tmp_path, species=[halfling])
    assert (outcomes[0].status, outcomes[0].reason) == ("skipped-dnd", "dnd-sheet has a species named 'Halfling'")


# --- wave 2: subclasses and classes -------------------------------------------

HUNT_SPELLS = {
    "bloodbound": "deepm_bloodbound",
    "illuminate spoor": "deepm_illuminate-spoor",
    "instant snare": "deepm_instant-snare",
    "mark prey": "deepm_mark-prey",
    "going in circles": "deepm_going-in-circles",
    "tracer": "deepm_tracer",
    "heart seeking arrow": "deepm_heart-seeking-arrow",
    "hunting stand": "deepm_hunting-stand",
    "harrying hounds": "deepm_harrying-hounds",
    "maim": "deepm_maim",
}


def test_subclass_features_by_level_class_and_prepared_spells():
    draft, parent = map_subclass(CLASSES["toh_hunt-domain"], SpellBook(HUNT_SPELLS))
    assert parent is None
    data = draft["data"]
    assert (data["class"], data["level"]) == ("cleric", 1)
    assert data["subclass_spells"]["mode"] == "prepared"
    assert data["subclass_spells"]["by_level"] == {
        "1": [{"open5e": "deepm_bloodbound"}, {"open5e": "deepm_illuminate-spoor"}],
        "3": [{"open5e": "deepm_instant-snare"}, {"open5e": "deepm_mark-prey"}],
        "5": [{"open5e": "deepm_going-in-circles"}, {"open5e": "deepm_tracer"}],
        "7": [{"open5e": "deepm_heart-seeking-arrow"}, {"open5e": "deepm_hunting-stand"}],
        "9": [{"open5e": "deepm_harrying-hounds"}, {"open5e": "deepm_maim"}],
    }
    assert [(feature["name"], feature["level"]) for feature in draft["features"]] == [
        ("Blessing of the Hunter", 1),
        ("Bonus Proficiency", 1),
        ("Hunt Domain Spells", 1),
        ("Channel Divinity: Heart Strike", 2),
        ("Pack Hunter", 6),
        ("Divine Strike", 8),
        ("Deadly Stalker", 17),
    ]
    assert draft["mechanics"] is None
    assert draft["text_uk"].startswith("Many terrible creatures prey on the villages")


def test_subclass_spells_dnd_has_are_named_by_its_english_name():
    draft, _ = map_subclass(CLASSES["toh_oath-of-safeguarding"], SpellBook({}))
    by_level = draft["data"]["subclass_spells"]["by_level"]
    assert by_level["3"] == [{"name_en": "Longstrider"}, {"name_en": "Shield of Faith"}]  # «*longstrider,*»
    assert list(by_level) == ["3", "5", "9", "13", "17"]
    assert draft["data"]["subclass_spells"]["mode"] == "prepared"


def test_srd_names_of_subclass_spells_are_dnds_book_names():
    draft, _ = map_subclass(CLASSES["toh_circle-of-bees"], SpellBook({"bombardment of stings": "toh_stings"}))
    assert {"name_en": "Rary’s Telepathic Bond"} in draft["data"]["subclass_spells"]["by_level"]["9"]


def test_levelless_features_go_to_the_prose():
    draft, _ = map_subclass(CLASSES["toh_oath-of-safeguarding"], SpellBook({}))
    names = [feature["name"] for feature in draft["features"]]
    assert "Oath Spells" not in names and "Tenets of Safeguarding" not in names
    assert "\n\n### Oath Spells\n\nYou gain oath spells at the paladin levels" in draft["text_uk"]
    assert "\n\n### Tenets of Safeguarding\n\nPaladins undertaking" in draft["text_uk"]
    assert draft["data"]["level"] == 3


def test_expanded_spells_by_spell_level_are_given_by_warlock_level():
    draft, _ = map_subclass(CLASSES["toh_old-wood"], SpellBook({}))
    spells = draft["data"]["subclass_spells"]
    assert spells["mode"] == "expanded"
    assert list(spells["by_level"]) == ["1", "3", "5", "7", "9"]  # spell levels 1st–5th
    assert spells["by_level"]["5"] == [{"name_en": "Conjure Animals"}, {"name_en": "Protection from Energy"}]
    assert draft["data"]["class"] == "warlock"


def test_a_spell_table_without_a_leading_pipe_or_with_a_garbled_separator():
    blood = map_subclass(CLASSES["tdcs_blood-domain"], SpellBook({}))[0]["data"]["subclass_spells"]["by_level"]
    assert blood["1"] == [{"name_en": "Sleep"}, {"name_en": "Ray of Sickness"}]
    storm = next(f for f in CLASSES["open5e_storm-domain"]["features"] if f["name"].startswith("Storm Domain Spells"))
    record = copy.deepcopy(CLASSES["tdcs_blood-domain"])
    record["features"] = [f for f in record["features"] if "Spells" not in f["name"]] + [storm]
    by_level = map_subclass(record, SpellBook({}))[0]["data"]["subclass_spells"]["by_level"]
    assert by_level["1"] == [{"name_en": "Fog Cloud"}, {"name_en": "Thunderwave"}]


def test_a_subclass_spell_neither_dnd_nor_wave_1_has_is_unmappable():
    hunt = dict(HUNT_SPELLS)
    del hunt["bloodbound"]
    with pytest.raises(Unmappable, match="spells neither dnd-sheet nor wave 1 has: bloodbound"):
        map_subclass(CLASSES["toh_hunt-domain"], SpellBook(hunt))


def test_a_spell_table_with_several_spell_columns_is_unmappable():
    with pytest.raises(Unmappable, match="spell table of 5 columns"):
        map_subclass(CLASSES["toh_animal-lords"], SpellBook({}))


def test_a_subclass_without_features_is_unmappable():
    with pytest.raises(Unmappable, match="no features"):
        map_subclass(CLASSES["toh_path-of-hellfire"], SpellBook({}))


def test_subclass_feature_uses():
    features = {f["name"]: f for f in map_subclass(CLASSES["toh_cantrip-adept"], SpellBook({}))[0]["features"]}
    assert features["Empowered Cantrips"]["uses"] == {"count": "proficiency_bonus", "per": "long"}
    assert features["Arcane Alacrity"]["uses"] is None  # long, and short or long from 10th level: ambiguous
    tactics = map_subclass(CLASSES["toh_college-of-tactics"], SpellBook({}))[0]["features"]
    assert all(feature["uses"] is None or feature["uses"]["count"] != "cha_mod" for feature in tactics)


def test_a_subclass_of_an_open5e_class_names_it_as_its_parent():
    draft, parent = map_subclass(CLASSES["a5e_gambling-general"], SpellBook({}))
    assert parent == "a5e_marshal"
    assert draft["data"]["class"] is None


def test_a_subclass_of_a_class_dnd_has_not_is_unmappable():
    record = copy.deepcopy(CLASSES["toh_hunt-domain"])
    record["subclass_of"] = {"name": "Mystic", "key": "srd_mystic"}
    with pytest.raises(Unmappable, match="class 'mystic'"):
        map_subclass(record, SpellBook(HUNT_SPELLS))


def test_the_marshal_class_is_unmappable_without_guessing():
    with pytest.raises(Unmappable) as raised:
        map_class(CLASSES["a5e_marshal"])
    reason = str(raised.value)
    assert "saving throws: Constitution, Wisdom in its data, Wisdom, Charisma in its text" in reason
    assert "multiclass requirements" in reason


def test_originals_are_skipped_and_marshal_takes_its_subclasses_along(tmp_path: Path):
    keys = [
        "open5e_storm-domain",
        "open5e_abjurationist",
        "open5e_circle-of-the-many",
        "a5e_marshal",
        "a5e_gambling-general",
        "toh_path-of-hellfire",
        "toh_animal-lords",
    ]
    outcomes, out = run2(tmp_path, classes=[CLASSES[key] for key in keys])
    by_key = {outcome.key: outcome for outcome in outcomes}
    for key in keys[:3]:
        assert by_key[key].status == "skipped-dnd", key
        assert "an Open5e Original" in by_key[key].reason
    assert by_key["a5e_marshal"].category == "class"
    assert by_key["a5e_marshal"].status == "unmappable"
    assert by_key["a5e_gambling-general"].status == "unmappable"
    assert by_key["a5e_gambling-general"].reason.startswith("its class `a5e_marshal` is not imported")
    assert {by_key[key].status for key in keys[5:]} == {"unmappable"}
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "| a5e-ag | class | 1 | 0 | 0 | 0 | 1 |" in report
    assert "| open5e | subclass | 3 | 0 | 3 | 0 | 0 |" in report
    assert "### class (1)" in report


def test_a_subclass_whose_spell_is_missing_is_reported(tmp_path: Path):
    outcomes, out = run2(tmp_path, classes=[CLASSES["toh_hunt-domain"]])
    assert outcomes[0].status == "unmappable"
    assert "bloodbound" in outcomes[0].reason
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "`toh_hunt-domain` Hunt Domain: spells neither dnd-sheet nor wave 1 has" in report


def wave1_spell(name: str, key: str) -> dict:
    return variant(SPELLS["deepm_abhorrent-apparition"], key, "deepm", name=name)


def test_subclass_spells_resolve_to_this_runs_wave_1_spells(tmp_path: Path):
    spells = [wave1_spell(name.title(), key) for name, key in HUNT_SPELLS.items()]
    outcomes, out = run2(tmp_path, spells=spells, classes=[CLASSES["toh_hunt-domain"]])
    hunt = next(outcome for outcome in outcomes if outcome.key == "toh_hunt-domain")
    assert hunt.status == "mapped", hunt.reason
    record = batch(out, "subclass/toh-001.en.json")[0]
    assert record["draft"]["data"]["subclass_spells"]["by_level"]["1"][0] == {"open5e": "deepm_bloodbound"}


def test_subclass_spells_find_this_runs_wave_1_spells(tmp_path: Path):
    """What the test above checks end to end, short of the contract."""
    spells = [wave1_spell(name.title(), key) for name, key in HUNT_SPELLS.items()]
    outcomes, _ = run2(tmp_path, spells=spells, classes=[CLASSES["toh_hunt-domain"]])
    hunt = next(outcome for outcome in outcomes if outcome.key == "toh_hunt-domain")
    assert "spells neither" not in hunt.reason


def test_a_held_out_spell_is_no_wave_1_spell_and_a_held_out_subclass_is_held(tmp_path: Path, monkeypatch):
    spells = [wave1_spell(name.title(), key) for name, key in HUNT_SPELLS.items()]
    monkeypatch.setattr("tools.open5e.map.HELD_OUT", {"deepm_bloodbound": "held"})
    outcomes, _ = run2(tmp_path, spells=spells, classes=[CLASSES["toh_hunt-domain"]])
    hunt = next(outcome for outcome in outcomes if outcome.key == "toh_hunt-domain")
    assert hunt.status == "unmappable"
    assert "bloodbound" in hunt.reason
    monkeypatch.setattr("tools.open5e.map.HELD_OUT", {"toh_hunt-domain": "its batches are translated"})
    outcomes, out = run2(tmp_path / "2", spells=spells, classes=[CLASSES["toh_hunt-domain"]])
    hunt = next(outcome for outcome in outcomes if outcome.key == "toh_hunt-domain")
    assert (hunt.status, hunt.reason) == ("held", "its batches are translated")
    assert not (out / "subclass").exists() or not list((out / "subclass").glob("*.en.json"))


def test_every_wave_2_batch_record_builds_once_its_refs_are_resolved(tmp_path: Path):
    _, out = run2(tmp_path, species=list(SPECIES.values()), classes=list(CLASSES.values()))
    files = sorted(out.rglob("*.en.json"))
    assert {path.parent.name for path in files} == {"species", "subclass"}
    parents = {raw["source_key"]: raw for path in files for raw in json.loads(path.read_text("utf-8"))["records"]}
    for raw in parents.values():
        assert check_record(raw, CONTRACT, parents) == [], raw["source_key"]


def test_subclass_batches_hold_10_records(tmp_path: Path):
    blood = CLASSES["tdcs_blood-domain"]
    many = [variant(blood, f"tdcs_domain-{n:02d}", "tdcs", name=f"Domain {n:02d}") for n in range(11)]
    for record in many:  # without the spell table: the data checked below is the class and the level alone
        record["features"] = [f for f in record["features"] if "Spells" not in f["name"]]
    outcomes, out = run2(tmp_path, classes=many)
    assert {outcome.status for outcome in outcomes} == {"mapped"}, [o.reason for o in outcomes]
    assert len(batch(out, "subclass/tdcs-001.en.json")) == 10
    assert [r["source_key"] for r in batch(out, "subclass/tdcs-002.en.json")] == ["tdcs_domain-10"]
    record = batch(out, "subclass/tdcs-001.en.json")[0]
    assert "parent_key" not in record and record["draft"]["data"] == {"class": "cleric", "level": 1}
    assert record["source"]["url"] == "https://open5e.com/classes/tdcs_domain-00"


def test_a_subclass_name_dnd_has_is_skipped(tmp_path: Path):
    tempest = variant(CLASSES["tdcs_blood-domain"], "tdcs_tempest", "tdcs", name="Tempest Domain")
    outcomes, _ = run2(tmp_path, classes=[tempest])
    assert outcomes[0].status == "skipped-dnd"
    assert outcomes[0].reason == "dnd-sheet has a subclass named 'Tempest Domain'"


def test_check_resolves_a_subspecies_parent_as_the_import_will():
    """The subspecies is built merged with its parent's batch record as that one builds (the builder's merge), so the
    check sees a whole species; `parent_key` and the refs become the import's ids. A parent that is not there, or
    does not build, leaves the subspecies refused, never built without the parent's numbers."""
    source = {
        "document_key": "toh",
        "document_title": "Tome of Heroes",
        "publisher": "Kobold Press",
        "authors": "Kelly Pawlik, Ben McFarland, and Brian Suskind",
        "game_system": "5e-2014",
        "license": "OGL-1.0a",
        "url": "https://open5e.com/species/toh_malkin",
    }
    catfolk_source = {**source, "url": "https://open5e.com/species/toh_catfolk"}
    catfolk_draft = map_species(SPECIES["toh_catfolk"])[0]
    catfolk = {"source_key": "toh_catfolk", "kind": "species", "draft": catfolk_draft, "source": catfolk_source}
    draft, parent = map_species(SPECIES["toh_malkin"])
    malkin = {"source_key": "toh_malkin", "kind": "species", "draft": draft, "source": source, "parent_key": parent}
    unavailable = [f"data.subrace_of: {PARENT_UNAVAILABLE}"]

    assert check_record(malkin, CONTRACT, {"toh_catfolk": catfolk}) == []
    assert check_record(malkin, CONTRACT, {}) == unavailable
    assert check_record(malkin, CONTRACT, {"toh_catfolk": {**catfolk, "source": None}}) == unavailable


# --- review fixes: nothing half-filled -----------------------------------------


def test_darkvision_is_read_within_one_sentence():
    record = copy.deepcopy(SPECIES["toh_malkin"])
    record["traits"].append({"name": "Dim Eyes", "desc": "Your darkvision fades. You see within 30 feet of a torch."})
    assert read_species(record)["mechanics"]["darkvision"] == 0
    record["traits"][-1]["desc"] = "You have darkvision out to a range within 30 feet."
    assert read_species(record)["mechanics"]["darkvision"] == 30


def test_a_darkvision_trait_is_read_from_its_dim_light_sentence():
    assert read_species(SPECIES["toh_catfolk"])["mechanics"]["darkvision"] == 60  # «…the dark. You can see in dim…»


def test_only_an_unconditional_resistance_is_recorded():
    record = copy.deepcopy(SPECIES["toh_malkin"])
    record["traits"].append({"name": "Hot Blood", "desc": "While raging, you have resistance to fire damage."})
    assert read_species(record)["mechanics"]["resistances"] == []
    assert "**Hot Blood.** While raging, you have resistance to fire damage." in read_species(record)["text_uk"]
    record["traits"][-1]["desc"] = "You have advantage, and you have resistance against cold damage."
    assert read_species(record)["mechanics"]["resistances"] == ["cold"]


@pytest.mark.parametrize(
    "desc",
    [
        "You gain resistance to poison damage.",  # another wording
        "Your allies have resistance to fire damage.",
        "You have resistance to sonic damage.",  # no such damage type
    ],
)
def test_another_resistance_wording_is_unmappable(desc: str):
    record = copy.deepcopy(SPECIES["toh_malkin"])
    record["traits"].append({"name": "Hardy", "desc": desc})
    with pytest.raises(Unmappable, match="resistance not read"):
        read_species(record)


@pytest.mark.parametrize(
    ("desc", "languages", "any_standard"),
    [
        ("You can speak, read, and write Common and one other language of your choice.", ["common"], 1),
        ("You can speak, read, and write Common and one extra language.", ["common"], 1),
        ("You can speak, read, and write Dwarvish and your choice of Common or Undercommon.", ["dwarvish"], 0),
        ("You can speak Erina and either Common or Sylvan.", [], 0),  # Erina: the species' own language
        ("You can speak, read, and write Common and one of the following: Abyssal or Infernal.", ["common"], 0),
    ],
)
def test_languages_named_any_and_choices(desc: str, languages: list, any_standard: int):
    mechanics = read_species(with_trait(SPECIES["toh_catfolk"], "Languages", desc))["mechanics"]
    assert (mechanics["languages"], mechanics["languages_any_standard"]) == (languages, any_standard)


@pytest.mark.parametrize(
    ("desc", "languages", "own"),
    [
        ("You can speak Erina and either Common or Sylvan.", [], ["Erina"]),
        ("You can speak, read, and write Mushroomfolk and either Common or Undercommon.", [], ["Mushroomfolk"]),
        ("You can speak, read, and write Common and Elvish.", ["common", "elvish"], []),
    ],
)
def test_a_one_word_language_dnd_has_no_key_for_is_the_species_own(desc: str, languages: list, own: list):
    """dnd 528a87b: `languages` holds dnd's keys only; a named language dnd lacks is `languages_custom` (the English
    name in `name_uk` too, R8), right after `languages_any_standard`; none → no field."""
    mechanics = read_species(with_trait(SPECIES["toh_catfolk"], "Languages", desc))["mechanics"]
    assert mechanics["languages"] == languages
    if own:
        assert mechanics["languages_custom"] == [{"name_en": name, "name_uk": name} for name in own]
        fields = list(mechanics)
        assert fields[fields.index("languages_any_standard") + 1] == "languages_custom"
    else:
        assert "languages_custom" not in mechanics
    assert "languages_custom_any" not in mechanics


@pytest.mark.parametrize(
    "desc",
    [
        "You can speak, read, and write Common, Machine Speech (a clicking language).",
        "You can speak, read, and write Common and a language associated with your subrace.",
        "You can understand Common.",  # a «Languages» trait without the phrase
    ],
)
def test_a_language_fragment_not_read_is_unmappable(desc: str):
    with pytest.raises(Unmappable, match=r"languages? not read"):
        read_species(with_trait(SPECIES["toh_catfolk"], "Languages", desc))


@pytest.mark.parametrize("word", ["Gnollish", "Elvsh", "Minotaur"])
def test_a_one_word_language_neither_dnds_nor_an_own_one_is_unmappable(word: str):
    """Only the own languages Open5e's data uses (`OWN_LANGUAGE_WORDS`) become `languages_custom`: any other word dnd
    has no key for (a typo, a language never checked) is not made up as one."""
    desc = f"You can speak, read, and write Common and {word}."
    with pytest.raises(Unmappable, match=f"language not read: «{word}»"):
        read_species(with_trait(SPECIES["toh_catfolk"], "Languages", desc))


def test_the_own_language_words_are_the_ones_the_committed_species_use():
    """The allow-list is the data's: every one-word own language of the committed species batches, and no other."""
    used = {
        language["name_en"]
        for path in (Path(__file__).resolve().parents[2] / "content" / "open5e" / "species").glob("*.en.json")
        for record in json.loads(path.read_text(encoding="utf-8"))["records"]
        for language in record["draft"]["mechanics"].get("languages_custom", [])
        if " " not in language["name_en"]
    }
    assert set(OWN_LANGUAGE_WORDS) == used


def test_you_can_speak_outside_the_languages_trait_is_no_language_list():
    record = copy.deepcopy(SPECIES["toh_malkin"])
    record["traits"].append({"name": "Odd", "desc": "You can speak only a few words of the maddening tongue."})
    assert read_species(record)["mechanics"]["languages"] == []


def test_a_skill_fragment_not_read_is_unmappable():
    record = with_trait(SPECIES["toh_malkin"], "Curiously Clever", "You have proficiency in the Swimming skill.")
    with pytest.raises(Unmappable, match="skill proficiency not read"):
        read_species(record)


def test_typographic_apostrophes_match_the_anchored_phrases():
    assert read_uses("Once you use this feature, you can’t use it again until you finish a long rest.") == {
        "count": 1,
        "per": "long",
    }


def test_a_child_whose_parent_turns_out_a_reprint_is_not_imported(tmp_path: Path):
    reprint = variant(SPECIES["toh_catfolk"], "kp_catfolk", "kp")
    child = variant(
        SPECIES["toh_malkin"], "kp_kitten", "kp", name="Kitten", subspecies_of="kp_catfolk", desc="A small cat."
    )
    outcomes, out = run2(tmp_path, species=[SPECIES["toh_catfolk"], reprint, child])
    by_key = {outcome.key: outcome for outcome in outcomes}
    assert by_key["kp_catfolk"].status == "skipped-dup"
    assert by_key["kp_kitten"].status == "unmappable"
    assert by_key["kp_kitten"].reason.startswith("its parent `kp_catfolk` is not imported: a reprint of `toh_catfolk`")
    assert not (out / "species" / "kp-001.en.json").exists()


def test_a_compact_name_two_spells_share_is_no_ref():
    book = SpellBook({"blood bound": "deepm_a", "bloo dbound": "deepm_b"})
    assert book.ref("Blood Bound") == {"open5e": "deepm_a"}  # the name as it is still finds its spell
    assert book.ref("Bloodbound") is None  # «bloodbound» is both: reported as missing


def test_a_spell_table_under_another_feature_name_is_a_prepared_spell_list():
    """Grove Warden's spells are in «Grove Warden Magic», a ranger feature at 3rd level, not in «… Spells»."""
    draft, _ = map_subclass(CLASSES["toh_grove-warden"], SpellBook({}))
    spells = draft["data"]["subclass_spells"]
    assert spells["mode"] == "prepared"
    assert spells["by_level"] == {
        "3": [{"name_en": "Entangle"}],
        "5": [{"name_en": "Branding Smite"}],
        "9": [{"name_en": "Speak with Plants"}],
        "13": [{"name_en": "Hallucinatory Terrain"}],
        "17": [{"name_en": "Animate Objects"}],
    }
    magic = next(feature for feature in draft["features"] if feature["name"] == "Grove Warden Magic")
    assert magic["level"] == 3 and "| Ranger Level" in magic["text_uk"]  # its prose and table stay text too


def test_a_spell_list_table_not_read_is_a_remark(tmp_path: Path):
    record = variant(CLASSES["tdcs_blood-domain"], "tdcs_blood-magic", "tdcs", name="Blood Magic Domain")
    for feature in record["features"]:
        if "Spells" in feature["name"]:
            feature["name"] = "Blood Magic"
            feature["desc"] = "| Cleric Level | Spells | Notes |\n|---|---|---|\n| 1st | *sleep* | x |"
    outcomes, out = run2(tmp_path, classes=[record])
    assert outcomes[0].status == "mapped", outcomes[0].reason
    assert "subclass_spells" not in batch(out, "subclass/tdcs-001.en.json")[0]["draft"]["data"]
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "## Imported with a remark (1)" in report
    assert "- `tdcs_blood-magic` Blood Magic Domain: a spell table not read, left in the text: «Blood Magic»" in report


def test_a_spellcasting_progression_table_is_no_spell_list(tmp_path: Path):
    """Underfoot's «Spellcasting Ability» has a `Rogue Level | Cantrips Known | Spells Known | 1st …` table."""
    record = variant(CLASSES["tdcs_blood-domain"], "tdcs_progression", "tdcs", name="Progression Domain")
    record["features"] = [f for f in record["features"] if "Spells" not in f["name"]]
    record["features"].append(
        {
            "name": "Spellcasting Ability",
            "desc": "| Rogue Level | Cantrips Known | Spells Known |\n|---|---|---|\n| 3rd | 3 | 3 |",
            "gained_at": [],
        }
    )
    outcomes, out = run2(tmp_path, classes=[record])
    assert outcomes[0].status == "mapped", outcomes[0].reason
    assert outcomes[0].remark == ""
    assert "subclass_spells" not in batch(out, "subclass/tdcs-001.en.json")[0]["draft"]["data"]


# --- owner decision 2026-12-01: Open5e's defaults for three Tome of Heroes families -------------------------------


def own(*names: str) -> list[dict]:
    return [{"name_en": name, "name_uk": name} for name in names]


def hinted(*hints: str) -> list[dict]:
    return [{"count": 1, "text_uk": hint, "text_en": hint} for hint in hints]


@pytest.mark.parametrize(
    ("key", "languages", "own_languages", "picks"),
    [
        ("toh_darakhul", ["common"], own("Darakhul"), hinted("a language associated with your Heritage Subrace")),
        ("toh_gearforged", ["common"], own("Machine Speech"), hinted("a language associated with your Race Chassis")),
        ("toh_mushroomfolk", [], own("Mushroomfolk"), None),  # «your choice of Common or Undercommon»: an effect
    ],
)
def test_a_family_whose_subraces_never_state_its_numbers_takes_open5es_defaults(
    key: str, languages: list, own_languages: list, picks: list | None
):
    """Owner decision 2026-12-01 and Task 8c (dnd 528a87b): the language left to the subrace is a hinted pick with the
    book's words; Darakhul, Machine Speech and Mushroomfolk are the species' own languages."""
    draft, parent = map_species(SPECIES[key])

    mechanics = draft["mechanics"]
    assert parent is None
    assert (mechanics["size"], mechanics["speed"]) == (["medium"], 30)
    assert (draft["data"]["size"], draft["data"]["speed"]) == ("medium", 30)
    assert (mechanics["languages"], mechanics["languages_any_standard"]) == (languages, 0)
    assert (mechanics["languages_custom"], mechanics.get("languages_custom_any")) == (own_languages, picks)


def test_a_hint_the_species_text_does_not_say_is_unmappable():
    record = with_trait(SPECIES["toh_darakhul"], "Languages", "You can speak, read, and write Common and Darakhul.")
    with pytest.raises(Unmappable, match="language hint not in the text: «a language associated with your Heritage"):
        map_species(record)


def test_open5es_defaults_never_override_what_the_traits_state():
    stated = with_trait(SPECIES["toh_mushroomfolk"], "Size", "Your size is Small.")
    assert map_species(stated)[0]["mechanics"]["size"] == ["small"]
    other = with_trait(SPECIES["toh_catfolk"], "Languages", "You can speak, read, and write Common, Machine Speech.")
    with pytest.raises(Unmappable, match="language not read: «Machine Speech»"):
        map_species(other)  # the defaults are the three families', no other species'


def test_a_misspelt_ability_open5es_own_data_confirms_is_read():
    heritage = species("toh_acid-cap")
    heritage["traits"] = [
        {**trait, "desc": "Your Wisdon score increases by 2."} if trait["name"] == "Ability Score Increase" else trait
        for trait in heritage["traits"]
    ]
    assert read_species(heritage)["mechanics"]["ability_fixed"] == {"wis": 2}


def test_the_hand_fixes_checked_against_the_traits_are_kept():
    traits = " ".join(trait["desc"] for trait in SPECIES["toh_alseid"]["traits"])
    assert "proficiency with spears and shortbows" in traits
    assert map_species(SPECIES["toh_alseid"])[0]["mechanics"]["weapon_proficiencies"] == ["spear", "shortbow"]
    traits = " ".join(trait["desc"] for trait in SPECIES["toh_far-touched"]["traits"])
    assert "You know the vicious mockery cantrip" in traits
    assert map_species(SPECIES["toh_far-touched"])[0]["mechanics"]["shared_cantrips"] == ["vicious mockery"]


# --- wave 3: backgrounds ------------------------------------------------------

BACKGROUNDS = {
    record["key"]: record
    for record in json.loads((FIXTURES.parent / "open5e_backgrounds.json").read_text(encoding="utf-8"))
}
#: dnd's names the 13 A5E backgrounds share (constraints): imported as «<Name> (A5E)».
A5E_SAME_NAMES = (
    *("Acolyte", "Charlatan", "Criminal", "Entertainer", "Folk Hero", "Gambler", "Hermit", "Noble", "Outlander"),
    *("Sage", "Sailor", "Soldier", "Urchin"),
)


def background(source: str, **changes) -> dict:
    return {**copy.deepcopy(BACKGROUNDS[source]), **changes}


def with_benefit(record: dict, kind: str, desc: str) -> dict:
    """`record` with the desc of its benefit of type `kind` replaced."""
    changed = copy.deepcopy(record)
    for item in changed["benefits"]:
        if item["type"] == kind:
            item["desc"] = desc
    return changed


def benefit_desc(key: str, kind: str) -> str:
    return next(item["desc"] for item in BACKGROUNDS[key]["benefits"] if item["type"] == kind)


def test_court_servant_maps_its_skills_language_and_feature_and_keeps_the_tool_choice_out_of_the_fields():
    record = BACKGROUNDS["toh_court-servant"]
    reading = read_benefits(record["benefits"])
    assert reading.unread == ()
    assert reading.choices == (Choice("tool", 1, reading.choices[0].options),)
    assert "smith's tools" in reading.choices[0].options

    draft = map_background(record, "toh")

    assert draft["name_en"] == draft["name_uk"] == "Court Servant"
    assert draft["data"] == {"feature": "Servant's Invisibility"}
    assert draft["features"] == []
    assert draft["mechanics"] == {
        "name_en": "Court Servant",
        "source_id": "toh",
        "edition": "classic",
        "skill_proficiencies": ["history", "insight"],
        "skill_any": 0,
        "tool_proficiencies": [],  # the narrowed tool pick is an effect (Task 6), never a field
        "tools_any": 0,
        "languages": [],
        "languages_any_standard": 1,
        "feature": "Servant's Invisibility",
        "starting_equipment": [
            {
                "_": [
                    {"equipment_type": "toolArtisan", "quantity": 1},
                    {"special": "unique piece of jewelry", "text_uk": "unique piece of jewelry", "quantity": 1},
                    {"item": "fine clothes", "quantity": 1},
                    {"special": "handcrafted pipe", "text_uk": "handcrafted pipe", "quantity": 1},
                    {"item": "pouch", "quantity": 1},
                    {"money": {"gp": 20}},
                ]
            }
        ],
    }


def test_background_mechanics_hold_exactly_the_contracts_background_fields():
    contract = json.loads((repo_contract_dir() / "mechanics-format.json").read_text(encoding="utf-8"))
    required = contract["files"]["origin"]["required_background"]
    for key in ("toh_court-servant", "a5e-ag_acolyte", "tdcs_elemental-warden"):
        document = BACKGROUNDS[key]["document"]["key"]
        assert list(map_background(BACKGROUNDS[key], document)["mechanics"]) == required


@pytest.mark.parametrize(
    ("key", "any_standard", "picks"),
    [
        ("a5e-ddg_dungeon-robber", 0, [{"count": 6, "text": "any six languages, three of them no longer spoken"}]),
        ("a5e-gpg_haunted", 1, [{"count": 1, "text": "the spirit's native language"}]),
        ("toh_monstrous-adoptee", 0, [{"count": 1, "text": "typically your adopted parents' language (if any)"}]),
    ],
)
def test_a_language_pick_the_book_hints_at_is_the_backgrounds_hinted_pick(key: str, any_standard: int, picks: list):
    """dnd 528a87b: «Any six (three of them no longer spoken)», «…, one of which is the spirit's native language»,
    «…, typically your adopted parents' language» are `languages_custom_any` (the English in `text_uk` too, R8),
    right after `languages_any_standard`; no language choice is left for the effects."""
    record = BACKGROUNDS[key]
    mechanics = map_background(record, record["document"]["key"])["mechanics"]
    expected = [{"count": pick["count"], "text_uk": pick["text"], "text_en": pick["text"]} for pick in picks]
    assert (mechanics["languages_any_standard"], mechanics["languages_custom_any"]) == (any_standard, expected)
    fields = list(mechanics)
    assert fields[fields.index("languages_any_standard") + 1] == "languages_custom_any"
    assert "languages_custom" not in mechanics
    assert all(choice.category != "language" for choice in read_benefits(record["benefits"]).choices)


def test_background_text_is_its_desc_then_each_benefit_in_open5es_order_then_the_choice_by_the_book():
    record = BACKGROUNDS["toh_court-servant"]
    text = map_background(record, "toh")["text_uk"]
    assert text.startswith(record["desc"].split("\r\n")[0].strip())
    assert "\r" not in text
    names = [item["name"] for item in record["benefits"]]
    positions = [text.index(f"\n\n**{name}:** ") for name in names]
    assert positions == sorted(positions)
    assert "\n\n**Tool Proficiencies:** One artisan's tools set of your choice" in text
    assert "\n\n**Equipment:** A set of artisan's tools of your choice, a unique piece of jewelry" in text
    assert text.endswith("\n\n**Choice by the book:** one tool from artisan's tools.")


def test_a_background_with_nothing_narrowed_has_no_choice_by_the_book_line():
    text = map_background(BACKGROUNDS["toh_trophy-hunter"], "toh")["text_uk"]
    assert "Choice by the book" not in text


def test_an_a5e_background_reads_a5es_skills_and_keeps_its_increase_out_of_the_fields():
    draft = map_background(BACKGROUNDS["a5e-ag_acolyte"], "a5e-ag")
    mechanics = draft["mechanics"]
    assert draft["name_en"] == "Acolyte"  # the rename is `_map_one`'s, where dnd's names are known
    assert (mechanics["feature"], draft["data"]) == (None, {"feature": None})
    assert mechanics["skill_proficiencies"] == ["religion"]
    assert mechanics["languages_any_standard"] == 1
    assert "ability_fixed" not in mechanics and "ability_choice" not in mechanics  # effects (Task 6)
    assert draft["text_uk"].endswith(
        "\n\n**Choice by the book:** one skill from Insight or Persuasion; +1 to Wisdom and +1 to one other ability "
        "score."
    )


def test_an_a5e_skill_dnd_adds_with_the_pin_is_a_field():
    """A5E's Noble: «Culture, History, and either Animal Handling or Persuasion». `culture` is dnd's skill since
    38c3b77, pinned with dnd 2a1ff49."""
    draft = map_background(BACKGROUNDS["a5e-ag_noble"], "a5e-ag")
    assert draft["mechanics"]["skill_proficiencies"] == ["culture", "history"]
    assert draft["text_uk"].endswith(
        "\n\n**Choice by the book:** one skill from Animal Handling or Persuasion; one tool from gaming sets; +1 to "
        "Strength and +1 to one other ability score."
    )


def test_a5e_background_dnd_has_the_name_of_is_imported_as_name_a5e(tmp_path: Path):
    outcomes, out = run(tmp_path, backgrounds=[BACKGROUNDS["a5e-ag_acolyte"]])
    (outcome,) = outcomes
    assert outcome.status == "mapped", outcome.reason
    assert outcome.name == "Acolyte (A5E)" == "Acolyte" + A5E_RENAMED_SUFFIX
    assert outcome.note.startswith("dnd-sheet has a background named 'Acolyte'")
    (record,) = batch(out, "background/a5e-ag-001.en.json")
    draft = record["draft"]
    assert (record["kind"], record["source_key"]) == ("background", "a5e-ag_acolyte")
    assert draft["name_en"] == draft["name_uk"] == draft["mechanics"]["name_en"] == "Acolyte (A5E)"
    assert record["source"]["url"] == "https://open5e.com/backgrounds/a5e-ag_acolyte"
    assert "**Choice by the book:** one skill from Insight or Persuasion" in draft["text_uk"]
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "- `a5e-ag_acolyte` Acolyte (A5E): dnd-sheet has a background named 'Acolyte'" in report


def test_only_an_a5e_background_is_renamed_any_other_dnd_name_is_skipped(tmp_path: Path):
    sage = background("toh_court-servant", key="toh_sage", name="Sage")
    outcomes, _ = run(tmp_path, backgrounds=[sage, BACKGROUNDS["a5e-ag_artisan"]])
    by_key = {outcome.key: outcome for outcome in outcomes}
    assert (by_key["toh_sage"].status, by_key["toh_sage"].reason) == (
        "skipped-dnd",
        "dnd-sheet has a background named 'Sage'",
    )
    assert (by_key["a5e-ag_artisan"].name, by_key["a5e-ag_artisan"].note) == ("Artisan", "")


def test_a_background_without_benefits_is_unmappable(tmp_path: Path):
    with pytest.raises(Unmappable, match=r"^no benefits$"):
        map_background(BACKGROUNDS["tdcs_fate-touched"], "tdcs")  # its only benefit is its feature
    with pytest.raises(Unmappable, match=r"^no benefits$"):
        map_background(background("toh_court-servant", benefits=[]), "toh")
    outcomes, _ = run(tmp_path, backgrounds=[BACKGROUNDS["tdcs_fate-touched"]])
    assert (outcomes[0].status, outcomes[0].reason) == ("unmappable", "no benefits")


def test_a_benefit_not_read_makes_the_background_unmappable_with_its_text(tmp_path: Path):
    unread = "Your choice of one from Thieves' Tools, Forgery Kit, or a gaming set"
    record = with_benefit(BACKGROUNDS["toh_court-servant"], "skill_proficiency", unread)
    with pytest.raises(Unmappable, match=re.escape(f"benefit not read: «{unread}»")):
        map_background(record, "toh")
    outcomes, out = run(tmp_path, backgrounds=[record])
    assert outcomes[0].status == "unmappable"
    assert not (out / "background").exists() or not list((out / "background").glob("*.en.json"))


def test_open5es_scoundrel_is_a_reprint_of_tome_of_heroes(tmp_path: Path):
    outcomes, _ = run(tmp_path, backgrounds=[BACKGROUNDS["open5e_scoundrel"], BACKGROUNDS["toh_scoundrel"]])
    by_key = {outcome.key: outcome for outcome in outcomes}
    assert by_key["toh_scoundrel"].status == "mapped", by_key["toh_scoundrel"].reason
    assert by_key["open5e_scoundrel"].status == "skipped-dup"
    assert by_key["open5e_scoundrel"].reason.startswith("a reprint of `toh_scoundrel` (toh)")


def test_the_srds_backgrounds_are_not_read(tmp_path: Path):
    srd = [record for key, record in BACKGROUNDS.items() if key.startswith(("srd_", "srd-2024_"))]
    assert len(srd) == 5
    outcomes, _ = run(tmp_path, backgrounds=[*srd, BACKGROUNDS["toh_court-servant"]])
    assert [outcome.key for outcome in outcomes] == ["toh_court-servant"]


def test_background_batches_hold_20_records(tmp_path: Path):
    many = [background("toh_court-servant", key=f"toh_servant-{n:02d}", name=f"Servant {n:02d}") for n in range(21)]
    _, out = run(tmp_path, backgrounds=many)
    assert len(batch(out, "background/toh-001.en.json")) == 20
    assert len(batch(out, "background/toh-002.en.json")) == 1


def test_mapping_the_backgrounds_twice_gives_the_same_bytes(tmp_path: Path):
    outcomes, out = run(tmp_path, backgrounds=list(BACKGROUNDS.values()))
    assert len(outcomes) == 53  # the 58 records but the SRDs' five
    by_key = {outcome.key: outcome for outcome in outcomes}
    assert (by_key["tdcs_fate-touched"].status, by_key["tdcs_fate-touched"].reason) == ("unmappable", "no benefits")
    renamed = sorted(outcome.name for outcome in outcomes if outcome.name.endswith(A5E_RENAMED_SUFFIX))
    assert renamed == sorted(f"{name}{A5E_RENAMED_SUFFIX}" for name in A5E_SAME_NAMES)
    assert list(out.glob("background/*.en.json"))
    before = {path: path.read_bytes() for path in out.rglob("*") if path.is_file()}
    run_map(tmp_path / "raw", out, FIXTURES / "dnd_names.json")
    assert {path: path.read_bytes() for path in out.rglob("*") if path.is_file()} == before


def test_the_fixtures_backgrounds_map_51_and_pass_the_pinned_contract(tmp_path: Path):
    """Every mapped record went through the real builder and the contract (dnd 2a1ff49: Culture, Engineering,
    Thieves' Cant, starting_equipment's shape with `text_uk` on `special`), else it would be unmappable."""
    outcomes, _ = run(tmp_path, backgrounds=list(BACKGROUNDS.values()))
    mapped = Counter(outcome.document for outcome in outcomes if outcome.status == "mapped")
    assert mapped == {"toh": 19, "tdcs": 4, "open5e": 1, "a5e-ag": 21, "a5e-ddg": 4, "a5e-gpg": 2}
    others = {outcome.key: outcome.status for outcome in outcomes if outcome.status != "mapped"}
    assert others == {"tdcs_fate-touched": "unmappable", "open5e_scoundrel": "skipped-dup"}


# BACKGROUND_FIXES: exact book readings dnd can name, each checked against the benefit's own text.


def dnd_items() -> set[str]:
    """dnd's item names as its backgrounds write them: lowercase, `Clothes, common` also as `common clothes`."""
    names = set()
    for pinned in json.loads(DND_NAMES.read_text(encoding="utf-8"))["item"]:
        name = pinned.replace("’", "'").casefold()
        names.add(name)
        if inverted := re.fullmatch(r"([^,(]+), ([^(]+?)( \(.*\))?", name):
            names.add(f"{inverted[2]} {inverted[1]}{inverted[3] or ''}")
    return names


def fixed_equipment(key: str) -> list[dict]:
    document = BACKGROUNDS[key]["document"]["key"]
    return map_background(BACKGROUNDS[key], document)["mechanics"]["starting_equipment"]


def items_of(equipment: list[dict]) -> list[str]:
    return [entry["item"] for group in equipment for option in group.values() for entry in option if "item" in entry]


def test_every_background_fix_overrides_only_reading_fields_and_names_dnds_items():
    fields = set(read_benefits([]).__dataclass_fields__)
    items = dnd_items()
    for key, fix in BACKGROUND_FIXES.items():
        assert key in BACKGROUNDS
        assert set(fix) <= fields, key
        for name in items_of(fix.get("equipment", [])):
            assert name in items, (key, name)


def test_a5e_acolytes_holy_symbol_is_an_amulet_or_a_reliquary():
    assert "Holy symbol (amulet or reliquary)" in benefit_desc("a5e-ag_acolyte", "equipment")
    assert fixed_equipment("a5e-ag_acolyte") == [
        {"_": [{"item": "common clothes", "quantity": 1}, {"item": "robes", "quantity": 1}]},
        {"a": [{"item": "amulet", "quantity": 1}], "b": [{"item": "reliquary", "quantity": 1}]},
        {
            "a": [{"special": "prayer book", "text_uk": "prayer book", "quantity": 1}],
            "b": [{"special": "prayer wheel", "text_uk": "prayer wheel", "quantity": 1}],
            "c": [{"special": "prayer beads", "text_uk": "prayer beads", "quantity": 1}],
        },
    ]


def test_trophy_hunters_donkey_or_mule_with_bit_and_bridle_are_dnds_items():
    assert "A donkey or mule with bit and bridle" in benefit_desc("toh_trophy-hunter", "equipment")
    assert fixed_equipment("toh_trophy-hunter") == [
        {
            "_": [
                {"item": "donkey or mule", "quantity": 1},
                {"item": "bit and bridle", "quantity": 1},
                {
                    "special": "cold-weather or warm-weather clothes",
                    "text_uk": "cold-weather or warm-weather clothes",
                    "quantity": 1,
                },
                {"item": "pouch", "quantity": 1},
                {"money": {"gp": 5}},
            ]
        }
    ]


def test_elemental_wardens_hunting_gear_is_a_shortbow_and_20_arrows_or_a_hunting_trap():
    assert "hunting gear (a shortbow with 20 arrows, or a hunting trap)" in benefit_desc(
        "tdcs_elemental-warden", "equipment"
    )
    assert fixed_equipment("tdcs_elemental-warden") == [
        {
            "_": [
                {"item": "staff", "quantity": 1},
                {"item": "traveler's clothes", "quantity": 1},
                {"item": "pouch", "quantity": 1},
                {"money": {"gp": 10}},
            ]
        },
        {
            "a": [{"item": "shortbow", "quantity": 1}, {"item": "arrows (20)", "quantity": 1}],
            "b": [{"item": "hunting trap", "quantity": 1}],
        },
    ]


def test_farmers_mule_with_saddlebags_is_a_mule_and_dnds_saddlebags():
    assert "mule with saddlebags" in benefit_desc("a5e-ag_farmer", "equipment")
    assert fixed_equipment("a5e-ag_farmer") == [
        {
            "_": [
                {"item": "common clothes", "quantity": 1},
                {"item": "shovel", "quantity": 1},
                {"special": "mule", "text_uk": "mule", "quantity": 1},
                {"item": "saddlebags", "quantity": 1},
                {"special": "5 Supply (rations)", "text_uk": "5 Supply (rations)", "quantity": 1},
            ]
        }
    ]


def test_dnds_background_names_are_pinned():
    pinned = json.loads(DND_NAMES.read_text(encoding="utf-8"))["background"]
    assert set(A5E_SAME_NAMES) <= set(pinned)
    assert "Scoundrel" not in pinned and "Con Artist" not in pinned


# --- the A5E SRD's fill of the a5e-ag spells (owner-side ruling, 2026-12-05) -----------------------------------------

FILL = {
    "name": "Fireball",
    "page": 59,
    "target": None,
    "area": "20-foot radius sphere",
    "saving_throw": "Dexterity halves",
    "material_text": "bat guano and a made-up ruby worth at least 50 gold, consumed by the spell",
    "material_cost": 50,
    "material_consumed": True,
    "classes": ["sorcerer", "wizard"],
}
MATERIAL = ("material_specified", "material_cost", "material_consumed")


def test_the_target_area_and_save_lines_open_the_text_as_bold_run_ins():
    lines = {"target": "One creature", "area": None, "saving_throw": "Wisdom  negates"}
    assert header_paragraph(lines) == "**Target:** One creature\n**Saving Throw:** Wisdom negates"
    assert header_paragraph({"target": None}) is None


def test_the_fill_completes_the_text_and_the_material_and_nothing_else():
    record = {**MADE_UP_FIREBALL, "material": True, "material_specified": "", "material_cost": None}
    filled = with_pdf_fill(record, FILL)
    assert filled["desc"] == (
        "**Area:** 20-foot radius sphere\n**Saving Throw:** Dexterity halves\n\n"
        "A made-up burst: each creature takes 5d6 fire damage."
    )
    assert [filled[key] for key in MATERIAL] == [FILL["material_text"], "50.00", True]
    unchanged = {key: value for key, value in record.items() if key not in ("desc", *MATERIAL)}
    assert {key: value for key, value in filled.items() if key not in ("desc", *MATERIAL)} == unchanged
    assert map_spell(filled)["data"]["components"] == f"V, S, M ({FILL['material_text']})"  # priced, consumed
    # where Open5e has no material component, the PDF's is not added: Open5e's letters stay
    bare = with_pdf_fill({**record, "material": False}, FILL)
    assert [bare[key] for key in MATERIAL] == ["", None, record.get("material_consumed")]


def test_run_completes_a5e_spells_and_takes_the_pdf_classes_only_where_open5e_has_none(tmp_path: Path):
    decisions = {"a5e-ag_fireball": {"name": "Fireball", "take": True, "reason": "5d6 fire, not 8d6 (made up)"}}
    riposte = SPELLS["a5e-ag_arcane-riposte"]  # no v2 classes, no v1 list in this run
    blood = SPELLS["deepm_blood-armor"]  # another document: never filled
    fill = {
        "a5e-ag_fireball": FILL,
        "a5e-ag_arcane-riposte": {**FILL, "area": None, "saving_throw": None, "classes": ["bard", "paladin"]},
        "deepm_blood-armor": {**FILL, "classes": ["druid"]},
    }
    outcomes, out = run(tmp_path, a5e_spells=decisions, a5e_fill=fill, spells=[MADE_UP_FIREBALL, riposte, blood])
    by_key = {o.key: o for o in outcomes}
    text = by_key["a5e-ag_fireball"].record["draft"]["text_uk"]
    assert text.startswith("**Area:** 20-foot radius sphere\n**Saving Throw:** Dexterity halves\n\n")
    assert by_key["a5e-ag_arcane-riposte"].record["draft"]["data"]["classes"] == ["bard", "paladin"]
    assert by_key["a5e-ag_arcane-riposte"].classes_from == "a5e srd"
    report = (out / "report.md").read_text(encoding="utf-8")
    section = report.split("## Spell classes from Open5e v1", 1)[1].split("\n## ", 1)[0]
    assert "| a5e-ag | 2 | 0 | 0 | 0 | 2 | 0 |" in section


def test_the_committed_fill_is_the_a5e_ag_spells_and_every_a5e_spell_batch_has_classes():
    """`tools/open5e/a5e_spell_fill.json` (`tools.a5esrd.spell_fill`) names Open5e `a5e-ag` keys only; no A5E spell
    is imported without classes (A5E's Herald is the Paladin; the PDF's classes where Open5e has none)."""
    fill = json.loads(
        (Path(__file__).resolve().parents[2] / "tools" / "open5e" / "a5e_spell_fill.json").read_text("utf-8")
    )
    assert len(fill) == 370 and all(key.startswith("a5e-ag_") for key in fill)
    assert all(entry["classes"] for entry in fill.values())
    for path in sorted((OUT_DIR / "spell").glob("a5e-*.en.json")):
        for record in json.loads(path.read_text(encoding="utf-8"))["records"]:
            assert record["draft"]["data"]["classes"], record["source_key"]


def test_the_book_s_corrections_replace_open5e_s_fields_text_and_add_its_tables():
    """The book is the source of truth where it and Open5e disagree on a rule (controller's ruling, 2026-12-05)."""
    corrected = {
        **FILL,
        "casting_time": "1 action (rapid) or 8 hours (enlarged)",
        "range": "Same plane",
        "duration": "Until dispelled or the target is broken",
        "components": "VS",
        "text": "The book's burst: each creature takes 5d6 fire damage and is deafened.",
        "higher_level": "The book's scaling.",
        "extras": ["**Table: Bursts**", "| d4 | Burst |\n|---|---|\n| 1 | Small |"],
    }
    filled = with_pdf_fill({**MADE_UP_FIREBALL, "material": True}, corrected)
    assert filled["desc"] == (
        "**Area:** 20-foot radius sphere\n**Saving Throw:** Dexterity halves\n\n"
        "The book's burst: each creature takes 5d6 fire damage and is deafened.\n\n"
        "**Table: Bursts**\n\n| d4 | Burst |\n|---|---|\n| 1 | Small |"
    )
    data = map_spell(filled)["data"]
    assert data["casting_time"] == "1 action (rapid) or 8 hours (enlarged)"  # the book's words
    assert (data["range"], data["duration"]) == ("Same plane", "Until dispelled or the target is broken")
    assert data["components"] == "V, S"  # the book has no material: none
    assert data["at_higher_levels"] == "The book's scaling."
    bonus = with_pdf_fill(MADE_UP_FIREBALL, {"casting_time": "1 bonus action"})
    assert map_spell(bonus)["data"]["casting_time"] == "1 bonus action"
    with pytest.raises(Unmappable, match="unknown casting time"):
        map_spell({**MADE_UP_FIREBALL, "casting_time": "whenever"})
