"""`tools.effects.check`: an overlay held to the contract, homebrew's rules and the record's English text. The
records are the parser's fixtures (`fixtures/effects/`, real records of the committed batches) and a few synthetic
ones."""

import copy
import json
from pathlib import Path

import pytest

from homebrew.authoring.domain.entry import source_entry_id
from homebrew.imports.effects import merge, parse_overlay
from tools.effects.check import (
    Batches,
    check_file,
    check_overlay,
    check_record,
    dice_of,
    main,
    numbers_of,
    shipped_coverage,
)
from tools.effects.common import KINDS, overlay_path, proficiency_keys, wave1_spell_keys
from tools.effects.parse import parse_batch, parse_record
from tools.open5e.common import read_json, write_json
from tools.open5e.map import Unmappable, map_background

FIXTURES = Path(__file__).parent / "fixtures" / "effects"


def fixture(kind: str) -> dict:
    return read_json(FIXTURES / f"{kind}.en.json")


def record_of(kind: str, key: str) -> dict:
    [found] = [record for record in fixture(kind)["records"] if record["source_key"] == key]
    return found


def proposal(record: dict) -> dict:
    """The parser's overlay record, as its file has it."""
    found = parse_record(record)
    assert found is not None
    found.pop("_open5e")
    return found


def item(text: str, **data) -> dict:
    base = {"item_type": "wondrous item", "attunement": False, "base_item": None, "group": None}
    return {
        "source_key": "test_item",
        "kind": "item",
        "draft": {"name_uk": "Річ", "name_en": "Thing", "text_uk": text, "data": {**base, **data}, "features": []},
    }


def ukrainian(record: dict) -> dict:
    """The record as its translation has it: other names and texts, the same features in the same order."""
    translated = copy.deepcopy(record)
    draft = translated["draft"]
    draft["name_uk"] = f"Укр {draft['name_en']}"
    draft["text_uk"] = "Текст українською."
    for n, feature in enumerate(draft.get("features") or []):
        feature["name"] = f"Риса {n}"
        feature["text_uk"] = "Текст риси."
    return translated


def problems(overlay: dict, english: dict, ukrainian_record: dict | None = None) -> list[str]:
    return [reason for reason, warning in check_record(overlay, english, ukrainian_record) if not warning]


def warnings(overlay: dict, english: dict) -> list[str]:
    return [reason for reason, warning in check_record(overlay, english) if warning]


def unfinished(record: dict) -> bool:
    """A proposal only the agents can finish: `partial` with a base item (or bonus) and no block to say so."""
    merges = {"item_base", "magic_bonus"} & set(record)
    return bool(merges) and record.get("coverage") == "partial" and not {"effects", "features"} & set(record)


def finished(overlay: dict) -> dict:
    """The parser's overlay with what `unfinished` finished as an agent may: the base item left out (text only)."""
    done = copy.deepcopy(overlay)
    for record in done["records"]:
        if unfinished(record):
            record.pop("item_base", None), record.pop("magic_bonus", None)
    return done


# --------------------------------------------------------------------------------------------- the parser's files


@pytest.mark.parametrize("kind", KINDS)
def test_the_parsers_proposals_are_clean_but_what_the_agents_must_finish(kind):
    """A proposal marked `partial` that ships only a base item would show «full»: the checker refuses it until an
    agent gives what is left a block marked partial, or leaves the base out (final review I1)."""
    batch = fixture(kind)
    english = {record["source_key"]: record for record in batch["records"]}
    translated = {key: ukrainian(record) for key, record in english.items()}
    proposed = parse_batch(batch)
    overlay = parse_overlay(proposed)
    assert overlay.records
    refused = {record["source_key"] for record in proposed["records"] if unfinished(record)}
    findings = check_overlay(overlay, Batches(english, translated))
    assert {finding.key for finding in findings} == refused
    refusal = "coverage is partial, but the catalog would show it full"
    assert all(finding.reason.startswith(refusal) for finding in findings)
    assert bool(refused) is (kind == "item")
    assert check_overlay(parse_overlay(finished(proposed)), Batches(english, translated)) == []


# ------------------------------------------------------------------------------------- numbers (Review Focus 1)


def test_a_number_not_in_the_english_text_is_refused():
    """Review Focus 1: darkvision 60 where the text says 120."""
    record = item("While you wear this ring, you have darkvision out to a range of 120 feet.")
    overlay = proposal(record)
    [sense] = overlay["effects"]["grants"]
    assert (sense["sense"], sense["range"]) == ("darkvision", 120)
    assert problems(overlay, record) == []
    sense["range"] = 60
    assert problems(overlay, record) == ["data.effects.grants.0.range: 60 is not in the English text"]


def test_dice_are_in_the_text_as_written_there_with_or_without_spaces():
    record = record_of("item", "vom_wand-of-harrowing")
    assert "1d6 + 1" in record["draft"]["text_uk"]
    overlay = proposal(record)
    assert overlay["effects"]["charges"]["recharge"]["amount"] == "1d6+1"
    assert problems(overlay, record) == []
    overlay["effects"]["charges"]["recharge"]["amount"] = "1d8+1"
    assert problems(overlay, record) == ["data.effects.charges.recharge.amount: 1d8+1 is not in the English text"]


def test_charges_dc_and_bonuses_are_numbers_of_the_text():
    record = record_of("item", "vom_rod-of-the-infernal-realms")
    overlay = proposal(record)
    overlay["effects"]["grants"][1]["value"] = 3
    assert problems(overlay, record) == ["data.effects.grants.1.value: 3 is not in the English text"]


def test_a_ukrainian_text_is_held_to_its_numbers_only():
    record = item("You can cast it once. Creatures within 30 feet of you have disadvantage on Wisdom saving throws.")
    overlay = {"source_key": "test_item", "coverage": "partial", "notes": []}
    note = {"id": "note-1", "type": "note", "place": "saving_throws", "text": "Істоти в межах 30 футів від вас."}
    overlay["effects"] = {"format": 1, "grants": [note], "coverage": "partial"}
    assert problems(overlay, record) == []
    note["text"] = "Істоти в межах 35 футів від вас."
    assert problems(overlay, record) == ["data.effects.grants.0.text: 35 is not in the English text"]


def test_a_count_may_be_a_word_and_a_level_a_feature_level():
    record = record_of("subclass", "toh_ancient-dragons")
    overlay = proposal(record)
    grant = overlay["features"][0]["effects"]["grants"][0]
    grant["level"] = 1  # the feature's own level: «At 1st level» is not needed in its text
    assert problems(overlay, record) == []
    grant["level"] = 7
    assert problems(overlay, record) == ["features.0.effects.grants.0.level: 7 is not in the English text"]


