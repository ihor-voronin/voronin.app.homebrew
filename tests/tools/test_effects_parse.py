"""`tools.effects.parse`: proposals of what an Open5e record grants, read from its English text. The fixtures in
`fixtures/effects/` are real records of the committed batches, recorded as they are."""

import ast
import json
import re
from pathlib import Path

import pytest

from homebrew.authoring.domain.build import build_records
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.imports.effects import merge, resolve_spells
from tools.effects.common import (
    BENEFIT_HEADINGS,
    KINDS,
    background_benefits,
    background_reading,
    dice,
    overlay_path,
    spell_index,
)
from tools.effects.parse import (
    OPEN5E_SPELLS_NOTE,
    OverlayExists,
    item_base,
    main,
    parse_batch,
    parse_file,
    parse_record,
)
from tools.open5e.backgrounds import read_benefits
from tools.open5e.common import OUT_DIR, read_json
from tools.open5e.map import Unmappable, map_background

FIXTURES = Path(__file__).parent / "fixtures" / "effects"
ENTRY_ID = "hb-abcdefgh23"
#: What a `{"open5e": key}` spell becomes for building (the import resolves it to the wave-1 spell's entry).
RESOLVED_SPELL = {"homebrew": "hb-spell23456"}


@pytest.fixture(scope="module")
def contract() -> JsonFormatContract:
    return JsonFormatContract.load(repo_contract_dir())


def fixture(kind: str) -> dict:
    return read_json(FIXTURES / f"{kind}.en.json")


@pytest.fixture(scope="module")
def parsed() -> dict[str, dict]:
    """Every fixture record's overlay record by source key (None: the parser found nothing)."""
    found = {}
    for kind in KINDS:
        for record in fixture(kind)["records"]:
            result = parse_record(record)
            if result is not None:
                result.pop("_open5e")
            found[record["source_key"]] = result
    return found


def grants(result: dict) -> list[dict]:
    blocks = [result["effects"]] if "effects" in result else []
    blocks += [feature["effects"] for feature in result.get("features", [])]
    return [grant for block in blocks for grant in block["grants"]]


def item(name: str, text: str, **data) -> dict:
    """A synthetic item record (for the cases the committed batches don't have)."""
    base = {"item_type": "wondrous item", "attunement": False, "base_item": None, "group": None}
    return {
        "source_key": "test_item",
        "kind": "item",
        "draft": {"name_uk": name, "name_en": name, "text_uk": text, "data": {**base, **data}, "features": []},
    }


# ---------------------------------------------------------------------------------------------------- items


def test_a_magic_weapon_gets_its_base_and_bonus(parsed):
    chainbreaker = parsed["vom_chainbreaker-shortsword"]
    assert {key: chainbreaker[key] for key in ("source_key", "item_base", "magic_bonus")} == {
        "source_key": "vom_chainbreaker-shortsword",
        "item_base": {"kind": "weapon", "key": "shortsword"},
        "magic_bonus": 1,
    }
    # Its advantage against chains has no number, but the rules don't express it: partial, a note for the agents.
    assert chainbreaker["coverage"] == "partial"
    assert [note.split(":")[0] for note in chainbreaker["notes"]] == ["advantage or disadvantage (left to the agents)"]


def test_a_record_is_full_when_everything_is_expressed():
    text = "You gain a +2 bonus to attack and damage rolls made with this magic weapon."
    result = parse_record(item("Longsword", text, item_type="weapon", base_item="Longsword", group="martial weapon"))
    assert (result["magic_bonus"], result["coverage"], result["notes"]) == (2, "full", [])


def test_an_armor_or_shield_bonus_to_ac_is_its_magic_bonus(parsed):
    chain = parsed["vom_chillblain-chain-mail"]
    assert chain["item_base"] == {"kind": "armor", "key": "chain mail"}
    assert chain["magic_bonus"] == 1
    assert grants(chain) == [{"id": "defense-1", "type": "defense", "mode": "resistance", "damage": ["cold"]}]
    shield = parsed["vom_zephyr-shield"]
    assert (shield["item_base"], shield["magic_bonus"]) == ({"kind": "shield", "key": "shield"}, 2)


def test_bonuses_to_ac_and_saving_throws_of_a_cloak(parsed):
    cloak = parsed["vom_cloak-of-sails"]
    assert cloak["effects"] == {
        "format": 1,
        "active": "attuned",
        "grants": [
            {"id": "armor-class-1", "type": "armor_class", "mode": "bonus", "value": 1},
            {"id": "bonus-1", "type": "bonus", "target": "saving_throws", "value": 1},
        ],
        "coverage": "full",
    }


def test_ac_without_a_shield_and_an_unarmored_formula(parsed):
    assert grants(parsed["vom_briarthorn-bracers"]) == [
        {"id": "armor-class-1", "type": "armor_class", "mode": "bonus", "value": 1, "when": ["no_shield"]}
    ]
    assert {
        "id": "armor-class-1",
        "type": "armor_class",
        "mode": "base",
        "value": 16,
        "add": ["dex"],
        "when": ["unarmored", "no_shield"],
    } in grants(parsed["vom_crown-of-the-pharaoh"])


