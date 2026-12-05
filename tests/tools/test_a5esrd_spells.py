"""`tools.a5esrd.spells`: the Dungeon Delver's Guide's spell lists and spell entries → `RawSpell`s, tested on hand-made
lines as the PDF layer gives them; one test reads the cached PDF when it is there (`var/a5esrd/raw/`, git-ignored)."""

import re

import pytest

from tools.a5esrd.parse import Line, Table, Word
from tools.a5esrd.spells import (
    CHAPTER_11,
    DDG,
    RAW_CHAPTER_11,
    RAW_PDF,
    chapter_blocks,
    name_key,
    parse_spells,
    read_chapter_11,
    read_spells,
)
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


def test_the_open5e_record_opens_its_text_with_the_target_area_and_save_lines():
    bolt = parse_spells([*lists(), *thunderbolt()]).spells[0]
    desc = bolt.open5e_record()["desc"]
    assert desc.startswith(
        "**Area:** 20-foot-radius sphere\n**Saving Throw:** Dexterity halves and negates deafness\n\nA peal of thunder"
    )
    assert bolt.description.startswith("A peal of thunder")  # the parse itself keeps them as fields


# --- chapter 11 «Spellcasting» (the Adventurer's Guide's spells) ----------------------------------------------------


def accelerando() -> list[Line]:
    """Chapter 11's layout: a 20-point name, stats at 7 points, wraps hanging at 14, paragraphs at the edge."""
    return [
        line("Spells", size=26, page=6),
        line("Accelerando", size=20, page=6),
        line("*4th-level (transmutation; enhancement,*", indent=7, page=6),
        line("*movement, sound, time)*", indent=14, page=6),
        line("**Classes:** Bard, herald", indent=7, page=6),
        line("**Casting Time:** 1 action", indent=7, page=6),
        line("**Range:** Short (30 feet)", indent=7, page=6),
        line("**Target:** Up to six willing creatures within 5 feet of", indent=7, page=6),
        line("Each other", indent=14, page=6),  # a hanging wrap, even capitalised
        line("**Components:** V, S, M (licorice worth 25 gold, consumed", indent=7, page=7),
        line("by the spell)", indent=14, page=7),
        line("**Duration:** Concentration (6 rounds)", indent=7, page=7),
        line("**Saving Throw:** Dexterity negates", indent=7, page=7),
        line("You play a complex and quick piece that gets", indent=7, page=7),
        line("faster, and **haste** spreads among the", page=7),  # a word in bold at the edge goes on
        line("targets.", page=7),
        line("**1 Round:** Double Speed.", indent=17, page=7),
        line("**3 Rounds:** Advantage on Dexterity", indent=17, page=7),
        line("saving throws.", indent=17, page=7),
        line("Cast At Higher Levels: You may concentrate 2", indent=7, page=7),
        line("rounds more for each slot level above 4th.", page=7),
        line("**Rare: Agile Accelerando.** A target can escape", indent=7, page=7),
        line("a grapple with its extra action.", indent=14, page=7),
        line("**Arcane Sword**", page=7),  # a name set in the text's bold
        line("*7th-level (evocation; arcane, force)*", indent=7, page=7),
        line("Classes: Wizard", indent=7, page=7),  # a stat set in regular type
        line("**Casting Time:** 1 action", indent=7, page=7),
        line("**Range:** Medium (60 feet)", indent=7, page=7),
        line("**Target:** One creature of Medium or", indent=7, page=7),
        line("Small size", indent=7, page=7),  # a wrap at the stats' indent before Components and Duration
        line("**Components:** V S", indent=7, page=7),
        line("**Duration:** Concentration (1 minute)", indent=7, page=7),
        line("You summon a sword.", indent=7, page=7),
    ]


