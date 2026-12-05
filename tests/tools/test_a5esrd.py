"""`tools.a5esrd`: the A5E SRD's magic items chapter (PDF) → English item batches. The parser is tested on small
hand-made pages (lines and tables as the PDF layer gives them), the dedupe on made-up texts; one test reads the cached
PDF when it is there (`var/a5esrd/raw/`, git-ignored)."""

import json
import re
from pathlib import Path

import pytest

from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from tools.a5esrd.dedupe import REVIEWED, Compared, Decision, decide, mechanics
from tools.a5esrd.map import (
    DOCUMENT,
    PDF,
    base_item_group,
    batch_record,
    dedupe_report,
    item_draft,
    name_keys,
    slug,
)
from tools.a5esrd.parse import (
    CHAPTER_18,
    Line,
    Table,
    TypeLineError,
    Word,
    gazette_issue,
    parse,
    parse_type_line,
    render_words,
)
from tools.open5e.common import PARSED_BATCHES, PARSED_DOCUMENTS, write_json
from tools.open5e.map import check_record, write_batches

CONTRACT = JsonFormatContract.load(repo_contract_dir())
TOKEN = re.compile(r"~?(?:\*\*[^*]+\*\*|\*[^*]+\*|\S+)")


def words(markup: str) -> tuple[Word, ...]:
    """`*it*` italic, `**it**` bold (several words inside are each styled), a `~` before a token attaches it to the
    previous word (no space: `*cushion* ~,`)."""
    found: list[Word] = []
    x = 0.0
    for found_token in TOKEN.findall(markup):
        attached = found_token.startswith("~") and len(found_token) > 1
        token = found_token[1:] if attached else found_token
        style = "B" if token.startswith("**") else "I" if token.startswith("*") and len(token) > 1 else "R"
        inner = token.strip("*") if style != "R" else token
        for i, text in enumerate(inner.split(" ")):
            x0 = x if (attached and i == 0) else x + 3
            found.append(Word(text, style, x0, x0 + 5 * len(text)))
            x = x0 + 5 * len(text)
    return tuple(found)


_top = iter(range(10**6))


def line(markup: str, indent: float = 0, size: float = 11, page: int = 1, column: int = 0) -> Line:
    return Line(page, column, float(next(_top) * 14), indent, size, words(markup))


def table(rows: list[list[str]], header: bool = True, page: int = 1) -> Table:
    return Table(page, 0, float(next(_top) * 14), tuple(tuple(row) for row in rows), header)


def item_lines(name: str = "Arrow-Catching Shield", kind: str = "Armor (shield), rare (requires") -> list[Line]:
    return [
        line(name, size=16),
        line(f"*{kind}*", indent=7),
        line("*attunement; cost 5,000 gp)*", indent=14),
        line("**Crafting Components:** Wood from the", indent=7),
        line("winning target", indent=14),
    ]


# --- inline text ----------------------------------------------------------------------------------------------------


def test_words_join_with_spaces_styles_as_markdown_and_italics_run_across_lines():
    text = render_words([words("A suit of light or medium *armor of*"), words("*resistance* is rare.")])
    assert text == "A suit of light or medium *armor of resistance* is rare."


def test_attached_punctuation_and_hyphens_at_a_line_end_join_without_a_space():
    assert render_words([words("the *cushion* ~, provided a four-"), words("chambered space")]) == (
        "the *cushion*, provided a four-chambered space"
    )
    assert render_words([words("legends—"), words("that is")]) == "legends—that is"
    assert render_words([words("1d4 –"), words("1 charges")]) == "1d4 – 1 charges"


# --- type lines -----------------------------------------------------------------------------------------------------


def test_a_plain_type_line():
    found = parse_type_line("Wondrous item, rare (requires attunement; cost 1,000 gp)")
    assert (found.item_type, found.base_item, found.rarity, found.attunement) == ("wondrous item", None, "rare", True)
    assert (found.attunement_detail, found.cost, found.note) == (None, "1,000 gp", None)


def test_a_subtype_an_attunement_condition_and_no_attunement():
    found = parse_type_line("Weapon (any sword), legendary (requires attunement by a herald; cost 40,000 gp)")
    assert (found.item_type, found.base_item, found.rarity) == ("weapon", "any sword", "legendary")
    assert (found.attunement, found.attunement_detail, found.cost) == (True, "by a herald", "40,000 gp")
    found = parse_type_line("Ring, uncommon (cost 400 gp)")
    assert (found.item_type, found.rarity, found.attunement, found.cost) == ("ring", "uncommon", False, "400 gp")


def test_a_shield_is_a_shield_and_the_books_slips_are_read():
    assert parse_type_line("Armor (shield), rare (cost 500 gp)").item_type == "shield"
    assert parse_type_line("Armor, (shield) rare (requires attunement; cost 5,000 gp)").item_type == "shield"
    assert parse_type_line("Wondrous iItem, very rare (cost 9,000 gp)").item_type == "wondrous item"
    assert parse_type_line("Wondrous, uncommon (cost 100 gp)").item_type == "wondrous item"
    found = parse_type_line("Wondrous item, common, (requires attunement; cost 50 gp)")
    assert (found.rarity, found.attunement, found.cost) == ("common", True, "50 gp")
    found = parse_type_line("Wand, uncommon (requires attunement, cost 400 gp)")
    assert (found.attunement, found.attunement_detail, found.cost) == (True, None, "400 gp")
    assert parse_type_line("Wondrous items, artifacts (requires attunement)").rarity == "artifact"


def test_costs_as_the_book_words_them():
    assert parse_type_line("Wondrous item, uncommon (500 gp)").cost == "500 gp"
    assert parse_type_line("Ring, uncommon (requires attunement; 300 gp each)").cost == "300 gp each"
    assert parse_type_line("Potion, rarity varies (cost varies)").cost == "varies"
    assert parse_type_line("Wondrous item, very rare (cost varies; see table)").cost == "varies; see table"