def test_spell_bonuses(parsed):
    assert grants(parsed["vom_rod-of-the-infernal-realms"]) == [
        {"id": "bonus-1", "type": "bonus", "target": "attack:spell", "value": 2},
        {"id": "bonus-2", "type": "bonus", "target": "spell_dc", "value": 2},
    ]


def test_charges_and_the_spells_they_cast(parsed):
    staff = parsed["vom_crystal-staff"]
    effects = staff["effects"]
    assert effects["charges"] == {"max": 10, "recharge": {"on": "dawn", "amount": "1d6+4"}}
    spells = [(grant["spell"], grant["cost"], grant["dc"]) for grant in effects["grants"]]
    assert spells == [
        ({"name_en": "Color Spray"}, {"charges": 1}, "own"),
        ({"open5e": "deepm_confound-senses"}, {"charges": 3}, "own"),
        ({"name_en": "Confusion"}, {"charges": 4}, "own"),
        ({"name_en": "Hypnotic Pattern"}, {"charges": 3}, "own"),
        ({"open5e": "kp_jeweled-fissure"}, {"charges": 3}, "own"),
        ({"open5e": "deepm_prismatic-ray"}, {"charges": 5}, "own"),
        ({"name_en": "Prismatic Spray"}, {"charges": 7}, "own"),
    ]
    assert [grant["id"] for grant in effects["grants"]] == [f"spell-{n}" for n in range(1, 8)]
    # Jeweled Fissure is kp's (taken 2026-12-04, translated in `spell/kp-001.uk.json`): a wave-1 spell with a
    # Ukrainian record, so a ref the import resolves (`spell_index`), no longer a note.
    assert not any("jeweled fissure" in note for note in staff["notes"])
    # «If you expend the last charge, roll a d20 …» stays for the agents (the sheet's text is Ukrainian).
    assert staff["coverage"] == "partial"
    assert any("last charge" in note for note in staff["notes"])


def test_one_spell_for_a_charge(parsed):
    wand = parsed["vom_wand-of-resistance"]["effects"]
    assert wand["charges"] == {"max": 3, "recharge": {"on": "dawn", "amount": "all"}}
    assert wand["grants"] == [
        {"id": "spell-1", "type": "spell", "spell": {"name_en": "Resistance"}, "cost": {"charges": 1}}
    ]


def test_a_spell_once_a_day_with_its_level_and_dc(parsed):
    assert grants(parsed["vom_heliotrope-heart"]) == [
        {
            "id": "spell-1",
            "type": "spell",
            "spell": {"name_en": "False Life"},
            "cast_level": 2,
            "uses": 1,
            "per": "dusk",
        }
    ]
    assert parsed["vom_heliotrope-heart"]["coverage"] == "full"
    assert {
        "id": "spell-1",
        "type": "spell",
        "spell": {"name_en": "Faerie Fire"},
        "uses": 1,
        "per": "dawn",
        "dc": 15,
    } in grants(parsed["vom_slatelight-ring"])


def test_spells_at_will_and_a_choice_of_spells(parsed):
    mantle = parsed["vom_tenebrous-mantle"]
    assert [grant["spell"] for grant in grants(mantle) if grant["type"] == "spell"] == [
        {"name_en": "Darkness"},
        {"name_en": "Misty Step"},
    ]
    assert any("choose among several" in note for note in mantle["notes"])
    cantrip = grants(parsed["vom_ebon-shards"])[-1]
    assert cantrip == {"id": "spell-4", "type": "spell", "spell": {"open5e": "deepm_crushing-curse"}}


def test_defenses_senses_speeds_and_abilities(parsed):
    assert {"id": "sense-1", "type": "sense", "sense": "darkvision", "range": 60} in grants(
        parsed["vom_slatelight-ring"]
    )
    assert grants(parsed["vom_ring-of-the-dolphin"]) == [
        {"id": "speed-1", "type": "speed", "movement": "swim", "mode": "set", "value": 40}
    ]
    assert grants(parsed["vom_crocodile-hide-armor"]) == [
        {"id": "speed-1", "type": "speed", "movement": "swim", "mode": "equal_walk"}
    ]
    assert grants(parsed["vom_aurochs-bracers"]) == [
        {"id": "ability-1", "type": "ability", "ability": "str", "mode": "set", "value": 19}
    ]
    assert {"id": "defense-1", "type": "defense", "mode": "immunity", "damage": ["lightning"]} in grants(
        parsed["vom_lightning-rod"]
    )


def test_strict_attunement(parsed):
    """Owner's decision 8: an item that needs attunement applies its effects only attuned; the others use the
    contract's default (equipped) and say no condition."""
    assert parsed["vom_ebon-shards"]["effects"]["active"] == "attuned"
    assert "active" not in parsed["vom_crystal-staff"]["effects"]
    assert "active" not in parsed["vom_briarthorn-bracers"]["effects"]