def wand(text: str, *, most: int = 3, amount: object = 1, cost: int = 2) -> tuple[dict, dict]:
    """A wand with charges and a spell for some of them: its record and its overlay record."""
    record = item(text)
    spell = {"id": "spell-1", "type": "spell", "spell": {"name_en": "Fireball"}, "cost": {"charges": cost}}
    charges = {"max": most, "recharge": {"on": "dawn", "amount": amount}}
    effects = {"format": 1, "charges": charges, "grants": [spell], "coverage": "partial"}
    return record, {"source_key": "test_item", "effects": effects, "coverage": "partial", "notes": []}


def test_charges_costs_and_recharges_may_be_words():
    text = "This wand has three charges. You can expend two charges to cast fireball. It regains one charge at dawn."
    assert problems(*reversed(wand(text))) == []
    record, overlay = wand(text, most=4)
    assert problems(overlay, record) == ["data.effects.charges.max: 4 is not in the English text"]
    # 1 needs a word or a digit here: only a count or uses may go without.
    record, overlay = wand("This wand has 3 charges. You can expend 2 charges to cast fireball.", amount=1)
    assert problems(overlay, record) == ["data.effects.charges.recharge.amount: 1 is not in the English text"]


def test_a_value_is_never_a_word():
    record = item("While wearing this cloak, you gain a bonus of two to your saving throws.")
    bonus = {"id": "bonus-1", "type": "bonus", "target": "saving_throws", "value": 2}
    overlay = {"source_key": "test_item", "effects": {"format": 1, "grants": [bonus], "coverage": "partial"}}
    overlay |= {"coverage": "partial", "notes": []}
    assert problems(overlay, record) == ["data.effects.grants.0.value: 2 is not in the English text"]


def seven_uses(name: str = "Подих") -> dict:
    """A feature granted with seven uses a long rest, its sheet text with no number."""
    return {"id": "feature-1", "type": "feature", "name": name, "uses": 7, "per": "long", "text": "Ви видихаєте."}


def test_a_word_states_a_number_only_in_its_own_features_text():
    """M3: «seven» in one feature's text is no count of another feature's effect (7 is a digit of none of its
    texts)."""
    record = copy.deepcopy(record_of("subclass", "toh_ancient-dragons"))
    tongue, blessing = record["draft"]["features"][:2]
    blessing["text_uk"] += " You can use this blessing seven times."
    overlay = proposal(record)
    overlay["features"][0]["effects"]["grants"].append(seven_uses())
    assert problems(overlay, record) == ["features.0.effects.grants.1.uses: 7 is not in the English text"]

    tongue["text_uk"] += " You can breathe seven times."
    assert problems(overlay, record) == []


def test_a_word_of_a_feature_states_no_number_of_the_record_block():
    """M3: the record's own block is held to the record's text; a feature's «seven» is no count of it."""
    record = copy.deepcopy(record_of("species", "toh_mutated"))
    record["draft"]["features"][0]["text_uk"] += " You can use this gift seven times."
    overlay = proposal(record)
    overlay["effects"] = {"format": 1, "grants": [seven_uses()], "coverage": "partial"}
    assert problems(overlay, record) == ["data.effects.grants.0.uses: 7 is not in the English text"]

    record["draft"]["text_uk"] += " Your deities answer you seven times."
    assert problems(overlay, record) == []


def test_a_digit_states_a_number_only_in_its_own_features_text():
    """M3, digits too: «60 feet» of Wyrmling Blessing is no range of Dragon Tongue's effect."""
    record = copy.deepcopy(record_of("subclass", "toh_ancient-dragons"))
    tongue = record["draft"]["features"][0]
    assert "60" not in tongue["text_uk"] and "60" in record["draft"]["features"][1]["text_uk"]
    overlay = proposal(record)
    sense = {"id": "sense-1", "type": "sense", "sense": "darkvision", "range": 60}
    overlay["features"][0]["effects"]["grants"].append(sense)
    assert problems(overlay, record) == ["features.0.effects.grants.1.range: 60 is not in the English text"]

    tongue["text_uk"] += " You see in the dark within 60 feet."
    assert problems(overlay, record) == []


def test_a_digit_of_a_feature_states_no_number_of_the_record_block():
    """M3, digits too: the record's own block is held to the record's digits; a feature's 5 is no count of it."""
    record = copy.deepcopy(record_of("species", "toh_mutated"))
    assert "5" not in record["draft"]["text_uk"] and "5" in record["draft"]["features"][0]["text_uk"]
    overlay = proposal(record)
    overlay["effects"] = {"format": 1, "grants": [{**seven_uses(), "uses": 5}], "coverage": "partial"}
    assert problems(overlay, record) == ["data.effects.grants.0.uses: 5 is not in the English text"]

    record["draft"]["text_uk"] += " Your deities answer you 5 times."
    assert problems(overlay, record) == []


def a_note(text: str) -> dict:
    """A sheet note of a feature: its numbers (dice, signed numbers) are held to the English text."""
    return {"id": "note-1", "type": "note", "place": "senses", "text": text}


def test_dice_are_found_only_in_their_own_features_text():
    """M3, dice too: «1d8» of Wyrmling Blessing is no die of Dragon Tongue's effect."""
    record = copy.deepcopy(record_of("subclass", "toh_ancient-dragons"))
    tongue, blessing = record["draft"]["features"][:2]
    blessing["text_uk"] += " You deal an extra 1d8 damage."
    assert "1d8" not in tongue["text_uk"]
    overlay = proposal(record)
    overlay["features"][0]["effects"]["grants"].append(a_note("Додатково 1d8 шкоди."))
    assert problems(overlay, record) == ["features.0.effects.grants.1.text: 1d8 is not in the English text"]

    tongue["text_uk"] += " You deal an extra 1d8 damage."
    assert problems(overlay, record) == []


def test_a_die_of_a_feature_states_no_die_of_the_record_block():
    """M3, dice too: the record's own block is held to the record's text; a feature's 1d8 is no die of it."""
    record = copy.deepcopy(record_of("species", "toh_mutated"))
    record["draft"]["features"][0]["text_uk"] += " You deal an extra 1d8 damage."
    assert "1d8" not in record["draft"]["text_uk"]
    overlay = proposal(record)
    overlay["effects"] = {"format": 1, "grants": [a_note("Додатково 1d8 шкоди.")], "coverage": "partial"}
    assert problems(overlay, record) == ["data.effects.grants.0.text: 1d8 is not in the English text"]

    record["draft"]["text_uk"] += " Your deities add 1d8 damage."
    assert problems(overlay, record) == []