def test_several_rarities_are_varies_with_the_type_line_kept_as_a_note():
    line_ = "Weapon, uncommon (cost 400 gp), rare (cost 2,000 gp), or very rare (cost 8,000 gp)"
    found = parse_type_line(line_)
    assert (found.item_type, found.rarity, found.attunement, found.cost) == ("weapon", "varies", False, None)
    assert found.note == "Uncommon (cost 400 gp), rare (cost 2,000 gp), or very rare (cost 8,000 gp)"
    found = parse_type_line("Wondrous item, very rare or legendary (requires attunement; 30,000 gp or 60,000 gp)")
    assert (found.rarity, found.attunement, found.cost) == ("varies", True, "30,000 gp or 60,000 gp")
    assert found.note == "Very rare or legendary"


def test_a_type_line_that_names_no_known_type_is_refused():
    with pytest.raises(TypeLineError):
        parse_type_line("Varies, common (cost 50 gp)")
    with pytest.raises(TypeLineError):
        parse_type_line("A mysterious thing")


# --- the parser -----------------------------------------------------------------------------------------------------


def test_an_item_has_its_name_type_line_crafting_components_and_paragraphs():
    blocks = [
        line("Magic Items A–Z", size=20),
        *item_lines(),
        line("This shield grants you +2 to AC against"),
        line("ranged attacks."),
        line("In addition, you can use your reaction.", indent=7),
    ]
    parsed = parse(blocks)
    [item] = parsed.items
    assert (item.name, item.type_line) == (
        "Arrow-Catching Shield",
        "Armor (shield), rare (requires attunement; cost 5,000 gp)",
    )
    assert item.crafting == "**Crafting Components:** Wood from the winning target"
    assert item.paragraphs == [
        "This shield grants you +2 to AC against ranged attacks.",
        "In addition, you can use your reaction.",
    ]
    assert parsed.problems == []


def test_a_crafting_line_going_on_at_its_own_indent_in_lower_case_is_still_the_crafting_line():
    blocks = [
        line("Magic Items A–Z", size=20),
        line("Cloak of Displacement", size=16),
        line("*Wondrous item, rare (requires attunement; cost 5,000 gp)*", indent=7),
        line("**Crafting Components:** The breath of an", indent=7),
        line("invisible stalker", indent=7),
        line("This cloak creates a visual illusion."),
    ]
    [item] = parse(blocks).items
    assert item.crafting == "**Crafting Components:** The breath of an invisible stalker"
    assert item.paragraphs == ["This cloak creates a visual illusion."]


def test_a_type_line_going_on_at_its_own_indent_is_whole():
    blocks = [
        line("Magic Items A–Z", size=20),
        line("Censer of Controlling Air Elementals", size=16),
        line("*Wondrous item, rare (requires attunement;*", indent=7),
        line("*cost 3,000 gp)*", indent=7),
        line("While incense burns in this censer.", indent=7),
        line("Shield +1, +2, or +3", size=16),
        line("*Armor (shield), rare (cost 1,000 gp) or very rare*", indent=7),
        line("*(cost 7,000 gp or 49,000 gp)*", indent=7),
        line("*Message stones* are a pair of stones.", indent=7),
    ]
    first, second = parse(blocks).items
    assert first.type_line == "Wondrous item, rare (requires attunement; cost 3,000 gp)"
    assert first.paragraphs == ["While incense burns in this censer."]
    assert second.type_line == "Armor (shield), rare (cost 1,000 gp) or very rare (cost 7,000 gp or 49,000 gp)"
    assert second.paragraphs == ["*Message stones* are a pair of stones."]


def test_a_name_wrapped_over_lines_and_columns_is_whole():
    blocks = [
        line("Magic Items A–Z", size=20),
        line("Amulet of Proof against Detection", size=16),
        line("and Location", size=16, column=1),
        line("*Wondrous item, uncommon (requires attunement; cost 1,500 gp)*", indent=7, column=1),
        line("While wearing this amulet, you are hidden.", column=1),
    ]
    [item] = parse(blocks).items
    assert item.name == "Amulet of Proof against Detection and Location"
    assert item.type_line == "Wondrous item, uncommon (requires attunement; cost 1,500 gp)"


def test_run_in_headings_indented_blocks_and_lists():
    blocks = [
        line("Magic Items A–Z", size=20),
        *item_lines("Armor of Vulnerability", "Armor (full plate), rare (requires"),
        line("This armor grants you resistance."),
        line("**Cursed.** Once attuned to this armor, you", indent=18),
        line("are cursed until you are targeted by", indent=11),
        line("*remove curse* or similar magic.", indent=11, column=1),
        line("It has the following properties:", indent=7, column=1),
        line("● Your AC increases by", indent=39, column=1),
        line("2.", indent=50, column=1),
        line("● You count as one size larger.", indent=39, column=1),
        line("The armor weighs 5 pounds.", indent=7, column=1),
    ]
    [item] = parse(blocks).items
    assert item.paragraphs == [
        "This armor grants you resistance.",
        "**Cursed.** Once attuned to this armor, you are cursed until you are targeted by *remove curse* or similar "
        "magic.",
        "It has the following properties:",
        "- Your AC increases by 2.\n- You count as one size larger.",
        "The armor weighs 5 pounds.",
    ]


def test_a_line_ending_mid_sentence_goes_on_and_a_bold_word_going_on_a_sentence_is_no_run_in_heading():
    blocks = [
        line("Magic Items A–Z", size=20),
        *item_lines("Unliving Rune", "Wondrous item, rare (requires"),
        line("**Curse.** If you die while the rune is", indent=18),
        line("attached to you, you are reanimated as a", indent=11),
        line("**zombie** after 1d4 rounds.", indent=11),
        line("● It can’t be turned.", indent=39),
        line("Once you’ve used one of these", indent=11),
        line("properties, it can’t be used again.", indent=11),
        line("**Armor Class** 20", indent=7),
        line("**Damage Immunities:** poison, psychic", indent=7),
        line("The item requires a pilot to be used as a", indent=7),
        line("vehicle."),
    ]
    [item] = parse(blocks).items
    assert item.paragraphs == [
        "**Curse.** If you die while the rune is attached to you, you are reanimated as a **zombie** after 1d4 "
        "rounds.",
        "- It can’t be turned.",
        "Once you’ve used one of these properties, it can’t be used again.",
        "**Armor Class** 20",
        "**Damage Immunities:** poison, psychic",
        "The item requires a pilot to be used as a vehicle.",
    ]