def test_base_items_from_open5e_data_and_names():
    assert item_base({"item_type": "weapon", "base_item": "Crossbow, hand", "group": "martial weapon"}, "X") == (
        {"kind": "weapon", "key": "hand crossbow"},
        None,
    )
    assert item_base({"item_type": "armor", "base_item": None}, "Half Plate of Warding (+1)")[0] == {
        "kind": "armor",
        "key": "half plate",
    }
    assert item_base({"item_type": "armor", "base_item": None}, "Studded-Leather of Warding (+1)")[0] == {
        "kind": "armor",
        "key": "studded leather",
    }
    assert item_base({"item_type": "ammunition", "base_item": None}, "Web Arrows")[0] == {
        "kind": "ammunition",
        "key": "arrow",
    }
    assert item_base({"item_type": "ammunition", "base_item": None}, "Fog Stone") == (
        None,
        "ammunition without a base item dnd knows",
    )
    assert item_base({"item_type": "wondrous item", "base_item": None}, "Cloak") == (None, None)


def test_temporary_items_get_no_effects(parsed):
    """Owner's decision 2: potions and scrolls stay text."""
    assert parsed["vom_hardening-polish"] is None


def test_an_item_of_several_versions_is_left_for_review(parsed):
    spearbiter = parsed["vom_adamantine-spearbiter"]
    assert "effects" not in spearbiter
    assert "magic_bonus" not in spearbiter
    assert spearbiter["notes"] == ["the text describes several versions of the item: effects left for review"]


# ---------------------------------------------------------------------------------------------------- Review Focus 2


def test_recharge_dice_are_canonical(parsed):
    assert parsed["vom_wand-of-harrowing"]["effects"]["charges"] == {
        "max": 7,
        "recharge": {"on": "dawn", "amount": "1d6+1"},
    }
    assert dice("1d6 + 1") == "1d6+1"
    assert dice("2 d 8 - 2") == "2d8-2"
    assert dice("1d7") is None


def test_recharge_all_and_never(parsed):
    assert parsed["vom_wand-of-resistance"]["effects"]["charges"]["recharge"] == {"on": "dawn", "amount": "all"}
    assert parsed["vom_amulet-of-whirlwinds"]["effects"]["charges"] == {"max": 9, "recharge": {"on": "never"}}


def test_recharge_at_dusk_and_midnight(parsed):
    assert parsed["vom_ebon-shards"]["effects"]["charges"]["recharge"] == {"on": "dusk", "amount": "1d6+4"}
    umbral = parsed["vom_umbral-staff"]
    assert umbral["effects"]["charges"]["recharge"] == {"on": "dawn", "amount": "2d8+4"}
    assert any("midnight: proposed as dawn" in note for note in umbral["notes"])


@pytest.mark.parametrize(
    ("sentence", "recharge"),
    [
        ("It regains all expended charges when you finish a long rest.", {"on": "long", "amount": "all"}),
        ("It regains 2 expended charges when you finish a short or long rest.", {"on": "short", "amount": 2}),
        ("It regains 1d4 expended charges daily at sunset.", {"on": "dusk", "amount": "1d4"}),
        ("It regains 1 charge when you take lightning damage.", {"on": "special"}),
    ],
)
def test_recharge_phrasings(sentence, recharge):
    text = f"The wand has 5 charges. While holding it, you can expend 1 charge to cast the shield spell. {sentence}"
    result = parse_record(item("Wand", text))
    assert result["effects"]["charges"]["recharge"] == recharge


def test_charges_with_a_condition_are_no_count(parsed):
    rod = parsed["vom_lightning-rod"]
    assert "charges" not in rod["effects"]
    assert any("a charge count with a condition" in note for note in rod["notes"])


# ---------------------------------------------------------------------------------------------------- Review Focus 5


def test_a_bonus_to_attack_rolls_only_is_reported_not_a_magic_bonus(parsed):
    for key in ("vom_dimensional-net", "vom_bullseye-arrow"):
        assert "magic_bonus" not in parsed[key]
        assert any("attack rolls only" in note for note in parsed[key]["notes"])


@pytest.mark.parametrize(
    ("name", "sentence", "bonus", "note"),
    [
        (
            "Longsword +1",
            "You gain a +1 bonus to attack rolls made with this magic weapon.",
            None,
            "attack rolls only",
        ),
        ("Longsword +1", "You gain a +2 bonus to attack and damage rolls made with this magic weapon.", None, "+1"),
        ("Longsword +1", "You gain a +1 bonus to attack and damage rolls made with this magic weapon.", 1, None),
        ("Longsword", "You gain a +3 bonus to attack and damage rolls made with this magic weapon.", 3, None),
    ],
)
def test_a_plus_in_the_name_is_cross_checked(name, sentence, bonus, note):
    record = item(name, sentence, item_type="weapon", base_item="Longsword", group="martial weapon")
    result = parse_record(record)
    assert result.get("magic_bonus") == bonus
    if note:
        assert any(note in line for line in result["notes"])
        assert result["coverage"] == "partial"
    else:
        assert result["notes"] == []


