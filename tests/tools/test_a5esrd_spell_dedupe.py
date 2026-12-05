"""`tools.a5esrd.spell_dedupe`: the A5E Adventurer's Guide spells whose name dnd-sheet has, compared by mechanics.
Made-up texts only (no dnd-sheet text in any test); the committed decision list is checked against the hand rulings."""

import re

from tools.a5esrd import spell_dedupe
from tools.a5esrd.dedupe import SPELL_EFFECTS, Compared, decide, mechanics
from tools.a5esrd.spell_dedupe import (
    A5E,
    NEAR,
    PRICE,
    RANGE,
    REVIEWED,
    DdgRun,
    SpellDecision,
    a5e_spell,
    casting,
    ddg_decision,
    decision,
    decisions_json,
    dedupe_report,
    dnd_name,
    dnd_spell,
    duration,
    read_decisions,
    spell_range,
)
from tools.a5esrd.spells import RawSpell
from tools.open5e.common import A5E_SPELL_DECISIONS, write_json


def open5e_spell(**changes) -> dict:
    """A made-up Open5e v2 `a5e-ag` spell record."""
    record = {
        "key": "a5e-ag_spark-burst",
        "name": "Spark Burst",
        "level": 1,
        "school": {"name": "Evocation", "key": "evocation"},
        "casting_time": "action",
        "range_text": "60 feet",
        "duration": "1 minute",
        "concentration": True,
        "ritual": False,
        "verbal": True,
        "somatic": True,
        "material": False,
        "desc": "Sparks leap at the target, which makes a Dexterity saving throw, taking 2d6 lightning damage.",
        "higher_level": "The damage increases by 1d6 for each slot level above 1st.",
    }
    return record | changes


def sheet_spell(**changes) -> dict:
    """A made-up dnd-sheet `spell.jsonl` line."""
    data = {
        "level": 1,
        "school": "evocation",
        "ritual": False,
        "concentration": True,
        "casting_time": "1 action",
        "range": "60 feet",
        "components": "V, S",
        "duration": "Concentration, up to 1 minute",
        "at_higher_levels": "At Higher Levels. When you cast this spell using a spell slot of 2nd level or higher, "
        "the damage increases by 1d6 for each slot level above 1st.",
    }
    entry = {
        "name_en": "Spark Burst",
        "text_en": "1st-level evocation\n\nA target you choose must succeed on a Dexterity saving throw or take 2d6 "
        "lightning damage from the sparks.",
        "data": data | changes.pop("data", {}),
    }
    return entry | changes


# --- the fields -----------------------------------------------------------------------------------------------------


def test_fields_are_normalised_the_same_way_on_both_sides():
    assert casting("action") == casting("1 action, which you take when you are hit") == "1 action"
    assert casting("10minutes") == casting("10 minutes") == "10 minutes"
    assert casting("1minute") == "1 minute"
    assert spell_range("Self (15-foot cone)") == spell_range("Self") == "self"
    assert spell_range("1,000 feet") == "1000 feet"
    assert duration("Concentration, up to 1 minute") == duration("1 minute") == duration("up to one minute")
    assert duration("Permanent") == duration("Until dispelled") == "until dispelled"


def test_both_sides_read_into_the_same_spell_and_the_higher_levels_prefix_is_no_mechanic():
    ours, theirs = a5e_spell(open5e_spell()), dnd_spell(sheet_spell())
    assert ours.facts() == theirs.facts()
    assert {"level 1", "school evocation", "casting 1 action", "components VS", "concentration spell"} <= ours.facts()
    assert ours.range == theirs.range == "60 feet"
    assert not theirs.text.startswith("1st-level")  # the level and school line is the fields'
    assert "When you cast" not in theirs.text
    assert decide(ours.compared(), [theirs.compared()]).taken is False


def test_spell_texts_name_their_saving_throw_attack_and_healing_items_do_not():
    text = "It makes a Dexterity saving throw, taking half as much damage on a success. You regain 5 hit points."
    spell = mechanics(text, extra=SPELL_EFFECTS)
    assert {"save dexterity", "half damage", "healing"} <= set(spell)
    assert not {"save dexterity", "half damage", "healing"} & set(mechanics(text))  # items read as before
    assert "spell attack" in mechanics("Make a ranged spell attack.", extra=SPELL_EFFECTS)
    assert Compared("x").facts == frozenset() and Compared("x").extra is None