def test_an_italic_run_going_on_on_the_next_line_of_a_bold_headed_line_is_the_same_paragraph():
    blocks = [
        line("Magic Items A–Z", size=20),
        *item_lines("Sword of Three Traditions", "Weapon (longsword), artifact (requires"),
        line("**DC 15** This is the *Sword of Three*", indent=7),
        line("*Traditions*, which grants mastery.", indent=7),
        line("**Plasma Blade.** *Melee Weapon*", indent=7),
        line("*Attack:* reach 10 ft., one target.", indent=7),
    ]
    [item] = parse(blocks).items
    assert item.paragraphs == [
        "**DC 15** This is the *Sword of Three Traditions*, which grants mastery.",
        "**Plasma Blade.** *Melee Weapon Attack:* reach 10 ft., one target.",
    ]


def test_a_heading_in_the_sub_heading_size_with_a_type_line_is_an_item_too():
    blocks = [
        line("Artifacts", size=20),
        line("Memory Leaf", size=16),
        line("*Wondrous item, artifact (requires attunement)*", indent=7),
        line("A leaf.", indent=7),
        line("Orb of Dragonkind", size=14, column=1),
        line("*Wondrous item, artifact (requires attunement)*", indent=7, column=1),
        line("An orb.", indent=7, column=1),
    ]
    assert [item.name for item in parse(blocks).items] == ["Memory Leaf", "Orb of Dragonkind"]


def test_chapter_intro_sections_are_no_items_and_a_heading_without_type_line_inside_an_item_is_a_sub_heading():
    blocks = [
        line("Enchanted Gear", size=26),
        line("Magic Items", size=20),
        line("Charms", size=14),
        line("Charms are magic items that can be attached."),
        line("Enchanted Trinkets", size=16),
        line("Trinkets are small."),
        line("Artifacts", size=20),
        line("Recognizing Artifacts", size=16),
        line("Extremely potent relics."),
        line("Dread Caduceus", size=16),
        line("*Staff, artifact (requires attunement)*", indent=7),
        line("This staff is a relic."),
        line("Legends and Lore", size=14),
        line("It is old.", indent=7),
        line("Zombie Template", size=16),
        line("A zombie keeps its form.", indent=7),
    ]
    parsed = parse(blocks)
    [item] = parsed.items
    assert item.name == "Dread Caduceus"
    assert item.paragraphs == [
        "This staff is a relic.",
        "### Legends and Lore",
        "It is old.",
        "### Zombie Template",
        "A zombie keeps its form.",
    ]
    assert parsed.sections == ["Magic Items: Enchanted Trinkets", "Artifacts: Recognizing Artifacts"]


def test_tables_with_their_title_and_a_table_continued_in_the_next_column_is_one_table():
    blocks = [
        line("Magic Items A–Z", size=20),
        line("Bag of Beans", size=16),
        line("*Wondrous item, rare (cost 3,000 gp)*", indent=7),
        line("Roll on the table.", indent=7),
        line("**TABLE: BAG OF BEANS**", size=10),
        table([["**D100**", "**EFFECT**"], ["1", "Toadstools appear."], ["2–10", "Geysers erupt for"]]),
        table([["", "1d6 rounds."], ["11–100", "A treant appears."]], header=False),
        line("The bag is empty then.", indent=7),
    ]
    [item] = parse(blocks).items
    assert item.paragraphs == [
        "Roll on the table.",
        "**Table: Bag of Beans**",
        "| d100 | Effect |\n|---|---|\n| 1 | Toadstools appear. |\n| 2–10 | Geysers erupt for 1d6 rounds. |\n"
        "| 11–100 | A treant appears. |",
        "The bag is empty then.",
    ]


def test_a_header_row_the_book_repeats_inside_a_table_is_dropped():
    blocks = [
        line("Magic Items A–Z", size=20),
        line("Ioun Stones", size=16),
        line("*Wondrous item, rarity varies (requires attunement)*", indent=7),
        table(
            [
                ["**TYPE**", "**COST**"],
                ["**Absorption**", "10,000 gp"],
                ["**TYPE**", "**COST**"],
                ["**Strength**", "15,000 gp"],
            ]
        ),
        table([["**Sustenance**", "525 gp"], ["**TYPE**", "**COST**"], ["**Wisdom**", "15,000 gp"]], header=False),
    ]
    [item] = parse(blocks).items
    assert item.paragraphs == [
        "| Type | Cost |\n|---|---|\n| **Absorption** | 10,000 gp |\n| **Strength** | 15,000 gp |"
        "\n| **Sustenance** | 525 gp |\n| **Wisdom** | 15,000 gp |"
    ]


def test_a_table_pushed_past_the_next_items_heading_goes_back_to_the_item_its_caption_names():
    blocks = [
        line("Magic Items A–Z", size=20),
        line("Bag of Beans", size=16),
        line("*Wondrous item, rare (cost 5,000 gp)*", indent=7),
        line("Choose from Table: Bag of Beans, or roll."),
        line("Bag of Devouring", size=16),
        line("*Wondrous item, very rare (cost 10,000 gp)*", indent=7),
        line("Turning the bag inside out closes the mouth."),
        line("**TABLE: BAG OF BEANS**", size=11),
        table([["**D100**", "**EFFECT**"], ["1", "Toadstools appear."]]),
        table([["2–100", "A treant appears."]], header=False),
    ]
    parsed = parse(blocks)
    beans, devouring = parsed.items
    assert beans.paragraphs == [
        "Choose from Table: Bag of Beans, or roll.",
        "**Table: Bag of Beans**",
        "| d100 | Effect |\n|---|---|\n| 1 | Toadstools appear. |\n| 2–100 | A treant appears. |",
    ]
    assert devouring.paragraphs == ["Turning the bag inside out closes the mouth."]
    assert [p.what for p in parsed.problems] == ["its table «Bag of Beans» moved back from «Bag of Devouring»"]