@pytest.mark.parametrize(
    "states",
    ["Your speed is -2 feet lower.", "You take a penalty of 2 to attack rolls.", "Your speed is reduced by 2."],
)
def test_a_negative_is_stated_only_in_its_own_block(states):
    """M3, negatives too (minus, «penalty», «reduced by»): another block's -2 gives no minus to this block."""
    record = copy.deepcopy(record_of("subclass", "toh_ancient-dragons"))
    tongue, blessing = record["draft"]["features"][:2]
    blessing["text_uk"] += " " + states
    overlay = proposal(record)
    overlay["features"][0]["effects"]["grants"].append(a_note("Ви маєте -2 до швидкості."))
    assert problems(overlay, record) == ["features.0.effects.grants.1.text: -2 is not in the English text"]

    tongue["text_uk"] += " " + states
    assert problems(overlay, record) == []


def test_a_negative_of_a_feature_is_no_negative_of_the_record_block():
    record = copy.deepcopy(record_of("species", "toh_mutated"))
    record["draft"]["features"][0]["text_uk"] += " You take a penalty of 2 to attack rolls."
    overlay = proposal(record)
    overlay["effects"] = {"format": 1, "grants": [a_note("Ви маєте -2 до атак.")], "coverage": "partial"}
    assert problems(overlay, record) == ["data.effects.grants.0.text: -2 is not in the English text"]

    record["draft"]["text_uk"] += " You take a penalty of 2 to attack rolls."
    assert problems(overlay, record) == []


def test_dice_of_a_text_are_whole_dice():
    text = "11d6 fire, 1d6 + 1 and 1d10, then 2d4 − 1 or 1d8 + 1d4 (3d6)."
    assert dice_of(text) == ["11d6", "1d6+1", "1d10", "2d4-1", "1d8", "1d4", "3d6"]  # no 1d6, 1d1, 1d8+1


@pytest.mark.parametrize(
    ("words", "amount", "found"),
    [
        ("11d6", "1d6", False),
        ("1d6 + 1", "1d6", False),
        ("1d6 + 1", "1d6+1", True),
        ("1d6+1", "1d6+1", True),
        ("1d10", "1d10", True),
        ("1d8 + 1d4", "1d8+1", False),
    ],
)
def test_a_dice_recharge_is_whole_dice_of_the_text(words, amount, found):
    record, overlay = wand(f"This wand has 30 charges. Expend 2 charges to cast fireball. It regains {words} at dawn.")
    overlay["effects"]["charges"]["recharge"]["amount"] = amount
    overlay["effects"]["charges"]["max"] = 30
    missing = f"data.effects.charges.recharge.amount: {amount} is not in the English text"
    assert (missing not in problems(overlay, record)) is found


def test_a_number_with_thousands_separators_is_one_number():
    assert numbers_of("1,000 gp, 1 000 feet, 12, 2,5 and 1234") == [1000, 1000, 12, 2, 5, 1234]
    record = item("The ring lets you hear a whisper up to 1,000 feet away.")
    note = {"id": "note-1", "type": "note", "place": "senses", "text": "Чуєте шепіт на 1 000 футів."}
    overlay = {"source_key": "test_item", "effects": {"format": 1, "grants": [note], "coverage": "partial"}}
    overlay |= {"coverage": "partial", "notes": []}
    assert problems(overlay, record) == []
    note["text"] = "Чуєте шепіт на 1 фут."
    assert problems(overlay, record) == ["data.effects.grants.0.text: 1 is not in the English text"]


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("While wearing it, you have a −2 penalty to Dexterity saving throws.", True),
        ("While wearing it, you have a -2 to Dexterity saving throws.", True),
        ("While wearing it, Dexterity saving throws take a penalty equal to 2.", True),
        ("While wearing it, you have 2 fewer on Dexterity saving throws.", False),
        ("While wearing it, you have a +2 bonus to Dexterity saving throws.", False),
        ("While wearing it, your Dexterity saving throws are reduced by 2.", True),
        ("On a roll of 1–2 the ring glows, granting a bonus to Dexterity saving throws.", False),  # a range (M2)
    ],
)
def test_a_negative_value_needs_its_minus_or_a_penalty(text, found):
    record = item(text)
    bonus = {"id": "bonus-1", "type": "bonus", "target": "saving_throws:dex", "value": -2}
    overlay = {"source_key": "test_item", "effects": {"format": 1, "grants": [bonus], "coverage": "partial"}}
    overlay |= {"coverage": "partial", "notes": []}
    assert (problems(overlay, record) == []) is found


# ------------------------------------------------------------------------------------------------------ spells


def test_spells_must_be_known():
    record = record_of("item", "vom_wand-of-resistance")
    overlay = proposal(record)
    grant = overlay["effects"]["grants"][0]
    assert grant["spell"] == {"name_en": "Resistance"}
    grant["spell"] = {"name_en": "Resistence"}
    assert problems(overlay, record) == [
        "data.effects.grants.0.spell: 'Resistence' is no dnd spell (its English name, as dnd spells it)"
    ]
    grant["spell"] = {"open5e": "deepm_no-such-spell"}
    assert problems(overlay, record) == [
        "data.effects.grants.0.spell: deepm_no-such-spell is no wave-1 spell (content/open5e/spell)"
    ]
    grant["spell"] = {"homebrew": "hb-abcdefgh23"}
    assert problems(overlay, record) == [
        'data.effects.grants.0.spell: a homebrew spell is named by its Open5e key, {"open5e": <source_key>}'
    ]
    key = sorted(wave1_spell_keys())[0]
    for ref in ({"open5e": key}, {"homebrew": source_entry_id(key)}):
        grant["spell"] = ref
        assert problems(overlay, record) == []


def test_a_wave1_spell_without_a_ukrainian_record_is_refused(monkeypatch):
    """An English-only wave-1 spell is never imported, so the import would refuse a ref to it (final review M10)."""
    record = record_of("item", "vom_wand-of-resistance")
    overlay = proposal(record)
    key = sorted(wave1_spell_keys())[0]
    overlay["effects"]["grants"][0]["spell"] = {"open5e": key}
    assert problems(overlay, record) == []
    monkeypatch.setattr("tools.effects.check.translated_spell_keys", frozenset)
    assert problems(overlay, record) == [
        f"data.effects.grants.0.spell: {key} has no Ukrainian record (content/open5e/spell/*.uk.json): never "
        "imported, so the import would refuse it"
    ]