def test_a_name_bonus_the_text_makes_conditional_is_left_for_review(parsed):
    warding = parsed["vom_plate-of-warding-2"]
    assert warding["item_base"] == {"kind": "armor", "key": "plate"}
    assert "magic_bonus" not in warding
    assert "the name says +2, the text no unconditional bonus: magic bonus left for review" in warding["notes"]


# ---------------------------------------------------------------------------------------------------- conditions


@pytest.mark.parametrize(
    ("key", "note"),
    [
        ("vom_staff-of-midnight", "+1 bonus with a condition"),
        ("vom_encouraging-half-plate", "+1 bonus with a condition"),
        ("a5e-ag_dual-wielding-expert", "+1 bonus with a condition"),
        ("toh_mutated", "+1 bonus with a condition"),
        ("toh_circle-of-crystals", "resistance with a condition"),
    ],
)
def test_a_conditional_number_is_a_note_never_an_effect(parsed, key, note):
    """Owner's decision 9: «in dim light», «each friendly creature», «while wielding … in each hand», one option of
    several, «while your skin is crystalline»: notes for the agents, no numeric effect."""
    result = parsed[key]
    assert any(note in line for line in result["notes"])
    numeric = [grant for grant in grants(result) if grant["type"] in ("armor_class", "bonus", "defense")]
    assert numeric == []


@pytest.mark.parametrize(
    "sentence",
    [
        "You gain a +1 bonus to AC against attacks made by undead.",
        "While you are raging, you have resistance to fire damage.",
        "When you hit a creature, you gain a +2 bonus to saving throws until the end of your turn.",
        "As an action, you can gain a +1 bonus to AC for 1 minute.",
        "While on board a ship, you have a swimming speed of 30 feet.",
    ],
)
def test_conditions_in_a_sentence(sentence):
    result = parse_record(item("Charm", sentence))
    assert "effects" not in result
    assert result["coverage"] == "partial"
    assert result["notes"]


def test_the_items_own_state_is_no_condition():
    text = "While wearing this cloak, you gain a +1 bonus to AC, and you have resistance to fire damage."
    assert [grant["type"] for grant in grants(parse_record(item("Cloak", text)))] == ["armor_class", "defense"]


# ---------------------------------------------------------------------------------------------------- feats


def test_feat_ability_increases(parsed):
    assert grants(parsed["toh_diehard"]) == [
        {"id": "ability-1", "type": "ability", "ability": "con", "mode": "bonus", "value": 1, "cap": 20}
    ]
    assert grants(parsed["a5e-ag_athletic"]) == [
        {
            "id": "ability-1",
            "type": "ability",
            "mode": "bonus",
            "value": 1,
            "cap": 20,
            "choose": {"count": 1, "from": ["str", "dex"]},
        }
    ]
    tenacious = parsed["a5e-ag_tenacious"]
    assert "effects" not in tenacious
    assert any("tied to an earlier choice" in note for note in tenacious["notes"])


def test_feat_proficiencies(parsed):
    assert {"id": "proficiency-1", "type": "proficiency", "category": "armor", "keys": ["medium", "shield"]} in grants(
        parsed["a5e-ag_moderately-outfitted"]
    )
    assert {
        "id": "proficiency-1",
        "type": "proficiency",
        "category": "weapon",
        "choose": {"count": 4, "from": "any"},
    } in grants(parsed["a5e-ag_weapons-specialist"])
    assert grants(parsed["toh_stalker"]) == [
        {"id": "proficiency-1", "type": "proficiency", "category": "skill", "keys": ["stealth", "survival"]}
    ]


def test_feat_bonuses(parsed):
    assert grants(parsed["a5e-ag_attentive"]) == [
        {"id": "bonus-1", "type": "bonus", "target": "initiative", "value": 5}
    ]
    assert [grant["target"] for grant in grants(parsed["a5e-ag_intuitive"]) if grant["type"] == "bonus"] == [
        "passive:perception",
        "passive:investigation",
    ]


# ---------------------------------------------------------------------------------------------------- features


def test_subclass_features(parsed):
    dragons = parsed["toh_ancient-dragons"]
    assert dragons["features"] == [
        {
            "name": "Dragon Tongue",
            "level": 1,
            "index": 0,
            "effects": {
                "format": 1,
                "grants": [
                    {"id": "proficiency-1", "type": "proficiency", "category": "language", "keys": ["draconic"]}
                ],
                "coverage": "full",
            },
        }
    ]
    # The blessings are options to choose among: their darkvision and swimming speed are notes.
    assert any("Wyrmling Blessing (1): darkvision" in note for note in dragons["notes"])
    serpent = {feature["name"]: grants(feature) for feature in parsed["toh_serpent-domain"]["features"]}
    assert serpent["Serpent's Blood"] == [
        {"id": "defense-1", "type": "defense", "mode": "immunity", "conditions": ["poisoned"]},
        {"id": "defense-2", "type": "defense", "mode": "resistance", "damage": ["poison"]},
    ]
    # «… and with martial weapons that have the Finesse property»: narrowed, so no key, a note.
    assert serpent["Envenomed"][1] == {
        "id": "proficiency-2",
        "type": "proficiency",
        "category": "tool",
        "keys": ["poisoner's kit"],
    }
    assert not any(grant.get("category") == "weapon" for grant in serpent["Envenomed"])