def test_an_item_whose_type_line_cannot_be_read_is_reported_not_taken():
    blocks = [
        line("Magic Items A–Z", size=20),
        line("Gremlin Box", size=16),
        line("*Varies, common (cost 50 gp)*", indent=7),
        line("A box.", indent=7),
    ]
    parsed = parse(blocks)
    assert parsed.items[0].name == "Gremlin Box"
    assert [problem.name for problem in parsed.problems] == []  # read here; refused when mapped (`item_draft`)
    with pytest.raises(TypeLineError):
        item_draft(parsed.items[0])


# --- drafts and batches ---------------------------------------------------------------------------------------------


def shield():
    blocks = [line("Magic Items A–Z", size=20), *item_lines(), line("This shield grants you +2 to AC.")]
    return parse(blocks).items[0]


def test_an_item_maps_to_the_open5e_item_draft_with_its_source():
    record = batch_record(shield())
    assert record["source_key"] == "a5e-tt_arrow-catching-shield"
    assert record["kind"] == "item"
    draft = record["draft"]
    assert draft["name_en"] == draft["name_uk"] == "Arrow-Catching Shield"
    # the rules first, the crafting components (crafting meta) after them (coordinator, 2026-12-04)
    assert (
        draft["text_uk"] == "This shield grants you +2 to AC.\n\n**Crafting Components:** Wood from the winning target"
    )
    assert draft["data"] == {
        "item_type": "shield",
        "rarity": "rare",
        "magical": True,
        "attunement": True,
        "base_item": None,
        "group": None,
        "cost": "5,000 gp",
        "weight": None,
        "armor_class": None,
        "damage": None,
        "properties": None,
        "stealth": None,
        "strength": None,
    }
    assert record["source"] == {
        "document_key": "a5e-tt",
        "document_title": "Trials & Treasures",
        "publisher": "EN Publishing",
        "authors": "EN Publishing",
        "game_system": "a5e",
        "license": "CC-BY-4.0",
        "url": PDF,
    }
    assert check_record(record, CONTRACT) == []


def test_a_weapon_or_armor_base_item_gives_its_group_as_open5e_items_have_it():
    assert base_item_group("weapon", "warhammer") == "martial weapon"
    assert base_item_group("weapon", "Dagger") == "simple weapon"
    assert base_item_group("weapon", "quarterstaff") == "simple weapon"
    assert base_item_group("armor", "full plate") == "heavy armor"
    assert base_item_group("armor", "chain shirt") == "medium armor"
    assert base_item_group("armor", "padded leather") == "light armor"
    # no group: a base item of several kinds, a wondrous sub-category, a shield
    assert base_item_group("weapon", "any sword") is None
    assert base_item_group("weapon", "axe") is None
    assert base_item_group("wondrous item", "patron token") is None
    assert base_item_group("shield", None) is None
    lines = item_lines("Ghost Hammer", "Weapon (warhammer), rare (requires")
    draft = item_draft(parse([line("Magic Items A–Z", size=20), *lines, line("A hammer.")]).items[0])
    assert draft["data"]["group"] == "martial weapon"


def test_a_base_item_the_type_line_names_wrong_takes_the_rules_texts():
    # «Armor (chain shirt)», rules «similar to chain mail, except … Stealth»: chain mail, heavy (owner, 2026-12-05)
    lines = item_lines("Osseous Plate", "Armor (chain shirt), rare (requires")
    draft = item_draft(parse([line("Magic Items A–Z", size=20), *lines, line("Bones.")]).items[0])
    assert (draft["data"]["base_item"], draft["data"]["group"]) == ("chain mail", "heavy armor")


def test_an_attunement_condition_and_a_note_stay_in_the_text_and_a_renamed_item_keeps_its_slug():
    blocks = [
        line("Magic Items A–Z", size=20),
        line("Wand of Sparks", size=16),
        line("*Wand, uncommon (cost 400 gp), rare (cost 2,000 gp), or very*", indent=7),
        line("*rare (requires attunement by a spellcaster; cost 8,000 gp)*", indent=14),
        line("**Crafting Components:** Sparks", indent=7),
        line("This wand has 7 charges."),
    ]
    item = parse(blocks).items[0]
    record = batch_record(item, renamed=True)
    assert record["source_key"] == "a5e-tt_wand-of-sparks"
    assert record["draft"]["name_en"] == record["draft"]["name_uk"] == "Wand of Sparks (A5E)"
    assert record["draft"]["text_uk"] == (
        "*Uncommon (cost 400 gp), rare (cost 2,000 gp), or very rare (requires attunement by a spellcaster; cost "
        "8,000 gp)*\n\nThis wand has 7 charges.\n\n*Requires attunement by a spellcaster.*\n\n"
        "**Crafting Components:** Sparks"
    )
    assert record["draft"]["data"]["rarity"] == "varies"
    assert record["draft"]["data"]["attunement"] is True
    assert check_record(record, CONTRACT) == []


def test_slugs_and_name_keys():
    assert slug("Assassin’s Ring") == "assassins-ring"
    assert slug("Armor +1, +2, or +3") == "armor-1-2-or-3"
    assert name_keys("Armor +1, +2, or +3") & name_keys("Armor, +1, +2, or +3")
    assert name_keys("Potions of Healing") & name_keys("Potion of Healing")
    assert not name_keys("Ring of Warmth") & name_keys("Ring of Water Walking")


