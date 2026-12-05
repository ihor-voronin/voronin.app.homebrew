"""`tools.a5esrd.spell_dedupe`: the A5E Adventurer's Guide spells whose name dnd-sheet has, compared by mechanics.
Made-up texts only (no dnd-sheet text in any test); the committed decision list is checked against the hand rulings."""

import re

from tools.a5esrd import spell_dedupe
from tools.a5esrd.dedupe import SPELL_EFFECTS, Compared, decide, mechanics
from tools.a5esrd.spell_dedupe import (
    A5E,
    NEAR,
    RANGE,
    REVIEWED,
    SpellDecision,
    a5e_spell,
    casting,
    decision,
    decisions_json,
    dedupe_report,
    dnd_name,
    dnd_spell,
    duration,
    read_decisions,
    spell_range,
)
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


def test_another_range_alone_is_taken_unless_range_is_minor(monkeypatch):
    farther = a5e_spell(open5e_spell(range_text="120 feet"))
    found = decision("a5e-ag_spark-burst", "Spark Burst", farther, [dnd_spell(sheet_spell())])
    assert found.take is True
    assert found.reason.startswith("only the range differs (A5E 120 feet, dnd-sheet 60 feet)")
    monkeypatch.setattr(spell_dedupe, "RANGE_IS_MINOR", True)
    minor = decision("a5e-ag_spark-burst", "Spark Burst", farther, [dnd_spell(sheet_spell())])
    assert minor.take is False and "a minor edit" in minor.reason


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
    assert far.take is True and far.reason.startswith("only the range differs (A5E 30 feet, dnd-sheet 60 feet)")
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


# --- the committed rulings and list ---------------------------------------------------------------------------------


def test_every_ruling_has_a_kind_and_a_reason_in_our_own_words():
    assert len(REVIEWED) == 316
    for key, (kind, reason) in REVIEWED.items():
        assert key.startswith("a5e-ag_"), key
        assert kind in (NEAR, RANGE, A5E), key
        assert reason.strip() and len(reason) <= 110, key
        assert not re.search(r"[\"“”]", reason), key  # no quoted text


def test_the_committed_list_is_the_rulings():
    """`tools/open5e/a5e_spells.json` (what the Open5e mapper reads) holds a decision for every ruled spell, each
    made by hand; a ruling's kind is what the list says (a `RANGE` one is taken: `RANGE_IS_MINOR` is off)."""
    committed = read_decisions(A5E_SPELL_DECISIONS)
    assert set(committed) == set(REVIEWED)
    assert spell_dedupe.RANGE_IS_MINOR is False
    for key, (kind, _) in REVIEWED.items():
        assert committed[key]["take"] is (kind != NEAR), key
        assert committed[key]["reason"].endswith("(checked by hand)"), key
