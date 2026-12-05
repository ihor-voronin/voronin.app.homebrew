"""`tools.a5esrd.spell_fill`: what the A5E SRD's spell chapter gives Open5e's `a5e-ag` spells, on made-up records;
the committed fill is checked against the PDF when it is cached (`var/a5esrd/raw/`, git-ignored)."""

import dataclasses
import json

import pytest

from tools.a5esrd import spell_fill
from tools.a5esrd.spell_dedupe import RAW
from tools.a5esrd.spell_fill import (
    KEPT_TEXT,
    PDF_TEXT,
    Parts,
    corrections,
    disagreements,
    fill_of,
    match,
    parts,
    report,
    run,
)
from tools.a5esrd.spells import RAW_CHAPTER_11, ParsedSpells, RawSpell, Remark
from tools.open5e.common import A5E_SPELL_FILL


def pdf_spell(**changes) -> RawSpell:
    """A made-up chapter-11 spell as `tools.a5esrd.spells` gives it."""
    spell = RawSpell(
        name="Spark’s Burst",
        page=99,
        level=1,
        school="evocation",
        tags=["arcane"],
        rare=False,
        rare_of=None,
        classes=["paladin", "wizard"],
        stated_classes=["herald", "wizard"],
        casting_time="1 action",
        ritual=False,
        range="Medium (60 feet)",
        target=None,
        area="10-foot cube",
        saving_throw="Dexterity halves",
        verbal=True,
        somatic=True,
        material=True,
        material_text="a ruby worth at least 50 gold, consumed by the spell",
        material_cost=50,
        material_consumed=True,
        duration="1 minute",
        concentration=True,
        description="Sparks deal 2d6 lightning damage.\n\n**Rare: Big Sparks.** They deal 9d9 more.",
        higher_levels="The damage increases by 1d6 for each slot level above 1st.",
    )
    return dataclasses.replace(spell, **changes)


def open5e_record(**changes) -> dict:
    record = {
        "key": "a5e-ag_sparks-burst",
        "name": "Spark's Burst",
        "level": 1,
        "school": {"name": "Evocation", "key": "evocation"},
        "casting_time": "action",
        "range_text": "60 feet",
        "duration": "1 minute",
        "concentration": True,
        "ritual": False,
        "verbal": True,
        "somatic": True,
        "material": True,
        "desc": "Sparks deal 2d6 lightning damage.",
        "higher_level": "The damage increases by 1d6 for each slot level above 1st.",
    }
    return record | changes


def test_spells_match_by_name_and_the_rest_is_listed_on_each_side():
    other = open5e_record(key="a5e-ag_glow", name="Glow")
    found = match([pdf_spell(), pdf_spell(name="Only Here")], [open5e_record(), other])
    assert [(key, spell.name) for key, _, spell in found.pairs] == [("a5e-ag_sparks-burst", "Spark’s Burst")]
    assert [spell.name for spell in found.pdf_only] == ["Only Here"]
    assert [record["key"] for record in found.open5e_only] == ["a5e-ag_glow"]


LACKED = {
    "name": "Spark’s Burst",
    "page": 99,
    "target": None,
    "area": "10-foot cube",
    "saving_throw": "Dexterity halves",
    "material_text": "a ruby worth at least 50 gold, consumed by the spell",
    "material_cost": 50,
    "material_consumed": True,
    "classes": ["paladin", "wizard"],
}
NO_CORRECTION = {
    "casting_time": None,
    "range": None,
    "duration": None,
    "components": None,
    "text": None,
    "higher_level": None,
    "extras": [],
}


def test_the_fill_is_what_open5e_lacks():
    assert fill_of(pdf_spell()) == LACKED | NO_CORRECTION
    assert fill_of(pdf_spell(), open5e_record()) == LACKED | NO_CORRECTION  # agreeing: nothing corrected


def test_the_book_corrects_casting_time_range_duration_and_component_letters():
    book = pdf_spell(
        casting_time="1 action (rapid) or 8 hours (enlarged)",
        range="Special (500 miles)",
        duration="Until dispelled or broken",
        verbal=False,
    )
    found = fill_of(book, open5e_record())
    assert {key: found[key] for key in NO_CORRECTION} == NO_CORRECTION | {
        "casting_time": "1 action (rapid) or 8 hours (enlarged)",
        "range": "500 miles",
        "duration": "Until dispelled or broken",
        "components": "SM",
    }
    # a field the book does not give stays Open5e's (Wish has no Range line); a trigger is no other casting time
    assert fill_of(pdf_spell(range=""), open5e_record())["range"] is None
    reaction = pdf_spell(casting_time="1 reaction which you take when a creature falls")
    assert fill_of(reaction, open5e_record(casting_time="reaction"))["casting_time"] is None