def test_batches_of_40_keep_their_records_and_the_open5e_mapper_leaves_them(tmp_path: Path):
    records = [batch_record(shield()) | {"source_key": f"a5e-tt_item-{n:02d}"} for n in range(45)]
    outcomes = [_outcome(record) for record in records]
    written = write_batches(tmp_path, outcomes, owned={("item", DOCUMENT)})
    assert [path.name for path in written] == ["a5e-tt-001.en.json", "a5e-tt-002.en.json"]
    first = json.loads((tmp_path / "item" / "a5e-tt-001.en.json").read_text(encoding="utf-8"))["records"]
    assert len(first) == 40 and first[0]["source_key"] == "a5e-tt_item-00"
    # a re-run with one more record: the old ones stay where they are, the new one goes after the last batch
    outcomes.insert(0, _outcome(batch_record(shield()) | {"source_key": "a5e-tt_aaa"}))
    write_batches(tmp_path, outcomes, owned={("item", DOCUMENT)})
    assert (
        json.loads((tmp_path / "item" / "a5e-tt-003.en.json").read_text(encoding="utf-8"))["records"][0]["source_key"]
        == "a5e-tt_aaa"
    )
    # the Open5e mapper's run (no a5e-tt records) removes its own stale batches, never a5e-tt's
    write_json(tmp_path / "item" / "gone-001.en.json", {"records": []})
    write_batches(tmp_path, [])
    assert not (tmp_path / "item" / "gone-001.en.json").exists()
    assert (tmp_path / "item" / "a5e-tt-001.en.json").exists()
    # and a5e's run never removes the Open5e mapper's
    write_json(tmp_path / "item" / "vom-001.en.json", {"records": []})
    write_batches(tmp_path, outcomes, owned={("item", DOCUMENT)})
    assert (tmp_path / "item" / "vom-001.en.json").exists()
    assert DOCUMENT in PARSED_DOCUMENTS
    assert ("item", DOCUMENT) in PARSED_BATCHES


def _empty(path: Path) -> Path:
    write_json(path, {"records": []})
    return path


def test_batch_ownership_is_per_kind_and_document(tmp_path: Path):
    # Open5e has the DDG's and the Gazette's backgrounds; tools.a5esrd parses their spells and magic items (2026-12-05)
    assert {("spell", "a5e-ddg"), ("item", "a5e-gpg"), ("item", "a5e-tt")} <= PARSED_BATCHES
    assert ("background", "a5e-ddg") not in PARSED_BATCHES and ("background", "a5e-gpg") not in PARSED_BATCHES
    open5e_owned = [_empty(tmp_path / "background" / "a5e-ddg-001.en.json")]
    open5e_owned.append(_empty(tmp_path / "background" / "a5e-gpg-001.en.json"))
    parsed = [_empty(tmp_path / "spell" / "a5e-ddg-001.en.json"), _empty(tmp_path / "item" / "a5e-gpg-001.en.json")]
    parsed.append(_empty(tmp_path / "item" / "a5e-tt-001.en.json"))
    # tools.a5esrd's runs (nothing to write) remove their own stale batches only
    write_batches(tmp_path, [], owned={("spell", "a5e-ddg")})
    write_batches(tmp_path, [], owned={("item", "a5e-gpg")})
    assert not parsed[0].exists() and not parsed[1].exists()
    assert all(path.exists() for path in [*open5e_owned, parsed[2]])
    # the Open5e mapper's run removes its stale backgrounds of the same documents, never tools.a5esrd's batches
    parsed = [_empty(tmp_path / "spell" / "a5e-ddg-001.en.json"), _empty(tmp_path / "item" / "a5e-gpg-001.en.json")]
    write_batches(tmp_path, [])
    assert not any(path.exists() for path in open5e_owned)
    assert all(path.exists() for path in parsed)


def test_a_run_refuses_records_of_a_batch_another_tool_owns(tmp_path: Path):
    from tools.open5e.map import Outcome

    record = batch_record(shield())
    with pytest.raises(ValueError, match="another tool's"):
        write_batches(tmp_path, [Outcome("item", DOCUMENT, record["source_key"], "x", record=record)])
    with pytest.raises(ValueError, match="another tool's"):
        write_batches(tmp_path, [_outcome(record)], owned={("spell", "a5e-ddg")})


def _outcome(record: dict):
    from tools.open5e.map import Outcome

    return Outcome("item", DOCUMENT, record["source_key"], record["draft"]["name_en"], record=record)


# --- dedupe ---------------------------------------------------------------------------------------------------------


def test_mechanics_are_the_numbers_and_effects_that_matter_not_the_price():
    found = mechanics(
        "You gain a +1 bonus to AC. It has 7 charges and regains 1d6 + 1 each dawn. DC 15 Wisdom saving throw or be "
        "frightened for 1 minute; 30 feet; fire damage. Worth 500 gp."
    )
    assert {
        "bonus +1",
        "charges 7",
        "dice 1d6+1",
        "DC 15",
        "frightened",
        "time 1 minute",
        "range 30 ft",
        "fire",
    } <= set(found)
    assert not [token for token in found if "500" in token]


def test_same_mechanics_is_a_near_duplicate_and_another_bonus_or_dice_is_a5e():
    dnd = "While wearing this cloak, you gain a +1 bonus to AC and saving throws."
    same = decide("This cloak grants a +1 bonus to AC and to saving throws while worn. It sells for 500 gp.", [dnd])
    assert same.taken is False and same.kind == "near-duplicate"
    other = decide("While wearing this cloak, you gain a +2 bonus to AC and saving throws.", [dnd])
    assert other.taken is True and "bonus +2" in other.reason and "bonus +1" in other.reason
    dice = decide("The wand deals 3d6 fire damage.", ["The wand deals 2d6 fire damage."])
    assert dice.taken is True and "dice 3d6" in dice.reason