def test_a_wave1_spell_in_a_choice_is_checked_too():
    record = record_of("item", "vom_ebon-shards")
    overlay = proposal(record)
    key = overlay["effects"]["grants"][0]["spell"]["open5e"]
    grant = overlay["effects"]["grants"][0]
    del grant["spell"]
    grant["choose"] = {"count": 1, "from": [{"open5e": key}, {"open5e": "deepm_nope"}]}
    assert problems(overlay, record) == [
        "data.effects.grants.0.choose.from.1: deepm_nope is no wave-1 spell (content/open5e/spell)"
    ]


# ------------------------------------------------------------------------------------------------ the gate


def test_the_contract_and_the_rules_refuse_a_broken_proposal():
    record = record_of("item", "vom_ebon-shards")
    overlay = proposal(record)
    overlay["effects"]["grants"][1]["dc"] = 99
    schema, text = problems(overlay, record)
    assert schema.startswith("data.effects.grants.1.dc: ")
    assert schema.endswith("(contract/effects.schema.json)")
    assert text == "data.effects.grants.1.dc: 99 is not in the English text"
    overlay = proposal(record)
    overlay["effects"]["active"] = "equipped"  # weaker than the item's attunement: homebrew's rules
    overlay["effects"]["grants"][0]["cost"]["charges"] = 10
    assert [problem.split(":")[0] for problem in problems(overlay, record)] == ["data.effects.active"]


def test_an_item_base_out_of_the_contract_is_refused():
    record = record_of("item", "vom_crystal-staff")
    overlay = proposal(record)
    overlay["item_base"] = {"kind": "weapon", "key": "lightsaber"}
    [found] = problems(overlay, record)
    assert found.startswith("data.item_base")


def test_coverage_and_notes_are_checked():
    record = record_of("item", "vom_wand-of-resistance")
    overlay = proposal(record)
    overlay["coverage"] = "most"
    overlay["notes"] = "a note"
    assert problems(overlay, record) == ["coverage: one of full, partial, not 'most'", "notes: a list of strings"]


def test_a_full_coverage_with_a_number_left_in_the_text_is_a_warning():
    record = item("While you wear this ring, you have darkvision out to a range of 120 feet and a +2 bonus to AC.")
    overlay = proposal(record)
    overlay["effects"]["grants"] = [grant for grant in overlay["effects"]["grants"] if grant["type"] == "sense"]
    overlay["effects"]["coverage"] = overlay["coverage"] = "full"
    assert problems(overlay, record) == []
    assert warnings(overlay, record) == ["coverage is full, but no effect states 2 of the English text"]
    overlay["coverage"] = "partial"
    assert warnings(overlay, record) == []


# ------------------------------------------------------------------------- coverage as the catalog shows it (I1)

NOTE = {"id": "note-1", "type": "note", "place": "attacks", "text": "Текст біля атак."}


def note_block(coverage: str) -> dict:
    return {"format": 1, "grants": [dict(NOTE)], "coverage": coverage}


def test_a_partial_record_that_would_ship_as_full_is_refused():
    """The record's `coverage` never merges: what the catalog shows is made of the blocks the record ships."""
    record = item("A dagger. On a hit the target is cursed until dawn.", item_type="weapon")
    dagger = {"source_key": "test_item", "item_base": {"kind": "weapon", "key": "dagger"}, "notes": []}
    only_base = {**dagger, "coverage": "partial"}
    [found] = problems(only_base, record)
    assert found.startswith("coverage is partial, but the catalog would show it full (automatic on the sheet): ")
    assert "no effects block to say partial" in found
    assert problems({**dagger, "coverage": "full"}, record) == []
    text_only = {"source_key": "test_item", "coverage": "partial", "notes": ["the curse stays text"]}
    assert problems(text_only, record) == []  # it merges nothing: the catalog shows «лише текст», no claim
    other = {**only_base, "item_base": {"kind": "other"}}
    assert problems(other, record) == []  # an `other` base applies nothing either

    full_block = {**only_base, "effects": note_block("full")}
    [found] = problems(full_block, record)
    assert found.endswith("every effects block it ships is full: mark the block whose text is left partial")
    assert problems({**only_base, "effects": note_block("partial")}, record) == []


def test_a_full_record_with_a_partial_block_is_refused():
    record = item("On a hit the target is cursed until dawn.")
    overlay = {"source_key": "test_item", "effects": note_block("partial"), "coverage": "full", "notes": []}
    assert problems(overlay, record) == ["coverage is full, but data.effects is partial"]


def test_a_subspecies_with_text_outside_its_features_says_partial_on_a_feature_block():
    record = record_of("species", "toh_pantheran")
    feature = {"name": "Hunter's Charge", "level": 1, "index": 0, "effects": note_block("full")}
    overlay = {"source_key": "toh_pantheran", "features": [feature], "coverage": "partial", "notes": []}
    [found] = problems(overlay, record, ukrainian(record))
    assert found.startswith("coverage is partial, but the catalog would show it full")
    feature["effects"]["coverage"] = "partial"
    assert problems(overlay, record, ukrainian(record)) == []
    assert shipped_coverage("species", merge_of(overlay, ukrainian(record))) == "partial"


def test_a_full_record_the_catalog_shows_partial_for_a_feature_without_a_block_is_a_warning():
    """The catalog's conservative rule (owner's ruling): a feature with text and no block leaves the entry partial."""
    record = record_of("subclass", "toh_ancient-dragons")
    feature = {"name": "Dragon Tongue", "level": 1, "index": 0, "effects": note_block("full")}
    overlay = {"source_key": "toh_ancient-dragons", "features": [feature], "coverage": "full", "notes": []}
    assert problems(overlay, record) == []
    assert "coverage is full, but the catalog would show it partial: a feature with text has no effects block" in (
        warnings(overlay, record)
    )


def merge_of(overlay: dict, record: dict) -> dict:
    return merge(record, overlay)["draft"]  # type: ignore[index]


# ------------------------------------------------------------------------------------------------- features