def test_feature_ids_are_unique_across_the_record(parsed):
    body = parsed["toh_resonant-body"]
    ids = [grant["id"] for grant in grants(body)]
    assert ids == ["defense-1", "sense-1", "spell-1"]


def test_species_without_features_have_nothing(parsed):
    """A species' own proficiencies, senses and resistances are its mechanics record's: effects are its features'."""
    assert parsed["toh_alseid"] is None
    assert parsed["toh_pantheran"] is None


# ---------------------------------------------------------------------------------------- review round 1 (real texts)


def feature_grants(result: dict, name: str) -> list[dict]:
    return [grant for feature in result.get("features", []) if feature["name"] == name for grant in grants(feature)]


def test_damage_dealt_by_something_is_a_condition(parsed):
    """«resistance to … damage dealt by the breath weapons of dragons», «can't be charmed, frightened, or possessed
    by undead», «can't be restrained or petrified by cold or ice»: notes."""
    tarian = parsed["vom_tarian-graddfeydd-ddraig"]
    assert [grant for grant in grants(tarian) if grant["type"] == "defense"] == []
    assert any("resistance with a condition" in note for note in tarian["notes"])
    comfort = parsed["vom_ring-of-lights-comfort"]
    assert "effects" not in comfort
    assert any("condition immunity with a condition" in note for note in comfort["notes"])
    icewalker = feature_grants(parsed["toh_oath-of-the-hearth"], "Icewalker")
    assert icewalker == [{"id": "defense-1", "type": "defense", "mode": "resistance", "damage": ["cold"]}]


def test_the_opening_after_a_level_intro_is_a_condition(parsed):
    """«Beginning at 11th level, when you have no Turbulence dice, …, and you have resistance to fire damage»."""
    still = parsed["toh_way-of-the-still-waters"]
    assert feature_grants(still, "Duality of Water") == []
    assert any("Duality of Water (11): resistance with a condition" in note for note in still["notes"])


def test_bullets_under_no_header_are_notes(parsed):
    """Retribution Armor's bullets follow a sentence that is no «…:» header: what they are a list of is lost."""
    armor = parsed["vom_retribution-armor"]
    assert "effects" not in armor
    assert armor["magic_bonus"] == 1
    assert any("darkvision with a condition" in note for note in armor["notes"])


def test_a_comma_separated_choice_of_spells_is_a_note(parsed):
    """«cast the augury, comprehend languages, or identify spell, but only as a ritual» (one use for all three)."""
    herald = parsed["toh_path-of-the-herald"]
    assert feature_grants(herald, "Lorekeeper") == []
    assert any("Lorekeeper (6): a spell to choose among several" in note for note in herald["notes"])


def test_a_starred_spell_is_only_a_wave1_spell(parsed):
    """«frostbite*» is Deep Magic's Frostbite, not dnd's: no wave-1 spell of that name, so a note."""
    staff = parsed["vom_staff-of-winter-and-ice"]
    spells = [grant["spell"] for grant in grants(staff) if grant["type"] == "spell"]
    assert {"name_en": "Frostbite"} not in spells
    assert {"open5e": "deepm_boreass-breath"} in spells
    assert any("(«frostbite* (5 charges)»)" in note for note in staff["notes"])
    # «the chill touch or ray of frost spell»: a choice.
    assert any("a spell to choose among several" in note for note in staff["notes"])


def test_a_name_that_says_another_base_item_is_left_for_review(parsed):
    trident = parsed["vom_trident-of-the-vortex"]
    assert "item_base" not in trident
    assert "magic_bonus" not in trident
    assert trident["notes"][0] == "the name says trident, Open5e's base item is «Whip»: left for review"


def test_a_spaced_plus_is_a_bonus(parsed):
    """«You gain a + 1 bonus to attack and damage rolls made with this magic weapon»."""
    assert parsed["vom_shepherds-flail"]["magic_bonus"] == 1


def test_an_unexpressed_proficiency_or_spell_makes_a_feature_partial(parsed):
    """Stalking Savant's second proficiency (Stealth) is read now; Forest's Defender's «you learn the shillelagh
    cantrip» stays text, so the block is partial."""
    savant = parsed["toh_courser-mage"]["features"][0]
    assert savant["name"] == "Stalking Savant"
    assert [grant["keys"] for grant in grants(savant)] == [["longbow", "shortbow"], ["stealth"]]
    [defender] = [feature for feature in parsed["toh_old-wood"]["features"] if feature["name"] == "Forest's Defender"]
    assert grants(defender) == [
        {"id": "proficiency-1", "type": "proficiency", "category": "armor", "keys": ["shield"]}
    ]
    assert defender["effects"]["coverage"] == "partial"