def test_requiring_attunement_or_not_is_a_minor_edit_not_another_item():
    """Owner's rule «дуплікати з незначними правками — не додаємо» (coordinator, 2026-12-04): an item whose only
    difference is attunement (required or not, by whom) is a near-duplicate, the reason saying so."""
    dnd = Compared("You can cast *dimension door* once per dawn.", attunement=False)
    found = decide(Compared("You can cast *dimension door* once between long rests.", attunement=True), [dnd])
    assert found.taken is False and found.kind == "near-duplicate"
    assert "minor edit" in found.reason and "attunement" in found.reason
    by_whom = decide(
        Compared("A +2 staff.", attunement=True, attunement_by="by a druid"),
        [Compared("A +2 staff.", attunement=True, attunement_by="by a druid, sorcerer, or wizard")],
    )
    assert by_whom.taken is False and "attunement" in by_whom.reason
    other = decide(Compared("A +3 sword.", attunement=True), [Compared("A +1 sword.", attunement=False)])
    assert other.taken is True and "bonus +3" in other.reason


def test_a5e_conditions_renamed_from_exhaustion_are_a_minor_edit():
    dnd = "On a failure you gain one level of exhaustion."
    found = decide("On a failure you gain one level of fatigue and one level of strife.", [dnd])
    assert found.taken is False and "fatigue" in found.reason and "minor edit" in found.reason
    assert decide("On a failure you are rattled.", [dnd]).taken is True  # another condition is another rule


def test_a_new_effect_is_a_difference_and_any_of_several_same_name_texts_may_match():
    found = decide(
        "You have advantage on Stealth checks and are invisible.", ["You have advantage on Stealth checks."]
    )
    assert found.taken is True and "invisible" in found.reason
    found = decide("The wand deals 2d6 fire damage.", ["The wand deals 4d6 fire damage.", "Deals 2d6 fire damage."])
    assert found.taken is False


def test_the_dedupe_report_lists_names_and_reasons_only():
    decisions = [
        Decision("Arrow-Catching Shield", "new", True, "no dnd-sheet or open item of the name"),
        Decision("Cloak of Protection", "near-duplicate", False, "same mechanics as dnd-sheet's (bonus +1)"),
        Decision("Wand of Sparks", "a5e", True, "A5E: dice 3d6; dnd-sheet: dice 2d6"),
    ]
    report = dedupe_report(decisions)
    assert "## Taken as new (1)" in report and "- Arrow-Catching Shield" in report
    assert (
        "## Taken as «(A5E)» (1)" in report and "- Wand of Sparks (A5E): A5E: dice 3d6; dnd-sheet: dice 2d6" in report
    )
    assert "## Skipped as near-duplicates (1)" in report and "- Cloak of Protection: same mechanics" in report


# --- the Gate Pass Gazette's magic items (`a5e-gpg`) ----------------------------------------------------------------


def test_a_gazette_item_is_a5e_gpg_s_with_its_issue_s_pdf():
    from tools.a5esrd.map import GAZETTE_DOCUMENT, gazette_source

    source = gazette_source("GPG-Issue-2-SRD.pdf")
    assert source["document_key"] == GAZETTE_DOCUMENT == "a5e-gpg"
    assert source["document_title"] == "Gate Pass Gazette"
    assert source["url"] == "https://a5esrd.com/s/GPG-Issue-2-SRD.pdf"
    record = batch_record(shield(), source=source)
    assert record["source_key"] == "a5e-gpg_arrow-catching-shield" and record["source"] == source
    assert check_record(record, CONTRACT) == []
    assert batch_record(shield())["source"]["document_key"] == DOCUMENT  # the chapter's as before


def test_gazette_outcomes_are_a5e_gpg_s_and_compared_with_a5e_s_magic_items(tmp_path: Path):
    from tools.a5esrd.map import gazette_source, open_texts, outcomes_of
    from tools.a5esrd.parse import Parsed

    item = shield()
    decisions = {item.name: Decision(item.name, "new", True, "new")}
    sources = {item.name: gazette_source("GPG-Issue-1-SRD.pdf")}
    (outcome,), unmapped = outcomes_of(Parsed([item], [], []), decisions, CONTRACT, sources)
    assert (outcome.document, outcome.key, unmapped) == ("a5e-gpg", "a5e-gpg_arrow-catching-shield", [])
    for name in ("a5e-tt-001", "a5e-gpg-001", "vom-001"):
        record = batch_record(shield()) | {"source_key": f"{name}_x"}
        record["draft"] = {**record["draft"], "name_en": name}
        write_json(tmp_path / "item" / f"{name}.en.json", {"records": [record]})
    keys = lambda found: {key for key in found if "001" in key}  # noqa: E731
    assert keys(open_texts(tmp_path)) == {"vom 001", "vom001"}  # the chapter: neither A5E document's
    assert keys(open_texts(tmp_path, left_out=("a5e-gpg",))) == {"vom 001", "vom001", "a5e tt 001", "a5ett001"}


def test_the_gazette_report_lists_decisions_and_each_issue_s_sections():
    from tools.a5esrd.map import gazette_report
    from tools.a5esrd.parse import GazetteIssue

    issues = {1: GazetteIssue([shield()], ["p3 «Odd»: no type"], ["p4 «Mindblade»: a remark"], ["Monsters: Pixie"])}
    report = gazette_report([Decision("Arrow-Catching Shield", "new", True, "new")], [], issues)
    assert report.startswith("# Gate Pass Gazette magic items (issues 1–3): same-name decisions\n")
    assert "https://a5esrd.com/s/GPG-Issue-1-SRD.pdf" in report
    assert "## Taken as new (1)\n\n- Arrow-Catching Shield\n" in report
    section = report.split("## Issue 1: 1 items\n\n", 1)[1]
    assert section == (
        "- Not read: p3 «Odd»: no type\n- Read with a remark: p4 «Mindblade»: a remark\n"
        "- A section, no item: Monsters: Pixie\n"
    )


def test_the_committed_gazette_batch_keeps_the_book_s_types():
    path = Path(__file__).resolve().parents[2] / "content" / "open5e" / "item" / "a5e-gpg-001.en.json"
    records = {record["source_key"]: record for record in json.loads(path.read_text(encoding="utf-8"))["records"]}
    assert len(records) == 15
    assert all(record["source"]["document_key"] == "a5e-gpg" for record in records.values())
    # the book's «Wondrous item», though its name says ring (2026-12-05)
    assert records["a5e-gpg_ring-of-battered-courage"]["draft"]["data"]["item_type"] == "wondrous item"
    assert records["a5e-gpg_ring-of-inspiration-storing"]["draft"]["data"]["item_type"] == "ring"