def test_a_feature_is_the_english_batchs_by_index_name_and_level():
    record = record_of("subclass", "toh_ancient-dragons")
    names = [(feature["name"], feature["level"]) for feature in record["draft"]["features"]]
    assert names[:2] == [("Dragon Tongue", 1), ("Wyrmling Blessing", 1)]  # two of level 1: the name says which
    overlay = proposal(record)
    assert problems(overlay, record, ukrainian(record)) == []

    wrong_name = copy.deepcopy(overlay)
    wrong_name["features"][0]["index"] = 1
    assert problems(wrong_name, record) == [
        "features.0: the English feature #1 is 'Wyrmling Blessing', not 'Dragon Tongue'"
    ]
    wrong_level = copy.deepcopy(overlay)
    wrong_level["features"][0]["level"] = 6
    [found] = problems(wrong_level, record)
    assert found.startswith("оверлей ефектів: features.0: риса #0 ('Dragon Tongue') має рівень 6, а в чернетці 1")
    out_of_range = copy.deepcopy(overlay)
    out_of_range["features"][0]["index"] = 9
    [found] = problems(out_of_range, record)
    assert "немає риси #9" in found
    no_index = copy.deepcopy(overlay)
    del no_index["features"][0]["index"]
    assert problems(no_index, record) == ["оверлей ефектів: features.0: бракує полів index"]


def test_the_ukrainian_batch_has_the_english_features_in_their_order():
    record = record_of("subclass", "toh_ancient-dragons")
    overlay = proposal(record)
    translated = ukrainian(record)
    translated["draft"]["features"].reverse()
    levels = [feature["level"] for feature in record["draft"]["features"]]
    [found] = problems(overlay, record, translated)
    assert found.startswith("the Ukrainian batch: оверлей ефектів: features.0: ")
    assert "має рівень 1, а в чернетці" in found  # its feature #0 is no longer of level 1
    translated["draft"]["features"] = [*translated["draft"]["features"][::-1], {"name": "Зайва", "level": 20}]
    assert problems(overlay, record, translated) == [
        f"the Ukrainian features (levels {[*levels, 20]}) are not the English ones (levels {levels})"
    ]


# ------------------------------------------------------------------------------------------------- the files


def write_batch(directory: Path, name: str, kind: str, *, uk: bool = True) -> tuple[Path, Path]:
    english = directory / f"{name}.en.json"
    write_json(english, fixture(kind))
    if uk:
        translated = {"records": [ukrainian(record) for record in fixture(kind)["records"]]}
        write_json(directory / f"{name}.uk.json", translated)
    out = overlay_path(english)
    write_json(out, finished(parse_batch(fixture(kind))))
    return english, out


def test_the_command_is_quiet_and_0_for_clean_files(tmp_path, capsys):
    for kind in KINDS:
        write_batch(tmp_path / kind, f"{kind}-001", kind)
    assert main([str(tmp_path)]) == 0
    assert capsys.readouterr().out == ""


def test_the_command_prints_key_and_reason_and_exits_1(tmp_path, capsys):
    _, out = write_batch(tmp_path, "vom-001", "item")
    overlay = read_json(out)
    [ring] = [record for record in overlay["records"] if record["source_key"] == "vom_slatelight-ring"]
    ring["effects"]["grants"][0]["range"] = 120
    overlay["records"].append({"source_key": "vom_no-such-item", "coverage": "partial", "notes": []})
    overlay["records"].append(copy.deepcopy(overlay["records"][0]))
    write_json(out, overlay)
    assert main([str(out)]) == 1
    lines = capsys.readouterr().out.splitlines()
    first = overlay["records"][0]["source_key"]
    assert lines == [
        f"{first}: оверлей ефектів: source_key {first} повторюється",
        "vom_slatelight-ring: data.effects.grants.0.range: 120 is not in the English text",
        "vom_no-such-item: not a record of the English batch",
    ]


def test_a_file_without_its_english_batch_or_no_overlay_is_a_problem(tmp_path, capsys):
    english, out = write_batch(tmp_path, "vom-001", "item", uk=False)
    assert check_file(out) == []  # no Ukrainian batch: checked against the English one only
    assert [finding.line() for finding in check_file(english)] == [
        f"{english}: not an effects overlay (*.effects.json)"
    ]
    english.unlink()
    assert [finding.line() for finding in check_file(out)] == [f"{out}: no English batch vom-001.en.json next to it"]
    write_json(english, fixture("item"))
    out.write_text(json.dumps({"records": {}}), encoding="utf-8")
    assert main([str(out)]) == 1
    assert capsys.readouterr().out.startswith(f"{out}: not an effects overlay: ")


@pytest.mark.parametrize("which", ["en", "uk"])
@pytest.mark.parametrize(
    ("content", "reason"),
    [
        ("{not json", "not a batch: "),
        ('{"records": {}}', 'not a batch: expected {"records": [...]}'),
        ('{"records": [{"source_key": "a"}]}', "not a batch: records.0: not a record with a source_key, a kind"),
    ],
)
def test_a_malformed_batch_is_a_line_and_exit_1_not_a_traceback(tmp_path, capsys, which, content, reason):
    """Final review M9."""
    english, out = write_batch(tmp_path, "vom-001", "item")
    batch = english.with_name(f"vom-001.{which}.json")
    batch.write_text(content, encoding="utf-8")
    assert main([str(out)]) == 1
    [line] = capsys.readouterr().out.splitlines()
    assert line.startswith(f"{batch}: {reason}")


def test_a_record_missing_from_the_ukrainian_batch_is_a_problem(tmp_path):
    english, out = write_batch(tmp_path, "vom-001", "item")
    translated = read_json(english.with_name("vom-001.uk.json"))
    key = read_json(out)["records"][0]["source_key"]
    translated["records"] = [record for record in translated["records"] if record["source_key"] != key]
    write_json(english.with_name("vom-001.uk.json"), translated)
    assert [finding.line() for finding in check_file(out)] == [f"{key}: not a record of the Ukrainian batch"]


def test_a_subspecies_without_its_parent_is_still_held_to_the_rules():
    """The builder stops at a subspecies whose parent it is not given; homebrew's rules on effects still run."""
    record = copy.deepcopy(record_of("species", "toh_pantheran"))
    record["draft"]["data"]["subrace_of"] = "homebrew/species/hb-abcdefgh23"
    proficiency = {"id": "proficiency-1", "type": "proficiency", "category": "skill", "keys": ["stealth"]}
    effects = {"format": 1, "grants": [proficiency, {**proficiency, "keys": ["perception"]}], "coverage": "partial"}
    feature = {"name": "Hunter's Charge", "level": 1, "index": 0, "effects": effects}
    overlay = {"source_key": "toh_pantheran", "features": [feature], "coverage": "partial", "notes": []}
    [found] = problems(overlay, record)
    assert found.startswith("features.0.effects.grants.1.id: ")