def test_the_a5e_srd_fill_completes_the_record_so_save_area_and_material_count(monkeypatch):
    fill = {
        "area": "20-foot radius sphere",
        "saving_throw": "Constitution halves",
        "material_text": "a silver chain worth at least 50 gold, consumed by the spell",
        "material_cost": 50,
        "material_consumed": True,
    }
    record = open5e_spell(material=True, desc="Sparks burst, dealing 2d6 lightning damage.")
    bare, filled = a5e_spell(record), a5e_spell(record, fill)
    assert filled.text.startswith("**Area:** 20-foot radius sphere\n**Saving Throw:** Constitution halves\n\n")
    assert {"save constitution", "range 20 ft"} <= set(mechanics(filled.text, extra=SPELL_EFFECTS))
    # a material's price alone is a minor edit (`MATERIAL_PRICE_IS_MINOR`, 2026-12-05); its consumption counts
    assert "material consumed" in filled.facts() and "material worth 50 gp" not in filled.facts()
    assert "material consumed" not in bare.facts()
    # dnd-sheet's side reads its material from the components
    costly = dnd_spell(
        sheet_spell(data={"components": "V, S, M (a ruby worth at least 1,000 gp, which the spell consumes)"})
    )
    assert "material consumed" in costly.facts() and costly.material_cost == 1000
    monkeypatch.setattr(spell_dedupe, "MATERIAL_PRICE_IS_MINOR", False)
    assert {"material worth 50 gp", "material worth 1000 gp"} <= filled.facts() | costly.facts()
    assert spell_dedupe.material_cost("10 gp worth of charcoal") == 10
    assert spell_dedupe.material_cost("a feather") is None
    # a material Open5e does not have is not added: Open5e's letters stay
    assert a5e_spell(open5e_spell(material=False), fill).material_cost is None


def test_names_are_found_as_the_mapper_finds_them():
    names = {"melfs acid arrow": "Melf’s Acid Arrow", "eyebite": "Eyebite"}
    assert dnd_name("Acid Arrow", names) == "Melf’s Acid Arrow"  # the SRD's name of the handbook's spell
    assert dnd_name("Eye bite", names) == "Eyebite"
    assert dnd_name("Spark Burst", names) is None


# --- deciding -------------------------------------------------------------------------------------------------------


def test_the_token_comparison_decides_where_no_ruling_is():
    same = decision("a5e-ag_spark-burst", "Spark Burst", a5e_spell(open5e_spell()), [dnd_spell(sheet_spell())])
    assert same.take is False and not same.by_hand and "same mechanics" in same.reason
    other = a5e_spell(open5e_spell(desc="Sparks deal 3d6 lightning damage."))
    found = decision("a5e-ag_spark-burst", "Spark Burst", other, [dnd_spell(sheet_spell())])
    assert found.take is True and "dice 3d6" in found.reason
    longer = a5e_spell(open5e_spell(duration="10 minutes"))
    assert decision("a5e-ag_spark-burst", "Spark Burst", longer, [dnd_spell(sheet_spell())]).take is True
    assert decision("a5e-ag_spark-burst", "Spark Burst", other, []).take is True  # no text to compare


def test_another_range_alone_is_a_minor_edit_unless_range_is_not_minor(monkeypatch):
    farther = a5e_spell(open5e_spell(range_text="120 feet"))
    minor = decision("a5e-ag_spark-burst", "Spark Burst", farther, [dnd_spell(sheet_spell())])
    assert minor.take is False and "a minor edit" in minor.reason  # owner-side ruling, 2026-12-05
    assert minor.reason.startswith("only the range differs (A5E 120 feet, dnd-sheet 60 feet)")
    monkeypatch.setattr(spell_dedupe, "RANGE_IS_MINOR", False)
    found = decision("a5e-ag_spark-burst", "Spark Burst", farther, [dnd_spell(sheet_spell())])
    assert found.take is True
    assert found.reason.startswith("only the range differs (A5E 120 feet, dnd-sheet 60 feet)")