def test_a_text_lacking_a_rule_is_the_book_s_tables_and_stat_blocks_are_added(monkeypatch):
    stat_block = "**SPARK CREATURE**\n\n*TINY ELEMENTAL*\n\n**Armor Class** 12\n\n**ACTIONS**"
    table = "**Table: Sparks**\n\n| d6 | Colour |\n|---|---|\n| 1 | Blue |"
    book = pdf_spell(
        description=f"Sparks deal 2d6 lightning damage.\n\n**Rare: Big.** More.\n\n{table}\n\n{stat_block}"
    )
    assert parts(book) == Parts(
        "Sparks deal 2d6 lightning damage.",
        ["**Table: Sparks**", "| d6 | Colour |\n|---|---|\n| 1 | Blue |"],
        stat_block.split("\n\n"),
    )
    found = fill_of(book, open5e_record())
    assert found["extras"] == [
        "**Table: Sparks**",
        "| d6 | Colour |\n|---|---|\n| 1 | Blue |",
        *stat_block.split("\n\n"),
    ]
    assert found["text"] is None  # the same rules text: Open5e's stays
    # where Open5e has the table or the stat block already, they are not added again
    has_both = open5e_record(desc="Sparks deal 2d6 lightning damage.\n\n| a |\n|---|\n\n**Armor Class** 12")
    assert fill_of(book, has_both)["extras"] == []
    # a text lacking a rule: unread until ruled; with a `PDF_TEXT` ruling the book's rules text (no rare versions)
    other = pdf_spell(description="Sparks deal 3d6 lightning damage.\n\n**Rare: Big.** More.")
    assert corrections(open5e_record(), other).unread.startswith("text: only the PDF dice 3d6")
    monkeypatch.setattr(spell_fill, "PDF_TEXT", {"a5e-ag_sparks-burst": ("Open5e lost the 3d6", True)})
    taken = fill_of(other, open5e_record())
    assert (taken["text"], taken["higher_level"]) == ("Sparks deal 3d6 lightning damage.", other.higher_levels)
    monkeypatch.setattr(spell_fill, "PDF_TEXT", {})
    monkeypatch.setattr(spell_fill, "KEPT_TEXT", {"a5e-ag_sparks-burst": "worded otherwise (made up)"})
    kept = corrections(open5e_record(), other)
    assert (kept.text, kept.kept_text, kept.unread) == (None, "worded otherwise (made up)", None)


def test_every_hand_ruling_names_a_spell_and_none_is_both():
    assert not set(PDF_TEXT) & set(KEPT_TEXT)
    for key, (why, _) in PDF_TEXT.items():
        assert key.startswith("a5e-ag_") and why.strip(), key
    for key, why in KEPT_TEXT.items():
        assert key.startswith("a5e-ag_") and why.strip(), key


def test_agreeing_fields_and_texts_are_no_disagreement():
    assert disagreements(open5e_record(), pdf_spell()) == []  # the rare version is left out of the text compared
    # a cantrip's scaling in the text on one side and apart on the other is the same
    moved = pdf_spell(
        description="Sparks deal 2d6 lightning damage.\n\n" + pdf_spell().higher_levels, higher_levels=None
    )
    assert disagreements(open5e_record(), moved) == []
    # «Special (60-foot radius)» is Open5e's «60 feet»; «Medium 60 (feet)» too; a trigger is no casting time
    assert disagreements(open5e_record(), pdf_spell(range="Special (60-foot radius)")) == []
    assert disagreements(open5e_record(), pdf_spell(range="Medium 60 (feet)")) == []
    reaction = pdf_spell(casting_time="1 reaction which you take when a creature falls")
    assert disagreements(open5e_record(casting_time="reaction"), reaction) == []


def test_disagreements_are_listed_and_open5e_s_kept():
    found = disagreements(
        open5e_record(ritual=True, casting_time="action"),
        pdf_spell(casting_time="1 bonus action", range="Special", description="Sparks deal 3d6 cold damage."),
    )
    assert found == [
        "casting time: Open5e 1 action / PDF 1 bonus action",
        "ritual: Open5e True / PDF False",
        "range: Open5e 60 feet / PDF special",
        "text: only the PDF cold, dice 3d6; only Open5e dice 2d6, lightning",
    ]
    assert disagreements(open5e_record(), pdf_spell(range=""))[0] == "range: Open5e 60 feet / PDF (none)"


def test_the_report_lists_what_the_book_corrects_what_stays_open5e_s_and_what_is_unread():
    parsed = ParsedSpells([pdf_spell(), pdf_spell(name="Only Here")], [], [Remark(98, "Glow", "a table not read")])
    found = match(parsed.spells, [open5e_record(level=2), open5e_record(key="a5e-ag_glow", name="Glow")])
    text = report(parsed, found)
    assert "Spells read from the PDF: 2; matched to Open5e's records: 1;" in text
    assert "version is a spell of its own" in text
    assert "- In the PDF, not in Open5e: Only Here (p. 99)" in text
    assert "- In Open5e, not in the PDF: Glow (`a5e-ag_glow`)" in text
    assert "- Glow (p. 98): a table not read" in text
    assert "## Not yet read by hand (1)\n\n- Spark’s Burst (p. 99): level: Open5e 2 / PDF 1\n" in text
    found = match([pdf_spell(casting_time="1 bonus action", range="")], [open5e_record()])
    text = report(ParsedSpells([], [], []), found)
    assert "- Spark’s Burst (p. 99): casting time: Open5e 1 action → the book's 1 bonus action" in text
    assert "- Spark’s Burst (p. 99): range: Open5e 60 feet, the book (no Range line)" in text


@pytest.mark.skipif(
    not (RAW_CHAPTER_11.exists() and RAW.exists()), reason="the chapter 11 PDF or Open5e's records are not cached"
)
def test_the_committed_fill_is_what_the_cached_pdf_gives_and_every_difference_is_ruled(tmp_path):
    committed = json.loads(A5E_SPELL_FILL.read_text(encoding="utf-8"))
    run(RAW_CHAPTER_11, RAW, tmp_path / "fill.json", tmp_path / "report.md")
    assert json.loads((tmp_path / "fill.json").read_text(encoding="utf-8")) == committed
    assert "## Not yet read by hand (0)" in (tmp_path / "report.md").read_text(encoding="utf-8")