def test_an_unexpressed_resistance_makes_an_item_partial():
    text = "You gain a +1 bonus to AC. You are immune to the effects of high altitude."
    result = parse_record(item("Cloak", text))
    assert grants(result) == [{"id": "armor-class-1", "type": "armor_class", "mode": "bonus", "value": 1}]
    assert result["coverage"] == "partial"


# ---------------------------------------------------------------------------------------------------- the file


def test_the_file_notes_say_how_open5e_spells_are_resolved():
    overlay = parse_batch(fixture("item"))
    assert overlay["notes"] == [OPEN5E_SPELLS_NOTE]
    assert "notes" not in parse_batch(fixture("feat"))
    keys = {
        record["source_key"] for path in (OUT_DIR / "spell").glob("*.en.json") for record in read_json(path)["records"]
    }
    refs = [
        grant["spell"]["open5e"]
        for record in overlay["records"]
        for grant in grants(record)
        if "open5e" in grant.get("spell", {})
    ]
    assert refs
    assert set(refs) <= keys


def test_only_records_with_findings_in_batch_order():
    overlay = parse_batch(fixture("species"))
    assert [record["source_key"] for record in overlay["records"]] == ["toh_mutated"]
    batch_order = [record["source_key"] for record in fixture("item")["records"]]
    keys = [record["source_key"] for record in parse_batch(fixture("item"))["records"]]
    assert keys == [key for key in batch_order if key in keys]


def test_reruns_give_byte_identical_files(tmp_path):
    """Review Focus 4."""
    for kind in KINDS:
        batch = tmp_path / kind / f"{kind}-001.en.json"
        batch.parent.mkdir()
        batch.write_bytes((FIXTURES / f"{kind}.en.json").read_bytes())
        first = parse_file(batch).read_bytes()
        spell_index.cache_clear()
        assert parse_file(batch, force=True).read_bytes() == first
        assert first.endswith(b"\n")
        assert b"\r\n" not in first


def test_the_command_writes_the_overlay_next_to_each_batch(tmp_path, capsys):
    batch = tmp_path / "item" / "vom-001.en.json"
    batch.parent.mkdir()
    batch.write_bytes((FIXTURES / "item.en.json").read_bytes())
    assert main([str(batch.parent)]) == 0
    out = overlay_path(batch)
    assert out == batch.with_name("vom-001.effects.json")
    assert json.loads(out.read_text(encoding="utf-8")) == parse_batch(fixture("item"))
    assert f"{out}: " in capsys.readouterr().out


def test_an_overlay_already_there_is_never_overwritten_without_force(tmp_path, capsys):
    """The agents' completed overlay survives a re-run of the parser (final review I2); `--force` writes over it."""
    batch = tmp_path / "item" / "vom-001.en.json"
    batch.parent.mkdir()
    batch.write_bytes((FIXTURES / "item.en.json").read_bytes())
    other = batch.with_name("vom-002.en.json")
    other.write_bytes(batch.read_bytes())
    out = overlay_path(batch)
    out.write_text('{"records": []}\n', encoding="utf-8")

    with pytest.raises(OverlayExists):
        parse_file(batch)
    assert main([str(batch.parent)]) == 1
    assert out.read_text(encoding="utf-8") == '{"records": []}\n'
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == f"{out}: exists, not overwritten (--force writes over it)"
    assert lines[1].startswith(f"{overlay_path(other)}: ")  # the other batches are still written
    assert overlay_path(other).exists()

    assert main(["--force", str(batch)]) == 0
    assert json.loads(out.read_text(encoding="utf-8")) == parse_batch(fixture("item"))


def test_an_overlay_path_needs_an_english_batch():
    with pytest.raises(ValueError, match="not an English batch"):
        overlay_path(Path("vom-001.uk.json"))


# ----------------------------------------------------------------------------------------------- every proposal builds


def merged(record: dict, overlay: dict) -> dict:
    """The batch record's draft with the overlay merged as the import merges it (`homebrew.imports.effects`), a
    wave-1 spell resolved."""
    draft = merge(record, overlay)["draft"]
    resolve_spells(draft, lambda key: RESOLVED_SPELL["homebrew"])
    return draft


def problems(kind: str, draft: dict, contract) -> set[tuple[str, str]]:
    built = build_records(ENTRY_ID, kind, Draft.from_json(draft), contract)
    return {(problem.path, problem.message_uk) for problem in built} if isinstance(built, list) else set()


def batches() -> list[tuple[str, Path]]:
    found = [(kind, path) for kind in KINDS for path in sorted((OUT_DIR / kind).glob("*.en.json"))]
    found += [(kind, FIXTURES / f"{kind}.en.json") for kind in KINDS]
    return found