def test_a_price_ruling_is_a_minor_edit_unless_material_price_is_not_minor(monkeypatch):
    monkeypatch.setattr(spell_dedupe, "REVIEWED", {"a5e-ag_spark-burst": (PRICE, "a 50 gp ruby, not 10 gp")})
    ours, theirs = a5e_spell(open5e_spell()), [dnd_spell(sheet_spell())]
    minor = decision("a5e-ag_spark-burst", "Spark Burst", ours, theirs)
    assert minor.take is False
    assert minor.reason == "only a material's price differs, a minor edit: a 50 gp ruby, not 10 gp (checked by hand)"
    monkeypatch.setattr(spell_dedupe, "MATERIAL_PRICE_IS_MINOR", False)
    assert decision("a5e-ag_spark-burst", "Spark Burst", ours, theirs).take is True


def test_a_hand_ruling_overrides_the_tokens(monkeypatch):
    monkeypatch.setattr(
        spell_dedupe,
        "REVIEWED",
        {
            "a5e-ag_same": (NEAR, "same sparks, reworded"),
            "a5e-ag_far": (RANGE, "same sparks"),
            "a5e-ag_other": (A5E, "the sparks chain to a second target"),
        },
    )
    ours, theirs = a5e_spell(open5e_spell(desc="Totally reworded 9d9.")), [dnd_spell(sheet_spell())]
    same = decision("a5e-ag_same", "Same", ours, theirs)
    assert (same.take, same.by_hand, same.reason) == (False, True, "same sparks, reworded (checked by hand)")
    far = decision("a5e-ag_far", "Far", a5e_spell(open5e_spell(range_text="30 feet")), theirs)
    assert far.take is False and far.reason.startswith("only the range differs (A5E 30 feet, dnd-sheet 60 feet)")
    near_after_all = decision("a5e-ag_far", "Far", a5e_spell(open5e_spell()), theirs)  # the same range now
    assert near_after_all.take is False
    other = decision("a5e-ag_other", "Other", a5e_spell(open5e_spell()), theirs)
    assert other.take is True and other.reason == "the sparks chain to a second target (checked by hand)"


# --- the list and the report ----------------------------------------------------------------------------------------


def test_the_decision_list_is_written_and_read_back(tmp_path):
    decisions = [
        SpellDecision("a5e-ag_b", "B", False, "same sparks (checked by hand)", True),
        SpellDecision("a5e-ag_a", "A", True, "3d6, not 2d6", False),
    ]
    path = tmp_path / "a5e_spells.json"
    write_json(path, decisions_json(decisions))
    found = read_decisions(path)
    assert list(found) == ["a5e-ag_a", "a5e-ag_b"]
    assert found["a5e-ag_a"] == {"name": "A", "take": True, "reason": "3d6, not 2d6"}
    assert read_decisions(tmp_path / "missing.json") == {}


def test_the_report_lists_names_and_reasons_with_the_counts_at_the_top():
    report = dedupe_report(
        [
            SpellDecision("a5e-ag_a", "Spark Burst", True, "3d6, not 2d6", True),
            SpellDecision("a5e-ag_b", "Glow", False, "same light", True),
        ]
    )
    head = report.split("## ", 1)[0]
    assert "Spells compared: 2; taken as «(A5E)»: 1; skipped as near-duplicates: 1;" in head
    assert "## Taken as «(A5E)» (1)\n\n- Spark Burst (A5E): 3d6, not 2d6\n" in report
    assert "## Skipped as near-duplicates (1)\n\n- Glow: same light\n" in report


def ddg_spell(name: str = "Spark Wall", rare_of: str | None = None) -> RawSpell:
    """A made-up Dungeon Delver's Guide spell as `tools.a5esrd.spells` gives it."""
    return RawSpell(
        name=name,
        page=40,
        level=1,
        school="evocation",
        tags=["arcane"],
        rare=rare_of is not None,
        rare_of=rare_of,
        classes=["wizard"],
        stated_classes=["wizard"],
        casting_time="1 action",
        ritual=False,
        range="Medium (60 feet)",
        target=None,
        area="10-foot cube",
        saving_throw="Dexterity halves",
        verbal=True,
        somatic=True,
        material=False,
        material_text=None,
        material_cost=None,
        material_consumed=False,
        duration="Instantaneous",
        concentration=False,
        description="A wall of sparks deals 2d6 lightning damage.",
        higher_levels=None,
    )