def test_an_effect_repeating_its_features_uses_is_refused():
    """The feature's `uses` is its counter on the sheet: the builder refuses an effect of that feature with the same
    uses (a second counter), so the checker does too."""
    record = record_of("subclass", "toh_ancient-dragons")
    feature = record["draft"]["features"][4]
    assert (feature["name"], feature["uses"]) == ("Draconic Manifestation", {"count": 1, "per": "long"})
    action = {
        "id": "action-9",
        "type": "action",
        "name": "Прояв",
        "activation": "action",
        "text": "Дією ви проявляєте.",
    }
    block = {"format": 1, "grants": [action], "coverage": "full"}
    overlay = {
        "source_key": record["source_key"],
        "features": [{"name": feature["name"], "level": feature["level"], "index": 4, "effects": block}],
        "coverage": "partial",
        "notes": [],
    }
    assert not [found for found in problems(overlay, record) if ".uses" in found]

    repeated = copy.deepcopy(overlay)
    repeated["features"][0]["effects"]["grants"][0] |= {"uses": 1, "per": "long"}
    assert problems(repeated, record) == [
        "features.4.effects.grants.0.uses: Ці використання вже є в самого вміння, і лист рахує їх там: "
        "приберіть їх з ефекту"
    ]
    other = copy.deepcopy(overlay)
    other["features"][0]["effects"]["grants"][0] |= {"uses": 1, "per": "short"}
    assert not [found for found in problems(other, record) if ".uses" in found]


def note_overlay(text: str) -> dict:
    note = {"id": "note-1", "type": "note", "place": "saving_throws", "text": text}
    return {"source_key": "test_item", "effects": {"format": 1, "grants": [note], "coverage": "partial"}} | {
        "coverage": "partial",
        "notes": [],
    }


def test_a_dies_count_and_sides_are_no_number_of_the_text():
    """M1: `1d6` states no 6: a value of 6 needs a 6 of its own."""
    record = item("While wearing it, you deal an extra 1d6 fire damage and gain a bonus to Strength saving throws.")
    bonus = {"id": "bonus-1", "type": "bonus", "target": "saving_throws:str", "value": 6}
    overlay = {"source_key": "test_item", "effects": {"format": 1, "grants": [bonus], "coverage": "partial"}}
    overlay |= {"coverage": "partial", "notes": []}
    assert problems(overlay, record) == ["data.effects.grants.0.value: 6 is not in the English text"]
    assert problems(note_overlay("Додатково 1d6 урону вогнем."), record) == []
    assert problems(note_overlay("Додатково 1d8 урону вогнем."), record) == [
        "data.effects.grants.0.text: 1d8 is not in the English text"
    ]


def test_a_sheet_text_keeps_its_signs():
    """M4: «−2 до …» in a note needs the minus in the English text."""
    record = item("While wearing it, you have a +2 bonus to Dexterity saving throws.")
    assert problems(note_overlay("+2 до рятівних кидків Спритності."), record) == []
    assert problems(note_overlay("−2 до рятівних кидків Спритності."), record) == [
        "data.effects.grants.0.text: -2 is not in the English text"
    ]


def test_a_plain_space_never_joins_a_number_to_a_hyphenated_one():
    """M5: «2 100-foot» is 2 and 100."""
    assert numbers_of("2 100-foot cubes") == [2, 100]
    assert numbers_of("1,000 gp and 1 000 gp") == [1000, 1000]


def test_a_one_charge_cost_needs_no_number():
    record = item("The rod has 3 charges. You can expend a charge as an action to cast shield.")
    spell = {"id": "spell-1", "type": "spell", "spell": {"name_en": "Shield"}, "cost": {"charges": 1}}
    block = {"format": 1, "charges": {"max": 3, "recharge": {"on": "never"}}, "grants": [spell], "coverage": "full"}
    overlay = {"source_key": "test_item", "effects": block, "coverage": "full", "notes": []}
    assert not [found for found in problems(overlay, record) if "is not in the English text" in found]


# ------------------------------------------------------------------------------------------------- backgrounds

#: Open5e's 58 background records; the batches here are synthetic, mapped from them (`map_background`).
BACKGROUND_RECORDS = {
    record["key"]: record
    for record in json.loads((FIXTURES.parent / "open5e_backgrounds.json").read_text(encoding="utf-8"))
}


def background_record(key: str) -> dict:
    raw = BACKGROUND_RECORDS[key]
    document = raw["document"]["key"]
    return {
        "source_key": key,
        "kind": "background",
        "draft": map_background(raw, document),
        "source": {"document_key": document},
    }


def pinned_backgrounds() -> list[str]:
    """The mapped backgrounds whose proposals name only keys the pinned contract has: since the pin of dnd 2a1ff49
    (Culture, Engineering, Thieves' Cant) every one that maps."""
    keys = []
    for key in BACKGROUND_RECORDS:
        try:
            found = parse_record(background_record(key))
        except Unmappable:
            continue
        grants = found["effects"]["grants"] if found and "effects" in found else []
        listed = [grant for grant in grants if grant["type"] == "proficiency" and grant["choose"]["from"] != "any"]
        if all(set(grant["choose"]["from"]) <= set(proficiency_keys(grant["category"])) for grant in listed):
            keys.append(key)
    return keys


def test_the_three_backgrounds_of_a_batch_check_clean(tmp_path):
    """Acolyte (A5E), Dungeon Robber, Diplomat (no record): the parser's overlay passes, the «+1» is in the text."""
    batch = {
        "records": [background_record(key) for key in ("a5e-ag_acolyte", "a5e-ddg_dungeon-robber", "toh_diplomat")]
    }
    english = tmp_path / "a5e-ag-001.en.json"
    write_json(english, batch)
    write_json(tmp_path / "a5e-ag-001.uk.json", {"records": [ukrainian(record) for record in batch["records"]]})
    out = overlay_path(english)
    write_json(out, parse_batch(batch))
    assert [record["source_key"] for record in read_json(out)["records"]] == [
        "a5e-ag_acolyte",
        "a5e-ddg_dungeon-robber",
    ]
    assert check_file(out) == []


@pytest.mark.parametrize("key", pinned_backgrounds())
def test_every_background_proposal_with_pinned_keys_checks_clean(key):
    record = background_record(key)
    found = parse_record(record)
    if found is None:
        return
    found.pop("_open5e")
    assert check_record(found, record, ukrainian(record)) == []