@pytest.mark.parametrize(("kind", "path"), batches(), ids=lambda value: getattr(value, "name", value))
def test_every_proposal_builds_and_says_only_numbers_of_its_text(kind, path, contract):
    """The gate (Global Constraints): merged into the draft, a proposal adds no problem to what the draft already
    has (the builder runs the contract's schema and homebrew's `effects_problems`); and every number in it is in
    the record's English text."""
    batch = read_json(path)
    by_key = {record["source_key"]: record for record in batch["records"]}
    for overlay in parse_batch(batch)["records"]:
        record = by_key[overlay["source_key"]]
        before = problems(kind, record["draft"], contract)
        after = problems(kind, merged(record, overlay), contract)
        assert after - before == set(), overlay["source_key"]
        texts = [record["draft"]["text_uk"], *(feature["text_uk"] for feature in record["draft"]["features"])]
        assert_numbers_in_text(overlay, " ".join(texts))


def test_the_build_gate_refuses_a_broken_proposal(contract):
    """What the gate above would catch: a weaker condition than attunement, a cost beyond the charges, a DC out of
    the contract's bounds."""
    [record] = [record for record in fixture("item")["records"] if record["source_key"] == "vom_ebon-shards"]
    overlay = parse_record(record)
    overlay.pop("_open5e")
    overlay["effects"]["active"] = "equipped"
    overlay["effects"]["grants"][0]["cost"]["charges"] = 50
    overlay["effects"]["grants"][1]["dc"] = 99
    added = problems("item", merged(record, overlay), contract) - problems("item", record["draft"], contract)
    assert {path for path, _ in added} == {
        "data.effects.active",
        "data.effects.grants.0.cost",
        "data.effects.grants.1.dc",
    }


def assert_numbers_in_text(overlay: dict, text: str) -> None:
    flat = re.sub(r"\s+", "", text).lower()
    words = set(re.findall(r"\d+", text))
    for number in numbers(overlay):
        if isinstance(number, str):
            assert number.lower() in flat, (overlay["source_key"], number)
        else:
            assert str(number) in words, (overlay["source_key"], number)


def numbers(value, key: str = "") -> list:
    """The numbers an overlay record states: values, ranges, caps, costs, DCs, levels, charges, dice. Not the
    format, the uses of a once-a-day spell (the text says «once» or «can't … again») and the count of a choice."""
    if isinstance(value, dict):
        skip = {"format", "uses", "count", "level", "id", "index"}
        return [
            number for item_key, item in value.items() if item_key not in skip for number in numbers(item, item_key)
        ]
    if isinstance(value, list):
        return [number for item in value for number in numbers(item, key)]
    if isinstance(value, bool):
        return []
    if isinstance(value, int):
        return [value]
    if isinstance(value, str) and dice(value) == value:
        return [value]
    return []


# ---------------------------------------------------------------------------------------------------- backgrounds

#: Open5e's 58 background records (`open5e_backgrounds.json`); the batches here are synthetic, mapped from them.
BACKGROUND_RECORDS = {
    record["key"]: record
    for record in json.loads((FIXTURES.parent / "open5e_backgrounds.json").read_text(encoding="utf-8"))
}


def background_record(key: str) -> dict:
    """The English batch record the mapper makes of the Open5e background `key`."""
    raw = BACKGROUND_RECORDS[key]
    document = raw["document"]["key"]
    return {
        "source_key": key,
        "kind": "background",
        "draft": map_background(raw, document),
        "source": {"document_key": document},
    }


def mapped_backgrounds() -> list[str]:
    """The fixture's backgrounds the mapper maps (not the unmappable ones: 2024's packages, Fate-Touched)."""
    keys = []
    for key, raw in BACKGROUND_RECORDS.items():
        try:
            map_background(raw, raw["document"]["key"])
        except Unmappable:
            continue
        keys.append(key)
    return keys


def test_an_a5e_background_gets_its_skill_choice_and_ability_increases():
    """Acolyte (A5E): «Religion, and either Insight or Persuasion»; «+1 to Wisdom and one other ability score»."""
    assert parse_record(background_record("a5e-ag_acolyte")) == {
        "source_key": "a5e-ag_acolyte",
        "effects": {
            "format": 1,
            "grants": [
                {
                    "id": "proficiency-1",
                    "type": "proficiency",
                    "category": "skill",
                    "choose": {"count": 1, "from": ["insight", "persuasion"]},
                },
                {"id": "ability-1", "type": "ability", "ability": "wis", "mode": "bonus", "value": 1},
                {
                    "id": "ability-2",
                    "type": "ability",
                    "mode": "bonus",
                    "value": 1,
                    "choose": {"count": 1, "from": ["str", "dex", "con", "int", "cha"]},
                },
            ],
            "coverage": "full",
        },
        "coverage": "full",
        "notes": [],
        "_open5e": False,
    }