def test_chapter_11_reads_its_own_layout():
    blocks = chapter_blocks(accelerando(), CHAPTER_11.part, to_end=True)
    parsed = parse_spells(blocks, CHAPTER_11)
    accel, sword = parsed.spells
    assert (accel.name, accel.level, accel.school, accel.tags) == (
        "Accelerando",
        4,
        "transmutation",
        ["enhancement", "movement", "sound", "time"],
    )
    assert accel.stated_classes == ["bard", "herald"]
    assert accel.classes == ["bard", "paladin"]  # A5E's Herald is the Paladin (owner-side ruling, 2026-12-05)
    assert accel.target == "Up to six willing creatures within 5 feet of Each other"
    assert (accel.material_text, accel.material_cost, accel.material_consumed) == (
        "licorice worth 25 gold, consumed by the spell",
        25,
        True,
    )
    assert (accel.duration, accel.concentration, accel.saving_throw) == ("6 rounds", True, "Dexterity negates")
    assert accel.description.split("\n\n") == [
        "You play a complex and quick piece that gets faster, and **haste** spreads among the targets.",
        "**1 Round:** Double Speed.",
        "**3 Rounds:** Advantage on Dexterity saving throws.",
        "**Rare: Agile Accelerando.** A target can escape a grapple with its extra action.",
    ]
    assert accel.higher_levels == "You may concentrate 2 rounds more for each slot level above 4th."
    assert accel.rare_variants == ["Agile Accelerando"]
    assert (sword.name, sword.classes, sword.target) == (
        "Arcane Sword",
        ["wizard"],
        "One creature of Medium or Small size",
    )
    assert (sword.verbal, sword.somatic, sword.material) == (True, True, False)
    assert [remark.what for remark in parsed.remarks] == [
        "its name set in the text's bold: read as a spell's name",
        "«Classes:» set in regular type, read as a stat",
        "components «V S» read as V, S",
    ]


def test_chapter_11_s_slips_are_read_with_a_remark():
    def spell(level_line: str, *stats: str) -> list[Line]:
        return [
            line("Odd Spell", size=20),
            line(f"*{level_line}*", indent=7),
            *(line(stat, indent=7) for stat in stats),
            line("It works.", indent=7),
        ]

    standard = ("**Classes:** Wizard", "**Casting Time:** 1 action", "**Components:** V", "**Duration:** 1 round")
    found = parse_spells(spell("5h-level (abjuration; arcane)", *standard), CHAPTER_11)
    assert found.spells[0].level == 5 and "«5h» read as level 5" in found.remarks[0].what
    found = parse_spells(spell("1st-level conjuration (arcane, utility)", *standard), CHAPTER_11)
    assert found.spells[0].school == "conjuration" and "the school before the parenthesis" in found.remarks[0].what
    found = parse_spells(spell("3rd-level (transformation; time)", *standard), CHAPTER_11)
    assert found.spells[0].school == "transmutation" and "read as «transmutation»" in found.remarks[0].what
    assert parse_spells(spell("3rd-level (evocation; fire)", *standard), CHAPTER_11).spells[0].range == ""
    found = parse_spells(spell("3rd-level (evocation; fire)", *standard, "Saving Throw: Wisdom negates"), CHAPTER_11)
    assert found.spells[0].saving_throw == "Wisdom negates"


def test_the_ddg_layout_is_not_chapter_11_s():
    # the DDG's spells are unchanged by chapter 11's options: a line at the edge in bold opens a paragraph there
    assert DDG.hanging_indent is None and not DDG.bold_names and DDG.lists and not DDG.to_end
    bolt = parse_spells([*lists(), *thunderbolt()]).spells[0]
    assert "**Walls and Ceilings:**" in bolt.description.split("\n\n")[1]


@pytest.mark.skipif(not RAW_CHAPTER_11.exists(), reason="the A5E SRD's chapter 11 PDF is not cached (var/a5esrd/raw/)")
def test_the_cached_chapter_11_gives_370_spells_each_with_classes():
    parsed = read_chapter_11()
    assert len(parsed.spells) == 370
    assert len({spell.name for spell in parsed.spells}) == 370
    assert all(spell.classes for spell in parsed.spells)
    assert not any("not given" in remark.what for remark in parsed.remarks)
    by_name = {spell.name: spell for spell in parsed.spells}
    fireball = by_name["Fireball"]
    assert (fireball.area, fireball.saving_throw, fireball.material_text) == (
        "20-foot radius sphere",
        "Dexterity halves",
        "bat guano and sulfur",
    )
    assert by_name["Find Steed"].classes == ["paladin"]
    assert "Arcane Sword" in by_name and "Guardian of Faith" not in by_name  # the chapter has no Guardian of Faith


