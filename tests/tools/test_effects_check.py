"""`tools.effects.check`: an overlay held to the contract, homebrew's rules and the record's English text. The
records are the parser's fixtures (`fixtures/effects/`, real records of the committed batches) and a few synthetic
ones."""

import copy
import json
from pathlib import Path

import pytest

from homebrew.authoring.domain.entry import source_entry_id
from homebrew.imports.effects import parse_overlay
from tools.effects.check import Batches, check_file, check_overlay, check_record, main
from tools.effects.common import KINDS, overlay_path, wave1_spell_keys
from tools.effects.parse import parse_batch, parse_record
from tools.open5e.common import read_json, write_json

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


# --------------------------------------------------------------------------------------------- the parser's files


@pytest.mark.parametrize("kind", KINDS)
def test_the_parsers_proposals_are_clean(kind):
    batch = fixture(kind)
    english = {record["source_key"]: record for record in batch["records"]}
    translated = {key: ukrainian(record) for key, record in english.items()}
    overlay = parse_overlay(parse_batch(batch))
    assert overlay.records
    assert check_overlay(overlay, Batches(english, translated)) == []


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
    write_json(out, parse_batch(fixture(kind)))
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