def test_languages_the_book_hints_at_are_no_effect():
    """Dungeon Robber: «Any six (three of them no longer spoken)» is the background's hinted pick (dnd 528a87b
    `languages_custom_any`, a field), so the parser proposes no language grant: only the skill and the increases."""
    found = parse_record(background_record("a5e-ddg_dungeon-robber"))
    assert [grant for grant in found["effects"]["grants"] if grant["type"] == "proficiency"] == [
        {
            "id": "proficiency-1",
            "type": "proficiency",
            "category": "skill",
            "choose": {"count": 1, "from": ["investigation", "religion"]},
        },
    ]
    assert [grant["id"] for grant in found["effects"]["grants"]] == ["proficiency-1", "ability-1", "ability-2"]
    assert found["effects"]["grants"][1]["ability"] == "int"
    assert found["effects"]["grants"][2]["choose"]["from"] == ["str", "dex", "con", "wis", "cha"]
    assert (found["coverage"], found["notes"]) == ("full", [])
    haunted = parse_record(background_record("a5e-gpg_haunted"))
    assert all(grant.get("category") != "language" for grant in haunted["effects"]["grants"])


def test_a_background_with_nothing_narrowed_gets_no_overlay_record():
    """Diplomat (Tome of Heroes): fixed skills, «two of your choice» languages, no tool: all of it dnd's fields."""
    assert parse_record(background_record("toh_diplomat")) is None
    batch = {"records": [background_record("toh_diplomat"), background_record("toh_court-servant")]}
    [court_servant] = parse_batch(batch)["records"]
    assert court_servant["source_key"] == "toh_court-servant"
    [tool] = court_servant["effects"]["grants"]
    assert (tool["id"], tool["category"], tool["choose"]["count"]) == ("proficiency-1", "tool", 1)
    assert "smith's tools" in tool["choose"]["from"]


def test_benefit_headings_cover_every_benefit_name_of_the_types_read():
    """Ruling R1: every name Open5e gives a benefit of the five types the reader reads is in the heading table."""
    read = {"ability_score", "skill_proficiency", "tool_proficiency", "language", "equipment"}
    names = {
        (benefit["type"], benefit["name"])
        for raw in BACKGROUND_RECORDS.values()
        for benefit in raw["benefits"]
        if benefit["type"] in read
    }
    assert names
    assert {(BENEFIT_HEADINGS.get(name), name) for _, name in names} == names


def test_a_benefit_heading_ends_at_a_space_or_a_line_break():
    """A heading's desc may start on its next line (`**Skill Proficiencies:**` + a line break) or be empty at the
    text's end."""
    text = "Intro.\n\n**Skill Proficiencies:**\nHistory, Insight\n\n**Languages:** One of your choice"
    text += "\n\n**Equipment:**"
    assert background_benefits(text) == [
        {"type": "skill_proficiency", "name": "Skill Proficiencies", "desc": "History, Insight"},
        {"type": "language", "name": "Languages", "desc": "One of your choice"},
        {"type": "equipment", "name": "Equipment", "desc": ""},
    ]
    assert background_benefits("**Languages:**One") == []  # a heading is followed by a space or a line break


def test_the_effects_tools_take_the_fixes_from_the_reader_not_the_mapper():
    """`BACKGROUND_FIXES` and `apply_fixes` live beside the reader (`tools.open5e.backgrounds`): the effects tools need
    not load the mapper for them."""
    source = (Path(__file__).resolve().parents[2] / "tools" / "effects" / "common.py").read_text(encoding="utf-8")
    imported = {
        node.module for node in ast.walk(ast.parse(source)) if isinstance(node, ast.ImportFrom) and node.module
    }
    assert "tools.open5e.map" not in imported
    assert "tools.open5e.backgrounds" in imported


@pytest.mark.parametrize("key", mapped_backgrounds())
def test_the_batch_text_reads_as_the_benefits_do(key):
    """The parser has only the batch text: its reading of the benefit lines is the reader's of Open5e's benefits."""
    raw = BACKGROUND_RECORDS[key]
    reading = read_benefits(raw["benefits"], a5e=raw["document"]["key"].startswith("a5e"))
    from_text = background_reading(background_record(key))
    assert (from_text.choices, from_text.ability_fixed, from_text.ability_choice, from_text.unread) == (
        reading.choices,
        reading.ability_fixed,
        reading.ability_choice,
        (),
    )
    found = parse_record(background_record(key))
    expected = len(reading.choices) + len(reading.ability_fixed) + (1 if reading.ability_choice else 0)
    assert (len(found["effects"]["grants"]) if found else 0) == expected


def test_an_unread_benefit_line_is_a_note_never_a_guess():
    record = background_record("toh_innkeeper")
    text = record["draft"]["text_uk"]
    record["draft"]["text_uk"] = re.sub(r"\*\*Skill Proficiencies:\*\* [^\n]+", "**Skill Proficiencies:** Lots.", text)
    found = parse_record(record)
    assert "effects" not in found
    assert found["coverage"] == "partial"
    assert found["notes"] == ["benefit not read: «Lots.»"]