def test_chapter_11_reads_tables_and_a_conjured_creature_s_stat_block():
    blocks = [
        line("Odd Swarm", size=20),
        line("*5th-level (conjuration; summoning)*", indent=7),
        line("**Classes:** Druid", indent=7),
        line("**Casting Time:** 1 action", indent=7),
        line("**Components:** V", indent=7),
        line("**Duration:** 1 hour", indent=7),
        line("You call a swarm; roll on the table.", indent=7),
        line("**TABLE: SWARMS**"),
        Table(40, 0, 300.0, (("**D6**", "**SWARM**"), ("1", "Bees")), True),
        Table(41, 0, 80.0, (("2", "Wasps"),), False),  # the table goes on on the next page
        Table(41, 0, 90.0, (("**TABLE: SIZES**", ""), ("**SIZE**", "**HP**"), ("Tiny", "5")), True),
        line("**Rare: Loud Swarm.** It buzzes.", indent=7),
        line("**GROVE SWARM**", indent=2),
        line("TITANIC SWARM OF LARGE", indent=2),
        line("PLANTS", indent=2),
        line("**AC** 16 (natural armor)", indent=7),
        line("**Immunities** charmed, frightened,", indent=7),
        line("grappled, prone", indent=11),
        line("**STR +7 DEX –2 CON +4 INT +0 WIS +0**", indent=2),
        line("**CHA –2**", indent=2),
        line("ACTIONS", indent=2),
        line("**Thrash (all creatures in the swarm’s**", indent=7),
        line("**space).** +12 to hit, 24 (5d6+7) slashing", indent=11),
        line("damage.", indent=11),
    ]
    (spell,) = parse_spells(blocks, CHAPTER_11).spells
    assert spell.description.split("\n\n") == [
        "You call a swarm; roll on the table.",
        "**Table: Swarms**",
        "| d6 | Swarm |\n|---|---|\n| 1 | Bees |\n| 2 | Wasps |",
        "**Table: Sizes**",
        "| Size | HP |\n|---|---|\n| Tiny | 5 |",
        "**Rare: Loud Swarm.** It buzzes.",
        "**GROVE SWARM**",
        "*TITANIC SWARM OF LARGE PLANTS*",
        "**AC** 16 (natural armor)",
        "**Immunities** charmed, frightened, grappled, prone",
        "| STR | DEX | CON | INT | WIS | CHA |\n|---|---|---|---|---|---|\n| +7 | –2 | +4 | +0 | +0 | –2 |",
        "**ACTIONS**",
        "**Thrash (all creatures in the swarm’s space).** +12 to hit, 24 (5d6+7) slashing damage.",
    ]
    # the DDG's layout remarks a table, as before
    remarks = parse_spells([*lists(), *thunderbolt(), Table(46, 1, 600.0, (("a",),), True)]).remarks
    assert any(remark.what.startswith("a table not read") for remark in remarks)


@pytest.mark.skipif(not RAW_CHAPTER_11.exists(), reason="the A5E SRD's chapter 11 PDF is not cached (var/a5esrd/raw/)")
def test_the_cached_chapter_11_reads_its_tables_and_stat_blocks():
    by_name = {spell.name: spell for spell in read_chapter_11().spells}
    assert "| Tiny | 5 | 14 | +6 to hit, 1d4 – 3 damage | 4 | 18 |" in by_name["Animate Objects"].description
    assert by_name["Control Weather"].description.count("**Table: ") == 3
    celestial = by_name["Conjure Celestial"].description
    assert "**CELESTIAL CREATURE**" in celestial and "| +4 | +2 | +3 | +0 | +2 | +4 |" in celestial
    assert "**GROVE SWARM**" in by_name["Forest Army"].description
