"""`tools.a5esrd.spells`: the Dungeon Delver's Guide's spell lists and spell entries → `RawSpell`s, tested on hand-made
lines as the PDF layer gives them; one test reads the cached PDF when it is there (`var/a5esrd/raw/`, git-ignored)."""

import re

import pytest

from tools.a5esrd.parse import Line, Table, Word
from tools.a5esrd.spells import RAW_PDF, chapter_blocks, name_key, parse_spells, read_spells
from tools.open5e.map import map_spell

TOKEN = re.compile(r"\*\*[^*]+\*\*|\*[^*]+\*|\S+")
_top = iter(range(10**6))


def words(markup: str) -> tuple[Word, ...]:
    """`*it*` italic, `**it**` bold (each word inside styled)."""
    found: list[Word] = []
    x = 0.0
    for token in TOKEN.findall(markup):
        style = "B" if token.startswith("**") else "I" if token.startswith("*") and len(token) > 1 else "R"
        for text in (token.strip("*") if style != "R" else token).split(" "):
            found.append(Word(text, style, x + 3, x + 3 + 5 * len(text)))
            x += 3 + 5 * len(text)
    return tuple(found)


def line(markup: str, indent: float = 0, size: float = 11, page: int = 40, column: int = 0) -> Line:
    return Line(page, column, float(next(_top) * 12.6 % 600), indent, size, words(markup))


def lists() -> list[Line]:
    return [
        line("Spell Lists", size=20),
        line("Sorcerer Spells", size=16),
        line("Cantrips", size=14),
        line("**Amber Prince’s Shocking Grasp** (evo):"),
        line("Rare spell. Fire a shocking bolt."),
        line("4th-Level", size=14),
        line("**Thunder Bolt** (evo): Thunder deals damage"),
        line("and deafens."),
        line("Wizard Spells", size=16),
        line("Cantrips", size=14),
        line("**Amber Prince’s Shocking Grasp** (evo):"),
        line("Rare spell. Fire a shocking bolt."),
        line("4th-Level", size=14, column=1),
        line("**Thunder Bolt** (evo): Thunder deals damage", column=1),
        line("and deafens.", column=1),
        line("Bard Spells", size=16, page=41),
        line("4th-Level", size=14, page=41),
        line("**Thunder Bolt** (evo): Thunder deals damage", page=41),
        line("and deafens.", page=41),
    ]


def shocking_grasp() -> list[Line]:
    return [
        line("Shocking Grasp rare spell:", size=16, page=42),
        line("Amber Prince’s Shocking", size=16, page=42),
        line("Grasp", size=16, page=42),
        line("*Cantrip (evocation; affliction, arcane, attack,*", page=42),
        line("*lightning)*", page=42),
        line("**Classes:** Sorcerer, wizard", page=42),
        line("**Casting Time:** 1 action", page=42),
        line("**Range:** 30 feet", page=42),
        line("**Target:** 1 creature", page=42),
        line("**Components:** V, S", page=42),
        line("**Duration:** Instantaneous", page=42),
        line("Electricity arcs from your hand to shock the", page=42),
        line("target. On a hit, you deal 1d8 lightning damage.", page=42),
        line("This spell’s damage increases by", indent=36, page=42),
        line("1d8 when you reach 5th level (2d8).", page=42),
    ]


def thunderbolt() -> list[Line]:
    return [
        line("Thunderbolt", size=16, page=46),
        line("*4th-level (evocation; arcane, attack, nature,*", page=46),
        line("*sound, storm, thunder)*", page=46),
        line("**Classes:** Bard, druid, sorcerer,", page=46),
        line("wizard", page=46),
        line("**Casting Time:** 1 action (ritual)", page=46),
        line("**Range:** Long (120 feet)", page=46),
        line("**Area:** 20-foot-radius sphere", page=46),
        line("**Components:** V, S, M (opal worth at least", page=46),
        line("1,000 gp, consumed by the spell)", page=46),
        line("**Duration:** Concentration (1 minute)", page=46),
        line("**Saving Throw:** Dexterity halves and", page=46),
        line("negates deafness", page=46),
        line("A peal of thunder ripples from a point. Each", page=46),
        line("creature takes 8d6 *thunder* damage.", page=46),
        line("**Walls and Ceilings:** Constructed walls", indent=36, page=46),
        line("take 5d6 bludgeoning damage.", page=46),
        line("1. Squid-like", indent=18, page=46),
        line("2. Translucent worm", indent=18, page=46),
        line("**Cast at Higher Levels.** For every slot level", page=46, column=1),
        line("above 3rd, the damage increases by 1d6.", page=46, column=1),
        line("**Rare: Elvatar’s Thunderous**", page=46, column=1),
        line("**Entrance.** After the spell deals damage, you", page=46, column=1),
        line("can teleport to the center of the area.", page=46, column=1),
        line("**STR DEX CON INT WIS CHA**", page=46, column=1),
        line("18 (+4) 14 (+2) 16 (+3) 12 (+1) 14 (+2) 12", page=46, column=1),
        line("(+1)", page=46, column=1),
        line("**ACTIONS**", page=46, column=1),
        line("**Slam.** *Melee Weapon Attack:* reach 10 ft.", page=46, column=1),
    ]