# --- the cached PDF -------------------------------------------------------------------------------------------------

CACHED = Path(__file__).resolve().parents[2] / "var" / "a5esrd" / "raw" / "a5e_srd_18_enchanted_items.pdf"


@pytest.mark.skipif(not CACHED.exists(), reason="the A5E SRD PDF is not cached (var/a5esrd/raw/)")
def test_the_cached_pdf_parses_into_every_item_of_the_chapter(tmp_path: Path):
    from tools.a5esrd.pdf import read_blocks

    parsed = parse(read_blocks(CACHED))
    names = [item.name for item in parsed.items]
    assert len(names) == len(set(names)) >= 430
    assert "Amulet of Proof against Detection and Location" in names
    by_name = {item.name: item for item in parsed.items}
    assert by_name["Arrow-Catching Shield"].type_line == "Armor (shield), rare (requires attunement; cost 5,000 gp)"
    assert not any(name in names for name in ("Ability Scores", "Recognizing Artifacts", "Creating New Magic Items"))


def test_hand_checked_decisions_are_near_duplicates_or_a5e_with_a_reason():
    assert REVIEWED
    for name, (kind, reason) in REVIEWED.items():
        assert kind in ("near-duplicate", "a5e"), name
        assert reason.strip(), name


def test_the_license_file_has_the_a5e_srd_attribution_verbatim_and_the_modifications():
    notice = (Path(__file__).resolve().parents[2] / "translation" / "licenses" / f"{DOCUMENT}.md").read_text(
        encoding="utf-8"
    )
    assert "## Атрибуція (CC-BY-4.0)" in notice and "- Автори: EN Publishing\n" in notice
    assert (
        "This work includes material taken from the A5E System Reference Document (A5ESRD) by EN Publishing and "
        "available at A5ESRD.com, based on Level Up: Advanced 5th Edition, available at www.levelup5e.com. The A5ESRD "
        "is licensed under the Creative Commons Attribution 4.0 International License available at "
        "https://creativecommons.org/licenses/by/4.0/legalcode."
    ) in notice
    assert "перекладено" in notice and "адаптовано" in notice
    assert PDF in notice


def test_a_table_cell_joins_back_the_words_its_narrow_column_cut():
    from tools.a5esrd.pdf import _cell  # the PDF layer's cell text, on words as pdfplumber gives them

    def cell(*lines: str) -> list[dict]:
        found = []
        for row, text in enumerate(lines):
            x = 0.0
            for word in text.split():
                found.append(
                    {
                        "text": word,
                        "x0": x,
                        "x1": x + 5 * len(word),
                        "top": 12.0 * row,
                        "bottom": 12.0 * row + 9,
                        "fontname": "ArialMT",
                        "size": 10,
                    }
                )
                x += 5 * len(word) + 3
        return found

    vocabulary = frozenset({"legendary", "rare"})
    assert _cell(cell("Legen-", "dary"), vocabulary) == "Legendary"
    assert _cell(cell("RA-", "RE"), vocabulary) == "RARE"  # a header in capitals
    assert _cell(cell("well-", "known item"), vocabulary) == "well-known item"  # no such word: the hyphen stays
    assert _cell(cell("98–10", "0"), vocabulary) == "98–100"
    assert _cell(cell("Bronz", "e"), vocabulary) == "Bronze"
    assert _cell(cell("is", "a"), vocabulary) == "is a"


def test_a_table_cell_joins_back_a_cut_number_or_word_even_when_more_words_follow_it():
    from tools.a5esrd.pdf import _cell

    def cell(*lines: str) -> list[dict]:
        found = []
        for row, text in enumerate(lines):
            x = 0.0
            for word in text.split():
                found.append(
                    {
                        "text": word,
                        "x0": x,
                        "x1": x + 5 * len(word),
                        "top": 12.0 * row,
                        "bottom": 12.0 * row + 9,
                        "fontname": "ArialMT",
                        "size": 10,
                    }
                )
                x += 5 * len(word) + 3
        return found

    vocabulary = frozenset({"strength", "legendary", "salamander", "armor", "level", "fear"})  # no «defending»
    assert _cell(cell("52,50", "0 gp"), vocabulary) == "52,500 gp"  # a thousands group the cell cut
    assert _cell(cell("10,00", "0 gp"), vocabulary) == "10,000 gp"
    assert _cell(cell("Defendin", "g Drum"), vocabulary) == "Defending Drum"  # «Defendin» is no word
    assert _cell(cell("Salamande", "r cloak"), vocabulary) == "Salamander cloak"
    assert _cell(cell("fear, phantasma", "l killer"), vocabulary) == "fear, phantasmal killer"
    assert _cell(cell("STRENGT", "H SCORE"), vocabulary) == "STRENGTH SCORE"
    assert _cell(cell("Legend", "-ary"), vocabulary) == "Legendary"  # the hyphen on the next line
    assert _cell(cell("Adventurer’", "s choice"), vocabulary) == "Adventurer’s choice"
    # a unit or a short word after a number or another word is a word of its own
    assert _cell(cell("150,000", "gp"), vocabulary) == "150,000 gp"
    assert _cell(cell("1,000", "gp each"), vocabulary) == "1,000 gp each"
    assert _cell(cell("Armor", "AC 18"), vocabulary) == "Armor AC 18"
    assert _cell(cell("Level 1", "2 charges"), vocabulary) == "Level 1 2 charges"


def test_a_style_changing_inside_a_word_keeps_the_words_first_style_and_no_space_before_closing_marks():
    assert render_words([words("wearing th ~*e Veil of Fate* ~.")]) == "wearing the *Veil of Fate*."
    assert render_words([words("the *Adventurere's Guide* ).")]) == "the *Adventurere's Guide*)."


