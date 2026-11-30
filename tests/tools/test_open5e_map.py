"""`tools.open5e.map` on records recorded from the Open5e API (`fixtures/open5e/`); no test reaches the network."""

import copy
import json
import re
from pathlib import Path

import pytest

from homebrew.authoring.domain.build import build_records
from homebrew.authoring.domain.entry import source_entry_id
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.imports.open5e import parse_record
from tools.open5e.common import INCLUDED, KIND_BY_ENDPOINT, write_json
from tools.open5e.map import (
    Unmappable,
    load_documents,
    map_feat,
    map_item,
    map_spell,
    normalise_prerequisite,
    run_map,
    source_of,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "open5e"
CONTRACT = JsonFormatContract.load(repo_contract_dir())


def recorded(endpoint: str) -> dict[str, dict]:
    records = json.loads((FIXTURES / f"{endpoint}.json").read_text(encoding="utf-8"))
    return {record["key"]: record for record in records}


SPELLS, ITEMS, FEATS = recorded("spells"), recorded("magicitems"), recorded("feats")


@pytest.fixture(autouse=True)
def _kp_taken(monkeypatch):
    """The recorded fixtures use `kp` (left out since Task 4: no verifiable Section 15) as the compilation listed
    last; the preference logic is the same for any document, so the tests take it back in."""
    monkeypatch.setattr("tools.open5e.map.INCLUDED", (*INCLUDED, "kp"))


def spell(key: str, **changes) -> dict:
    return {**copy.deepcopy(SPELLS[key]), **changes}


def variant(record: dict, key: str, document: str, **changes) -> dict:
    """A copy of a recorded record under another key and document (for cases the data has no example of)."""
    return {**copy.deepcopy(record), "key": key, "document": {**record["document"], "key": document}, **changes}


def raw_dir(tmp_path: Path, spells=None, items=None, feats=None) -> Path:
    """The fetch's layout (`documents.json`, `<endpoint>/<document>.json`) made of the given records."""
    raw = tmp_path / "raw"
    write_json(raw / "documents.json", json.loads((FIXTURES / "documents.json").read_text(encoding="utf-8")))
    for endpoint, records in (("spells", spells), ("magicitems", items), ("feats", feats)):
        by_document: dict[str, list] = {}
        for record in records if records is not None else []:
            by_document.setdefault(record["document"]["key"], []).append(record)
        for document, found in by_document.items():
            write_json(
                raw / endpoint / f"{document}.json", {"document": document, "endpoint": endpoint, "results": found}
            )
    return raw


def run(tmp_path: Path, **records):
    out = tmp_path / "out"
    return run_map(raw_dir(tmp_path, **records), out, FIXTURES / "dnd_names.json"), out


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
        ({"school": {"name": "Transformation", "key": "transformation"}}, "unknown school 'transformation'"),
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


def test_unmappable_records_go_to_the_report_never_to_a_batch(tmp_path: Path):
    too_high = variant(SPELLS["kp_ambush"], "kp_too-high", "kp", name="Too High", level=12)
    outcomes, out = run(tmp_path, spells=[SPELLS["a5e-ag_haste"], too_high, SPELLS["kp_ambush"]])
    by_key = {outcome.key: outcome for outcome in outcomes}
    assert by_key["a5e-ag_haste"].status == "unmappable"
    assert "transformation" in by_key["a5e-ag_haste"].reason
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
    assert "`a5e-ag_haste` Haste: unknown school 'transformation'" in report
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
        spells=[SPELLS["a5e-ag_fireball"], SPELLS["a5e-ag_haste"], SPELLS["a5e-ag_arcane-riposte"]],
        feats=[FEATS["a5e-ag_ace-driver"]],
    )
    report = (out / "report.md").read_text(encoding="utf-8")
    # document | kind | fetched | mapped | skipped (dnd-sheet) | skipped (duplicate) | unmappable
    assert "| a5e-ag | spell | 3 | 1 | 1 | 0 | 1 |" in report
    assert "| a5e-ag | feat | 1 | 1 | 0 | 0 | 0 |" in report
    assert "| **all** | **spell** | **3** | **1** | **1** | **0** | **1** |" in report
    assert "dnd-sheet `fixture`" in report


def test_dnd_names_come_from_every_source_of_the_compendium(tmp_path: Path):
    from tools.open5e.dnd import compendium_names

    for source, category, name in (
        ("phb", "spell", "Fireball"),
        ("xge", "spell", "Fireball"),
        ("dmg", "item", "Bag of Holding"),
    ):
        path = tmp_path / source / f"{category}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as file:
            file.write(json.dumps({"name_en": name}) + "\n")
    assert compendium_names(tmp_path) == {"spell": ["Fireball"], "item": ["Bag of Holding"], "feat": []}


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
    assert "- kp: Various" in report