def test_a_spell_block_reads_into_a_raw_spell_with_its_classes_from_the_lists():
    parsed = parse_spells([*lists(), *shocking_grasp(), *thunderbolt()])
    grasp, bolt = parsed.spells
    assert (grasp.name, grasp.rare, grasp.rare_of, grasp.level, grasp.school) == (
        "Amber Prince’s Shocking Grasp",
        True,
        "Shocking Grasp",
        0,
        "evocation",
    )
    assert grasp.tags == ["affliction", "arcane", "attack", "lightning"]
    assert grasp.classes == ["sorcerer", "wizard"] == grasp.stated_classes
    assert (grasp.verbal, grasp.somatic, grasp.material, grasp.target, grasp.duration) == (
        True,
        True,
        False,
        "1 creature",
        "Instantaneous",
    )
    assert (
        grasp.description
        == "Electricity arcs from your hand to shock the target. On a hit, you deal 1d8 lightning damage."
    )
    assert grasp.higher_levels == "This spell’s damage increases by 1d8 when you reach 5th level (2d8)."

    assert bolt.classes == ["bard", "sorcerer", "wizard"]  # the lists here have no druid
    assert bolt.stated_classes == ["bard", "druid", "sorcerer", "wizard"]
    assert (bolt.casting_time, bolt.ritual, bolt.range, bolt.area) == (
        "1 action",
        True,
        "Long (120 feet)",
        "20-foot-radius sphere",
    )
    assert bolt.material_text == "opal worth at least 1,000 gp, consumed by the spell"
    assert (bolt.material_cost, bolt.material_consumed, bolt.concentration, bolt.duration) == (
        1000,
        True,
        True,
        "1 minute",
    )
    assert bolt.saving_throw == "Dexterity halves and negates deafness"
    assert bolt.higher_levels == "For every slot level above 3rd, the damage increases by 1d6."
    assert bolt.rare_variants == ["Elvatar’s Thunderous Entrance"]
    assert bolt.description.split("\n\n") == [
        "A peal of thunder ripples from a point. Each creature takes 8d6 *thunder* damage.",
        "**Walls and Ceilings:** Constructed walls take 5d6 bludgeoning damage.",
        "1. Squid-like\n2. Translucent worm",
        "**Rare: Elvatar’s Thunderous Entrance.** After the spell deals damage, you can teleport to the center of "
        "the area.",
        "| STR | DEX | CON | INT | WIS | CHA |\n|---|---|---|---|---|---|\n"
        "| 18 (+4) | 14 (+2) | 16 (+3) | 12 (+1) | 14 (+2) | 12 (+1) |",
        "**ACTIONS**",
        "**Slam.** *Melee Weapon Attack:* reach 10 ft.",
    ]
    remarks = {(remark.name, remark.what) for remark in parsed.remarks}
    assert remarks == {
        ("Thunderbolt", "the sorcerer list names it «Thunder Bolt»"),
        ("Thunderbolt", "the wizard list names it «Thunder Bolt»"),
        ("Thunderbolt", "the bard list names it «Thunder Bolt»"),
        ("Thunderbolt", "«Cast at Higher Levels» counts from 'above 3rd' for a level 4 spell (kept as is)"),
        (
            "Thunderbolt",
            "its «Classes:» line (bard, druid, sorcerer, wizard) is not the lists' (bard, sorcerer, wizard); the "
            "lists' kept",
        ),
    }


def test_class_lists_give_classes_levels_and_schools_and_run_across_columns_and_pages():
    entries = parse_spells(lists()).lists
    assert [(e.class_key, e.level, e.name, e.school) for e in entries] == [
        ("sorcerer", 0, "Amber Prince’s Shocking Grasp", "evo"),
        ("sorcerer", 4, "Thunder Bolt", "evo"),
        ("wizard", 0, "Amber Prince’s Shocking Grasp", "evo"),
        ("wizard", 4, "Thunder Bolt", "evo"),
        ("bard", 4, "Thunder Bolt", "evo"),
    ]
    assert entries[0].summary == "Rare spell. Fire a shocking bolt."
    assert entries[1].summary == "Thunder deals damage and deafens."
    assert name_key("Thunder Bolt") == name_key("Thunderbolt")