def test_pinned_backgrounds_have_the_brief_records():
    assert {"a5e-ag_acolyte", "a5e-ddg_dungeon-robber", "toh_court-servant"} <= set(pinned_backgrounds())


#: The records whose picks name Culture, Engineering or Thieves' Cant: checked since the pin of dnd 2a1ff49.
CULTURE_ENGINEERING_CANT = (
    "a5e-ag_charlatan",
    "a5e-ag_entertainer",
    "a5e-ag_guildmember",
    "a5e-ag_sage",
    "a5e-ag_trader",
    "a5e-gpg_haunted",
)


def test_the_records_that_waited_for_the_pin_are_checked():
    assert set(CULTURE_ENGINEERING_CANT) <= set(pinned_backgrounds())


#: Haunted's Silent Aid (dnd e78fb62): +2 to the passive Perception, Investigation or Insight, the player's choice.
SILENT_AID = {
    "id": "bonus-1",
    "type": "bonus",
    "value": 2,
    "choose": {"count": 1, "from": ["passive:perception", "passive:investigation", "passive:insight"]},
}


def test_a_bonus_choice_is_held_to_the_text_like_any_bonus():
    """A bonus whose target the player picks passes the pinned contract, and its value is a number of the English
    text like any bonus's: Haunted's +2, never a 12 the text does not have (its tables number 1 to 10)."""
    record = background_record("a5e-gpg_haunted")
    overlay = proposal(record)
    grants = overlay["effects"]["grants"]
    grants.append(copy.deepcopy(SILENT_AID))
    assert problems(overlay, record, ukrainian(record)) == []

    grants[-1]["value"] = 12

    assert problems(overlay, record, ukrainian(record)) == [
        f"data.effects.grants.{len(grants) - 1}.value: 12 is not in the English text"
    ]


def test_haunted_ships_silent_aid_as_a_bonus_choice_and_is_full():
    """The committed overlay: Silent Aid is the bonus, no note and no note about it; the block and the record are
    `full`, and the batch checks clean."""
    path = Path(__file__).parents[2] / "content" / "open5e" / "background" / "a5e-gpg-001.effects.json"
    [haunted] = [record for record in read_json(path)["records"] if record["source_key"] == "a5e-gpg_haunted"]

    assert haunted["effects"]["grants"][-1] == SILENT_AID
    assert all(grant["type"] != "note" for grant in haunted["effects"]["grants"])
    assert (haunted["effects"]["coverage"], haunted["coverage"], haunted["notes"]) == ("full", "full", [])
    assert check_file(path) == []


def test_a_bonus_choice_out_of_the_bonus_targets_is_refused():
    record = background_record("a5e-gpg_haunted")
    overlay = proposal(record)
    overlay["effects"]["grants"].append({**SILENT_AID, "choose": {"count": 1, "from": "any"}})

    found = problems(overlay, record, ukrainian(record))

    assert len(found) == 1 and found[0].startswith(f"data.effects.grants.{len(overlay['effects']['grants']) - 1}")


#: Acolyte's «either Insight or Persuasion» when the overlay does not grant it.
ACOLYTE_SKILL_NOT_GRANTED = (
    "data.effects.grants: the benefit lines' skill choice of 1 from insight, persuasion is not granted"
)


def test_a_skill_choice_not_in_the_benefit_line_is_refused():
    """Acolyte's line says «either Insight or Persuasion»: a pick from Insight or Stealth is not the book's (and the
    book's is then not granted)."""
    record = background_record("a5e-ag_acolyte")
    overlay = proposal(record)
    overlay["effects"]["grants"][0]["choose"]["from"] = ["insight", "stealth"]
    assert problems(overlay, record) == [
        "data.effects.grants.0.choose: a skill choice of 1 from insight, stealth is not one the benefit lines say "
        "(skill: 1 from insight, persuasion)",
        ACOLYTE_SKILL_NOT_GRANTED,
    ]
    overlay["effects"]["grants"][0]["choose"] = {"count": 1, "from": "any"}
    assert problems(overlay, record) == [
        "data.effects.grants.0.choose: a skill choice of 1 from any is not one the benefit lines say "
        "(skill: 1 from insight, persuasion)",
        ACOLYTE_SKILL_NOT_GRANTED,
    ]


def test_a_tool_choice_not_in_the_benefit_line_is_refused():
    """Court Servant's line says «One artisan's tools set of your choice»: a gaming set is not one of them, nor are
    two of them."""
    record = background_record("toh_court-servant")
    overlay = proposal(record)
    [grant] = overlay["effects"]["grants"]
    grant["choose"]["from"] = [*grant["choose"]["from"], "dice set"]
    problem, not_granted = problems(overlay, record)
    assert problem.startswith("data.effects.grants.0.choose: a tool choice of 1 from alchemist's supplies, ")
    assert not_granted.startswith(
        "data.effects.grants: the benefit lines' tool choice of 1 from alchemist's supplies, "
    )
    grant["choose"]["from"].remove("dice set")
    grant["choose"]["count"] = 2
    problem, not_granted = problems(overlay, record)
    assert problem.startswith("data.effects.grants.0.choose: a tool choice of 2 from ")
    assert not_granted.endswith(" is not granted")
    grant["choose"]["count"] = 1
    assert problems(overlay, record) == []


def test_a_proficiency_choice_of_a_background_with_no_such_line_is_refused():
    record = background_record("toh_court-servant")
    overlay = proposal(record)
    overlay["effects"]["grants"].append(
        {"id": "proficiency-2", "type": "proficiency", "category": "skill", "choose": {"count": 1, "from": ["arcana"]}}
    )
    assert problems(overlay, record) == [
        "data.effects.grants.1.choose: a skill choice of 1 from arcana is not one the benefit lines say (none)"
    ]


def test_a_language_pick_the_book_hints_at_is_no_effect():
    """Dungeon Robber's «Any six (three of them no longer spoken)» is its hinted pick (dnd 528a87b
    `languages_custom_any`, a field): the old grant of six from any language is refused, a pick the lines no longer
    say."""
    record = background_record("a5e-ddg_dungeon-robber")
    overlay = proposal(record)
    six = {"id": "proficiency-2", "type": "proficiency", "category": "language", "choose": {"count": 6, "from": "any"}}
    overlay["effects"]["grants"].insert(1, six)
    assert problems(overlay, record) == [
        "data.effects.grants.1.choose: a language choice of 6 from any is not one the benefit lines say (none)"
    ]