# --- the Gate Pass Gazette ------------------------------------------------------------------------------------------


def test_costs_worded_costs_are_read():
    kind = parse_type_line("Weapon (any sword), very rare (requires attunement, costs 18,750 gp)")
    assert (kind.base_item, kind.rarity, kind.attunement, kind.attunement_detail, kind.cost) == (
        "any sword",
        "very rare",
        True,
        None,
        "18,750 gp",
    )


def gazette_lines() -> list[Line]:
    """A Gazette page: a 14.5-point part, items with 13-point names, type lines at 4.5 hanging at 13.5, paragraphs
    with a 9-point first-line indent, a curse indented 18 hanging at 9; then a monster variant (no item)."""
    return [
        line("Magic Items", size=14.5),
        line("Gloam Bread", size=13),
        line("*Wondrous item, common (cost 45 gold)*", indent=4.5),
        line("**Crafting Components:** The ashes of a", indent=4.5),
        line("creature that died of starvation", indent=13.5),
        line("These dark, dense bread rolls leave an"),
        line("unpleasant, greasy taste in your mouth"),
        line("Each piece of Gloam Bread is considered", indent=9),
        line("one Supply."),
        line("**Curse.** While you are using its flying", indent=18),
        line("speed the bell rings of its own accord.", indent=9),
        line("Monster Variants", size=14.5),
        line("Pixie Variant: Askwise Keeper", size=13),
        line("Askwise keepers have darkvision out to 60"),
    ]


def test_a_gazette_item_parses_with_the_gazette_layout():
    issue = gazette_issue(gazette_lines())
    assert [item.name for item in issue.items] == ["Gloam Bread"]
    item = issue.items[0]
    assert item.chapter == "Magic Items"
    assert parse_type_line(item.type_line).cost == "45 gold"
    assert item.crafting == "**Crafting Components:** The ashes of a creature that died of starvation"
    assert item.paragraphs == [
        "These dark, dense bread rolls leave an unpleasant, greasy taste in your mouth",
        "Each piece of Gloam Bread is considered one Supply.",
        "**Curse.** While you are using its flying speed the bell rings of its own accord.",
    ]
    assert issue.not_read == [] and issue.remarks == []
    assert issue.sections == ["Monster Variants: Pixie Variant: Askwise Keeper"]


def test_a_gazette_upright_type_line_a_crafting_line_going_on_and_a_header_note():
    issue = gazette_issue(
        [
            line("Weaving Prophecy", size=18),
            line("Ring of Inspiration Storing", size=13),
            line("Ring, rare (cost 3,000 gp)"),
            line("**Crafting Components:** Vitrified heart of a"),
            line("khalkoi, webbing from a fateholder"),
            line("Though all of them look slightly different."),
            line("Crown of the Crystal Sovereign", size=13),
            line("*Wondrous item, artifact (requires*", indent=4.5),
            line("*attunement)*", indent=13.5),
            line("Unique (uncraftable)", indent=4.5),
            line("This crown looks like a braid of pure crystal."),
        ]
    )
    ring, crown = issue.items
    assert ring.type_line == "Ring, rare (cost 3,000 gp)"
    assert ring.crafting == "**Crafting Components:** Vitrified heart of a khalkoi, webbing from a fateholder"
    assert ring.paragraphs == ["Though all of them look slightly different."]
    assert crown.type_line == "Wondrous item, artifact (requires attunement)"
    assert crown.paragraphs == ["Unique (uncraftable)", "This crown looks like a braid of pure crystal."]


def test_a_gazette_heading_followed_by_no_known_type_is_a_section_and_a_wrapped_part_title_is_whole():
    issue = gazette_issue(
        [
            line("Charging Shield (Fighter", size=14.5),
            line("Archetype)", size=14.5),
            line("Shield Fighting", size=13),
            line("*Fighter* archetype feature text."),
            line("Glory’s Glaive", size=13),
            line("*Weapon (glaive), uncommon (400 gp)*", indent=4.5),
            line("A red sash adorns the haft."),
        ]
    )
    assert [item.name for item in issue.items] == ["Glory’s Glaive"]
    assert issue.items[0].chapter == "Charging Shield (Fighter Archetype)"
    assert issue.sections == ["Charging Shield (Fighter Archetype): Shield Fighting"]


def test_the_chapters_layout_is_unchanged_an_upright_line_after_a_name_is_no_type_line():
    parsed = parse([line("Ring Thing", size=16), line("Ring, rare (cost 3,000 gp)"), line("Text.")])
    assert parsed.items == []
    assert parse([line("Ring Thing", size=16), line("*Ring, rare (cost 3,000 gp)*"), line("Text.")], CHAPTER_18).items


GAZETTE_PDFS = CACHED.parent


@pytest.mark.skipif(
    not all((GAZETTE_PDFS / f"GPG-Issue-{n}-SRD.pdf").exists() for n in (1, 2, 3)),
    reason="the Gate Pass Gazette PDFs are not cached (var/a5esrd/raw/)",
)
def test_the_cached_gazette_pdfs_give_their_magic_items():
    from tools.a5esrd.pdf import read_gazette

    issues = read_gazette(GAZETTE_PDFS)
    names = {number: [item.name for item in issue.items] for number, issue in issues.items()}
    assert names == {
        1: ["Ring of Inspiration Storing", "Bloodiron Band", "Gloam Bread", "Mindblade"],
        2: [
            "Defensive Umbrella",
            "Bicycle Bell of Flight",
            "Murderous Straight Razor",
            "Spectral Camera",
            "Spirit-Trapping Camera",
            "Useful Top Hat",
        ],
        3: [
            "Cipher Sword",
            "Circlet of the Apprentice",
            "Crown of the Crystal Sovereign",
            "Glory’s Glaive",
            "Ring of Battered Courage",
        ],
    }
    assert all(not issue.not_read and not issue.remarks for issue in issues.values())