def test_a_ddg_spell_is_new_unless_a_name_it_has_or_its_spell_has_is_taken(monkeypatch):
    names = {"spark burst": "Spark Burst"}
    a5e = {"glow": {"key": "a5e-ag_glow", "name": "Glow"}}
    opened = {"old sparks": "deepm_old-sparks"}
    new = ddg_decision(ddg_spell(), names, a5e, opened)
    assert (new.key, new.take, new.by_hand) == ("a5e-ddg_spark-wall", True, False)
    assert new.reason.startswith("new")
    # a rare spell is checked by its spell's name too; with no hand ruling it is not taken
    rare = ddg_decision(ddg_spell("Zed’s Spark Burst", rare_of="Spark Burst"), names, a5e, opened)
    assert rare.take is False and "dnd-sheet has «Spark Burst»" in rare.reason and "not read by hand" in rare.reason
    for name, hit in (("Glow", "`a5e-ag_glow`"), ("Old Sparks", "`deepm_old-sparks`")):
        found = ddg_decision(ddg_spell(name), names, a5e, opened)
        assert found.take is False and hit in found.reason
    monkeypatch.setattr(spell_dedupe, "DDG_REVIEWED", {"a5e-ddg_zeds-spark-burst": (NEAR, "same sparks")})
    ruled = ddg_decision(ddg_spell("Zed’s Spark Burst", rare_of="Spark Burst"), names, a5e, opened)
    assert ruled.take is False and ruled.by_hand and ruled.reason.endswith("same sparks (checked by hand)")


def test_the_amber_princes_shocking_grasp_ruling_is_recorded():
    kind, reason = spell_dedupe.DDG_REVIEWED["a5e-ddg_amber-princes-shocking-grasp"]
    assert kind == NEAR and "owner-side ruling 2026-12-05" in reason


def test_the_report_ends_with_the_ddg_section():
    ddg = DdgRun(
        [
            SpellDecision("a5e-ddg_spark-wall", "Spark Wall", True, "new: …"),
            SpellDecision("a5e-ddg_x", "X", False, "same"),
        ],
        [],
        ["Spark Wall (p. 40): a remark"],
    )
    report = dedupe_report([SpellDecision("a5e-ag_a", "Spark Burst", True, "3d6", True)], ddg)
    section = report.split("## The Dungeon Delver's Guide's spells (`a5e-ddg`)", 1)[1]
    assert "Spells read: 2; taken: 1; skipped: 1; could not be mapped: 0." in section
    assert "### Taken (1)\n\n- Spark Wall: new: …\n" in section
    assert "### Skipped (1)\n\n- X: same\n" in section
    assert "- Spark Wall (p. 40): a remark" in section


# --- the committed rulings and list ---------------------------------------------------------------------------------


def test_every_ruling_has_a_kind_and_a_reason_in_our_own_words():
    assert len(REVIEWED) == 316
    for key, (kind, reason) in REVIEWED.items():
        assert key.startswith("a5e-ag_"), key
        assert kind in (NEAR, RANGE, PRICE, A5E), key
        assert reason.strip() and len(reason) <= 110, key
        assert not re.search(r"[\"“”]", reason), key  # no quoted text


def test_the_committed_list_is_the_rulings():
    """`tools/open5e/a5e_spells.json` (what the Open5e mapper reads) holds a decision for every ruled spell, each
    made by hand; a ruling's kind is what the list says (a `RANGE` one is skipped: `RANGE_IS_MINOR` is on, the
    owner-side ruling of 2026-12-05)."""
    committed = read_decisions(A5E_SPELL_DECISIONS)
    assert set(committed) == set(REVIEWED)
    assert spell_dedupe.RANGE_IS_MINOR is True
    assert spell_dedupe.MATERIAL_PRICE_IS_MINOR is True
    for key, (kind, _) in REVIEWED.items():
        assert committed[key]["take"] is (kind == A5E), key
        assert committed[key]["reason"].endswith("(checked by hand)"), key