def test_a_book_choice_is_granted_once():
    """Acolyte's one skill from Insight or Persuasion, granted twice, is two picks where the book gives one."""
    record = background_record("a5e-ag_acolyte")
    overlay = proposal(record)
    twice = {**copy.deepcopy(overlay["effects"]["grants"][0]), "id": "proficiency-2"}
    overlay["effects"]["grants"].append(twice)
    assert problems(overlay, record) == [
        "data.effects.grants.3.choose: a skill choice of 1 from insight, persuasion is not one the benefit lines say "
        "(skill: 1 from insight, persuasion)"
    ]


def test_a_book_choice_the_overlay_omits_is_refused():
    """Acolyte's one skill from Insight or Persuasion, left out of the overlay, is a pick of the book the sheet would
    never offer."""
    record = background_record("a5e-ag_acolyte")
    overlay = proposal(record)
    del overlay["effects"]["grants"][0]
    assert problems(overlay, record) == [ACOLYTE_SKILL_NOT_GRANTED]


#: Acolyte's «+1 to Wisdom and one other ability score», as the checker names it.
ACOLYTE_ABILITY = "ability: +1 to wis; +1 to 1 of cha, con, dex, int, str"


def test_an_ability_increase_the_overlay_omits_is_refused():
    record = background_record("a5e-ag_acolyte")
    overlay = proposal(record)
    fixed, choice = overlay["effects"]["grants"][1:]
    overlay["effects"]["grants"].remove(fixed)
    assert problems(overlay, record) == [
        "data.effects.grants: the benefit lines' ability bonus +1 to wis is not granted"
    ]
    overlay["effects"]["grants"].insert(1, fixed)
    overlay["effects"]["grants"].remove(choice)
    assert problems(overlay, record) == [
        "data.effects.grants: the benefit lines' ability bonus +1 to 1 of cha, con, dex, int, str is not granted"
    ]


@pytest.mark.parametrize(
    ("index", "change", "given", "said"),
    [
        (1, {"ability": "int"}, "+1 to int", "+1 to wis"),
        (1, {"value": 2}, "+2 to wis", "+1 to wis"),
        (
            2,
            {"choose": {"count": 2, "from": ["cha", "con", "dex", "int", "str"]}},
            "+1 to 2 of cha, con, dex, int, str",
            "+1 to 1 of cha, con, dex, int, str",
        ),
        (
            2,
            {"choose": {"count": 1, "from": ["cha", "con", "dex", "int", "str", "wis"]}},
            "+1 to 1 of cha, con, dex, int, str, wis",
            "+1 to 1 of cha, con, dex, int, str",
        ),
    ],
)
def test_an_ability_increase_not_the_books_is_refused(index, change, given, said):
    """A wrong increase is one the lines do not say, and the book's own is then not granted."""
    record = background_record("a5e-ag_acolyte")
    overlay = proposal(record)
    overlay["effects"]["grants"][index].update(change)
    found = problems(overlay, record)
    assert (
        f"data.effects.grants.{index}: an ability bonus {given} is not one the benefit lines say ({ACOLYTE_ABILITY})"
        in found
    )
    assert f"data.effects.grants: the benefit lines' ability bonus {said} is not granted" in found


def test_an_ability_increase_of_a_background_with_no_such_line_is_refused():
    """Court Servant (Tome of Heroes) says no ability score: an increase is made up."""
    record = background_record("toh_court-servant")
    overlay = proposal(record)
    overlay["effects"]["grants"].append(
        {"id": "ability-1", "type": "ability", "ability": "cha", "mode": "bonus", "value": 1}
    )
    assert problems(overlay, record) == [
        "data.effects.grants.1: an ability bonus +1 to cha is not one the benefit lines say (none)"
    ]


def test_an_ability_increase_granted_twice_is_refused():
    record = background_record("a5e-ag_acolyte")
    overlay = proposal(record)
    overlay["effects"]["grants"].append({**copy.deepcopy(overlay["effects"]["grants"][1]), "id": "ability-9"})
    assert problems(overlay, record) == [
        f"data.effects.grants.3: an ability bonus +1 to wis is not one the benefit lines say ({ACOLYTE_ABILITY})"
    ]


# ------------------------------------------------------------------------------- own languages (dnd 528a87b)


def language_overlay(*languages: object, choose: bool = False) -> tuple[dict, dict]:
    """An item that grants a language: its record and its overlay record, the languages as `keys` (or as a
    `choose.from` of one)."""
    record = item("While you wear this torc, you can speak and understand Void Speech or Abyssal.")
    grant: dict = {"id": "speech", "type": "proficiency", "category": "language"}
    grant.update({"choose": {"count": 1, "from": list(languages)}} if choose else {"keys": list(languages)})
    effects = {"format": 1, "grants": [grant], "coverage": "full"}
    return record, {"source_key": "test_item", "effects": effects, "coverage": "full", "notes": []}


@pytest.mark.parametrize("choose", [False, True])
def test_an_own_language_in_ukrainian_checks_clean(choose):
    void = {"custom": {"name_en": "Void Speech", "name_uk": "мова Порожнечі"}}
    record, overlay = language_overlay("abyssal", void, choose=choose)

    assert problems(overlay, record) == []


@pytest.mark.parametrize("choose", [False, True])
@pytest.mark.parametrize("name_uk", ["Void Speech", "Voidspeak"])
def test_an_own_language_left_in_english_is_not_translated(choose, name_uk):
    """The sheet shows `name_uk` as it is: still the English, or with no Ukrainian letter, it is not translated."""
    void = {"custom": {"name_en": "Void Speech", "name_uk": name_uk}}
    record, overlay = language_overlay("abyssal", void, choose=choose)
    where = "choose.from" if choose else "keys"

    assert problems(overlay, record) == [
        f"data.effects.grants.0.{where}.1.custom.name_uk: «{name_uk}» is not translated (the sheet shows it as it is)"
    ]


def test_an_own_language_in_a_feature_is_checked_too():
    record = record_of("subclass", "toh_ancient-dragons")
    overlay = proposal(record)
    grant = {"id": "speech", "type": "proficiency", "category": "language"}
    overlay["features"][0]["effects"]["grants"].append(
        {**grant, "keys": [{"custom": {"name_en": "Wyrmspeech", "name_uk": "Wyrmspeech"}}]}
    )

    path = "features.0.effects.grants.1.keys.0.custom.name_uk"
    assert f"{path}: «Wyrmspeech» is not translated (the sheet shows it as it is)" in problems(overlay, record)