def test_list_entries_without_a_spell_and_spells_in_no_list_are_remarked():
    parsed = parse_spells([*lists()[:8], *thunderbolt()[:13]])  # no Shocking Grasp entry; Thunderbolt's text missing
    what = {(remark.name, remark.what) for remark in parsed.remarks}
    assert ("Amber Prince’s Shocking Grasp", "in the sorcerer list, but no such spell") in what
    assert ("Thunderbolt", "no rules text") in what
    lone = parse_spells(shocking_grasp())
    assert lone.spells[0].classes == []
    assert any(remark.what == "in no class list" for remark in lone.remarks)


def test_an_unreadable_level_line_or_missing_stats_are_reported_and_the_spell_not_given():
    bad_level = [line("Odd Spell", size=16), line("*Ninth circle (evocation)*"), line("**Classes:** Wizard")]
    parsed = parse_spells(bad_level)
    assert parsed.spells == []
    assert [remark.what for remark in parsed.remarks] == ["level line not read: «Ninth circle (evocation)»; not given"]
    no_duration = [
        line("Odd Spell", size=16),
        line("*1st-level (evocation: arcane)*"),
        line("**Classes:** Wizard"),
        line("**Casting Time:** 1 action"),
        line("**Range:** Self"),
        line("**Components:** V"),
        line("Text."),
    ]
    parsed = parse_spells(no_duration)
    assert parsed.spells == []
    assert [remark.what for remark in parsed.remarks] == [
        "level line «1st-level (evocation: arcane)»: «:» read as «;»",
        "no Duration; not given",
    ]


def test_a_table_and_a_heading_without_a_level_line_are_remarked_not_guessed():
    parsed = parse_spells([line("Wizard Things", size=16), line("Plain text."), Table(40, 0, 1.0, (("a",),), True)])
    assert parsed.spells == []
    assert [remark.what for remark in parsed.remarks] == [
        "a heading with no level line after it: not a spell",
        "a table not read: (('a',),)",
    ]


def test_the_chapter_is_cut_from_its_part_heading_to_the_next_part():
    before, title, inside, after = (
        line("Feats", size=26),
        line("Dungeon Spells", size=26),
        line("Spell Lists", size=20),
        line("Appendix", size=26),
    )
    assert chapter_blocks([before, title, inside, after]) == [inside]
    assert chapter_blocks([before]) == []


def test_a_raw_spell_is_an_open5e_record_the_spell_mapper_reads():
    bolt = parse_spells([*lists(), *thunderbolt()]).spells[0]
    record = bolt.open5e_record()
    assert record["key"] == "a5e-ddg_thunderbolt"
    assert record["range_text"] == "120 feet"
    assert record["casting_time"] == "action"
    assert record["material_cost"] == "1000.00"
    draft = map_spell(record)
    data = draft["data"]
    assert data["classes"] == ["bard", "sorcerer", "wizard"]
    assert data["range"] == "120 feet"
    assert data["components"] == "V, S, M (opal worth at least 1,000 gp, consumed by the spell)"
    assert data["duration"] == "Concentration, up to 1 minute"
    assert data["at_higher_levels"] == "For every slot level above 3rd, the damage increases by 1d6."


@pytest.mark.skipif(not RAW_PDF.exists(), reason="the DDG PDF is not cached (var/a5esrd/raw/)")
def test_the_cached_pdf_gives_the_13_spells_with_classes_from_the_lists():
    parsed = read_spells()
    assert [spell.name for spell in parsed.spells] == [
        "Amber Prince’s Shocking Grasp",
        "Antimagic Zone",
        "Arcane Mirror",
        "Awaken Portal",
        "Conjure Aberration",
        "Escape",
        "Invisible Object",
        "Magic Map",
        "Metabolic Stasis",
        "Ravaging Roots",
        "Skeletal Hands",
        "Stonesense",
        "Thunderbolt",
    ]
    assert all(spell.classes == sorted(spell.stated_classes) for spell in parsed.spells)
    assert {spell.name for spell in parsed.spells if spell.rare} == {"Amber Prince’s Shocking Grasp"}
    assert not any("not read" in remark.what or "not given" in remark.what for remark in parsed.remarks)
