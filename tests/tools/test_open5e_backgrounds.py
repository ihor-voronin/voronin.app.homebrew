"""`tools.open5e.backgrounds.read_benefits` on Open5e's own background benefit strings
(`fixtures/open5e_backgrounds.json`, all 58 records of 2026-12-02); no test reaches the network."""

import json
import re
from pathlib import Path

import pytest

from tools.open5e.backgrounds import (
    A5E_SKILLS,
    ARTISAN_TOOLS,
    BACKGROUND_FIXES,
    GAMING_SETS,
    ITEMS,
    MUSICAL_INSTRUMENTS,
    VEHICLES,
    BackgroundReading,
    Choice,
    apply_fixes,
    read_benefits,
)
from tools.open5e.common import DND_NAMES

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "open5e_backgrounds.json"
RECORDS = {record["key"]: record for record in json.loads(FIXTURE.read_text(encoding="utf-8"))}
READ_TYPES = ("skill_proficiency", "tool_proficiency", "language", "ability_score", "equipment")


def benefit(kind: str, desc: str) -> list[dict]:
    return [{"name": kind, "desc": desc, "type": kind}]


def skills(desc: str, *, a5e: bool = False) -> BackgroundReading:
    return read_benefits(benefit("skill_proficiency", desc), a5e=a5e)


def tools(desc: str) -> BackgroundReading:
    return read_benefits(benefit("tool_proficiency", desc))


def languages(desc: str) -> BackgroundReading:
    return read_benefits(benefit("language", desc))


def equipment(desc: str) -> BackgroundReading:
    return read_benefits(benefit("equipment", desc))


def record(key: str) -> BackgroundReading:
    data = RECORDS[key]
    return read_benefits(data["benefits"], a5e=data["document"]["key"].startswith("a5e"))


# --- skills --------------------------------------------------------------------


def test_fixed_skills():
    reading = skills("History, Insight")
    assert reading.skills == ("history", "insight")
    assert (reading.skill_any, reading.choices, reading.unread, reading.by_the_book) == (0, (), (), None)


def test_fixed_skills_joined_by_and():
    assert skills("Religion and Deception.").skills == ("religion", "deception")


def test_a_fixed_skill_and_an_either_pick():
    reading = skills("Religion, and either Insight or Persuasion.")
    assert reading.skills == ("religion",)
    assert reading.choices == (Choice("skill", 1, ("insight", "persuasion")),)
    assert reading.by_the_book == "one skill from Insight or Persuasion."


def test_an_either_pick_of_three_names_a5e_skills():
    reading = skills("Deception, and either Culture, Insight, or Sleight of Hand.")
    assert reading.skills == ("deception",)
    assert reading.choices == (Choice("skill", 1, ("culture", "insight", "sleight_of_hand")),)


def test_two_fixed_skills_and_a_pick():
    reading = skills("Culture, History, and either Animal Handling or Persuasion.")
    assert reading.skills == ("culture", "history")
    assert reading.choices == (Choice("skill", 1, ("animal_handling", "persuasion")),)


def test_your_choice_of_two_from_among():
    reading = skills("Your choice of two from among Arcana, History, and Persuasion.")
    assert reading.skills == ()
    assert reading.choices == (Choice("skill", 2, ("arcana", "history", "persuasion")),)
    assert reading.by_the_book == "two skills from Arcana, History, or Persuasion."


@pytest.mark.parametrize(
    ("desc", "fixed", "options"),
    [
        (
            "Deception, plus your choice of one between Sleight of Hand or Stealth.",
            "deception",
            ("sleight_of_hand", "stealth"),
        ),
        (
            "Insight plus one of your choice from among Intimidation or Persuasion",
            "insight",
            ("intimidation", "persuasion"),
        ),
    ],
)
def test_other_wordings_of_one_pick(desc, fixed, options):
    reading = skills(desc)
    assert reading.skills == (fixed,)
    assert reading.choices == (Choice("skill", 1, options),)


def test_a_pick_with_its_reason_keeps_the_reason():
    reading = skills("Perception, and either Arcana, Nature, or Religion based on the source of your curse.")
    assert reading.choices == (Choice("skill", 1, ("arcana", "nature", "religion")),)
    assert reading.by_the_book == "one skill from Arcana, Nature, or Religion, based on the source of your curse."


def test_any_skills_outside_a5e_are_skill_any():
    reading = skills("Two of your choice.")
    assert (reading.skill_any, reading.choices, reading.by_the_book) == (2, (), None)


def test_any_skills_in_a5e_are_a_pick_of_its_twenty():
    reading = skills("Two of your choice.", a5e=True)
    assert reading.skill_any == 0
    assert reading.choices == (Choice("skill", 2, A5E_SKILLS),)
    assert len(A5E_SKILLS) == 20
    assert {"culture", "engineering", "sleight_of_hand"} <= set(A5E_SKILLS)
    assert reading.by_the_book == "two skills of your choice."


def test_haunted_any_skill_the_spirit_imparted():
    reading = skills("Religion, and any one skill of your choice that the spirit has imparted to you.", a5e=True)
    assert reading.skills == ("religion",)
    assert reading.choices == (Choice("skill", 1, A5E_SKILLS),)
    assert reading.skill_any == 0
    assert reading.by_the_book == "one skill of your choice that the spirit has imparted to you."


def test_an_unknown_skill_is_unread():
    reading = skills("Religion, Underwater Basket Weaving")
    assert reading.skills == ()
    assert reading.unread == ("Religion, Underwater Basket Weaving",)


# --- tools ---------------------------------------------------------------------


def test_no_additional_tools_is_read_as_nothing():
    reading = tools("No additional tool proficiencies")
    assert reading == read_benefits([])


@pytest.mark.parametrize(
    "desc", ["One artisan's tools set of your choice", "One type of artisan’s tools or smith’s tools."]
)
def test_one_artisans_tools(desc):
    reading = tools(desc)
    assert reading.choices == (Choice("tool", 1, ARTISAN_TOOLS),)
    assert reading.tools == ()


def test_either_one_of_several_groups_is_one_pick_over_their_union():
    reading = tools("Either one type of artisan’s tools, musical instrument, or vehicle.")
    assert reading.choices == (Choice("tool", 1, ARTISAN_TOOLS + MUSICAL_INSTRUMENTS + VEHICLES),)
    assert reading.by_the_book == "one tool from artisan's tools, musical instruments, or vehicles."


def test_fixed_tools():
    assert tools("Navigator's tools, vehicles (water)").tools == ("navigator's tools", "vehicles (water)")
    assert tools("Navigator’s tools, water vehicles.").tools == ("navigator's tools", "vehicles (water)")
    assert tools("Cartographers’ tools.").tools == ("cartographer's tools",)
    assert tools("Herbalist kit").tools == ("herbalism kit",)


def test_two_tools_of_your_choice():
    reading = tools("Two of your choice")
    assert (reading.tools_any, reading.choices, reading.by_the_book) == (2, (), None)


def test_a_gaming_set_pick_next_to_a_fixed_tool():
    reading = tools("One type of gaming set, thieves' tools")
    assert reading.tools == ("thieves' tools",)
    assert reading.choices == (Choice("tool", 1, GAMING_SETS),)


def test_two_picks_in_one_benefit():
    reading = tools("One type of artisan’s tools, one vehicle.")
    assert reading.choices == (Choice("tool", 1, ARTISAN_TOOLS), Choice("tool", 1, VEHICLES))


def test_your_choice_of_one_from_named_tools():
    reading = tools("Your choice of one from Thieves’ Tools, Forgery Kit, or Disguise Kit.")
    assert reading.choices == (Choice("tool", 1, ("thieves' tools", "forgery kit", "disguise kit")),)


@pytest.mark.parametrize(
    "desc",
    ["Thieves’ tools,", "Thieves’ tools, and", "Either thieves’ tools or forgery kit,", "Either forgery kit,"],
)
def test_a_tool_list_ending_in_an_empty_clause_is_unread(desc):
    """A text with nothing after its last «,» (or «, and») is the book's typo, not a crash of the whole map run."""
    reading = tools(desc)
    assert reading.unread == (desc,)
    assert (reading.tools, reading.choices) == ((), ())


# --- languages -----------------------------------------------------------------


@pytest.mark.parametrize("desc", ["One of your choice", "One of your choice.", "One language of your choice"])
def test_one_language_of_your_choice(desc):
    reading = languages(desc)
    assert (reading.languages_any_standard, reading.choices, reading.by_the_book) == (1, (), None)


def hinted(count: int, text: str) -> dict:
    """A hinted pick as the mapper writes it (ruling R8: the English in `text_uk` too; the translation's Ukrainian
    later)."""
    return {"count": count, "text_uk": text, "text_en": text}


def test_six_languages_three_of_them_dead_are_a_hinted_pick():
    """Dungeon Robber: dnd has no dead languages, so the six are the player's own text under the book's hint."""
    reading = languages("Any six (three of them no longer spoken).")
    assert reading.languages_custom_any == (hinted(6, "any six languages, three of them no longer spoken"),)
    assert (reading.choices, reading.languages_any_standard) == ((), 0)
    assert reading.by_the_book == "six languages of your choice, three of them no longer spoken."


def test_haunted_languages_one_standard_and_the_spirits_own_hinted():
    reading = languages("Two of your choice, one of which is the spirit’s native language.")
    assert reading.languages_custom_any == (hinted(1, "the spirit's native language"),)
    assert (reading.choices, reading.languages_any_standard) == ((), 1)
    assert reading.by_the_book == "two languages of your choice, one of which is the spirit's native language."


def test_thieves_cant_is_a_named_language():
    assert languages("Thieves’ Cant").languages == ("thieves' cant",)
    assert languages("Sylvan").languages == ("sylvan",)


def test_typically_your_adoptive_parents_language_is_a_hinted_pick():
    reading = languages("One language of your choice, typically your adopted parents' language (if any)")
    assert reading.languages_custom_any == (hinted(1, "typically your adopted parents' language (if any)"),)
    assert (reading.languages_any_standard, reading.choices) == (0, ())
    assert reading.by_the_book == "one language of your choice, typically your adopted parents' language (if any)."


@pytest.mark.parametrize(
    "desc",
    [
        "Two of your choice, one of which is the language of the ancient and long forgotten spirit that haunts you",
        "One of your choice, typically the language spoken by the people of the far-off land where you grew up",
    ],
)
def test_a_hint_longer_than_dnd_takes_is_unread(desc):
    """dnd takes a hint of at most 60 characters: a longer one is not cut, the benefit is unread."""
    reading = languages(desc)
    assert reading.unread == (desc,)
    assert (reading.languages_custom_any, reading.languages_any_standard) == ((), 0)


@pytest.mark.parametrize(
    ("desc", "count", "hint"),
    [
        ("One of your choice, typically İstanbul's tongue", 1, "typically İstanbul's tongue"),
        ("Two of your choice, one of which is İgnan, the old tongue", 1, "İgnan, the old tongue"),
        ("Any two (İgnan dialects)", 2, "any two languages, İgnan dialects"),
    ],
)
def test_a_hint_is_the_books_words_when_lower_case_is_longer(desc, count, hint):
    """«İ» is two characters in lower case: the hint is cut where the match on the book's own text says, never at an
    offset of the lower-cased text."""
    assert languages(desc).languages_custom_any == (hinted(count, hint),)


def test_no_additional_languages():
    assert languages("No additional languages") == read_benefits([])


# --- ability scores ------------------------------------------------------------


@pytest.mark.parametrize(
    "desc",
    [
        "+1 to Wisdom and one other ability score.",
        "+1 Wisdom and one other ability score of your choice.",
    ],
)
def test_a5e_ability_increase(desc):
    reading = read_benefits(benefit("ability_score", desc), a5e=True)
    assert (reading.ability_fixed, reading.ability_choice) == ({"wis": 1}, 1)
    assert reading.by_the_book == "+1 to Wisdom and +1 to one other ability score."


def test_a_2024_ability_list_is_unread():
    reading = read_benefits(benefit("ability_score", "Intelligence, Wisdom, Charisma"))
    assert reading.unread == ("Intelligence, Wisdom, Charisma",)
    assert reading.ability_fixed == {}


# --- equipment -----------------------------------------------------------------


def test_equipment_with_an_or_list():
    reading = equipment(
        "Holy symbol (amulet or reliquary), common clothes, robe, and a prayer book, prayer wheel, or prayer beads."
    )
    assert reading.equipment == [
        {
            "_": [
                {
                    "special": "holy symbol (amulet or reliquary)",
                    "text_uk": "holy symbol (amulet or reliquary)",
                    "quantity": 1,
                },
                {"item": "common clothes", "quantity": 1},
                {"item": "robes", "quantity": 1},
            ]
        },
        {
            "a": [{"special": "prayer book", "text_uk": "prayer book", "quantity": 1}],
            "b": [{"special": "prayer wheel", "text_uk": "prayer wheel", "quantity": 1}],
            "c": [{"special": "prayer beads", "text_uk": "prayer beads", "quantity": 1}],
        },
    ]
    assert reading.unread == ()


LETTER = "letter of passage from a local minor authority or traveling papers that signify you as a traveling diplomat"


def test_coins_in_a_pouch_are_money_after_the_pouch():
    reading = equipment(
        "A set of fine clothes, a letter of passage from a local minor authority or traveling papers "
        "that signify you as a traveling diplomat, and a belt pouch containing 20 gp"
    )
    assert reading.equipment == [
        {
            "_": [
                {"item": "fine clothes", "quantity": 1},
                {
                    "special": LETTER,
                    "text_uk": LETTER,
                    "quantity": 1,
                },
                {"item": "pouch", "quantity": 1},
                {"money": {"gp": 20}},
            ]
        }
    ]


def test_conditional_and_dependent_equipment_is_special_verbatim():
    adventurer = equipment(
        "A dagger, quarterstaff, or shortsword (if proficient), an old souvenir from your previous adventuring days, "
        "a set of traveler's clothes, 50 feet of hempen rope, and a belt pouch containing 15 gp"
    )
    assert adventurer.equipment == [
        {
            "_": [
                {
                    "special": "old souvenir from your previous adventuring days",
                    "text_uk": "old souvenir from your previous adventuring days",
                    "quantity": 1,
                },
                {"item": "traveler's clothes", "quantity": 1},
                {"item": "hempen rope (50 feet)", "quantity": 1},
                {"item": "pouch", "quantity": 1},
                {"money": {"gp": 15}},
            ]
        },
        {
            "a": [{"item": "dagger", "quantity": 1}],
            "b": [{"item": "quarterstaff", "quantity": 1}],
            "c": [{"special": "shortsword (if proficient)", "text_uk": "shortsword (if proficient)", "quantity": 1}],
        },
    ]
    perfume = record("toh_parfumier").equipment[0]["_"]
    assert {
        "special": "1d4 metal or crystal (shatter-proof) perfume bottles",
        "text_uk": "1d4 metal or crystal (shatter-proof) perfume bottles",
        "quantity": 1,
    } in perfume
    syndicate = record("tdcs_crime-syndicate-member").equipment[0]["_"]
    assert {
        "special": "tools to match your choice of tool proficiency",
        "text_uk": "tools to match your choice of tool proficiency",
        "quantity": 1,
    } in syndicate
    farmer = record("a5e-ag_farmer").equipment[0]["_"]
    assert {"special": "mule with saddlebags", "text_uk": "mule with saddlebags", "quantity": 1} in farmer


def test_counted_items_and_kinds_of_equipment():
    reading = equipment(
        "Healer's satchel, herbalism kit, common clothes, 7 days rations, and a prayer book, "
        "prayer wheel, or prayer beads."
    )
    assert {"item": "rations (1 day)", "quantity": 7} in reading.equipment[0]["_"]
    assert equipment("Lute or other musical instrument, costume.").equipment == [
        {"_": [{"equipment_type": "instrumentMusical", "quantity": 1}, {"item": "costume clothes", "quantity": 1}]}
    ]
    assert equipment("One set of artisan's tools or one instrument, traveler's clothes, guild badge.").equipment == [
        {
            "_": [
                {"item": "traveler's clothes", "quantity": 1},
                {"special": "guild badge", "text_uk": "guild badge", "quantity": 1},
            ]
        },
        {
            "a": [{"equipment_type": "toolArtisan", "quantity": 1}],
            "b": [{"equipment_type": "instrumentMusical", "quantity": 1}],
        },
    ]


def test_an_or_run_that_is_one_thing_stays_one_verbatim_line():
    minstrel = record("toh_northern-minstrel").equipment
    book = "book collecting all the songs, poems, or stories you know"
    assert minstrel[0]["_"][0] == {"special": book, "text_uk": book, "quantity": 1}
    assert len(minstrel) == 1
    adoptee = record("toh_monstrous-adoptee").equipment[0]["_"]
    assert {
        "special": "collection of bones, shells, or other natural objects",
        "text_uk": "collection of bones, shells, or other natural objects",
        "quantity": 1,
    } in adoptee


def test_an_or_inside_one_part_is_a_choice_only_of_dnds_items():
    assert record("toh_sentry").equipment[1] == {
        "a": [{"item": "dice set", "quantity": 1}],
        "b": [{"item": "playing card set", "quantity": 1}],
    }
    trophy = record("toh_trophy-hunter").equipment
    assert trophy == [
        {
            "_": [
                {
                    "special": "donkey or mule with bit and bridle",
                    "text_uk": "donkey or mule with bit and bridle",
                    "quantity": 1,
                },
                {
                    "special": "cold-weather or warm-weather clothes",
                    "text_uk": "cold-weather or warm-weather clothes",
                    "quantity": 1,
                },
                {"item": "pouch", "quantity": 1},
                {"money": {"gp": 5}},
            ]
        }
    ]
    assert record("tdcs_lyceum-student").equipment[0]["_"][-1] == {"money": {"gp": 10}}  # «containing 10g»
    assert record("toh_parfumier").equipment[0]["_"][-2:] == [
        {"special": "silk purse", "text_uk": "silk purse", "quantity": 1},
        {"money": {"gp": 10}},
    ]


def test_a_tool_inside_a_named_group_is_not_named_twice():
    assert record("a5e-ag_artisan").by_the_book == (
        "one skill from Insight or History; one tool from artisan's tools; "
        "+1 to Intelligence and +1 to one other ability score."
    )


def test_any_artisans_tools_except_one_is_a_kind_with_its_exception():
    reading = equipment("Any artisan's tools except alchemist's supplies, common clothes.")
    assert reading.equipment == [
        {
            "_": [
                {
                    "equipment_type": "toolArtisan",
                    "except": ["alchemist's supplies"],
                    "quantity": 1,
                    "text_uk": "any artisan's tools except alchemist's supplies",
                },
                {"item": "common clothes", "quantity": 1},
            ]
        }
    ]
    odd = equipment("Any artisan's tools except a dragon's hoard")
    assert odd.equipment == [
        {
            "_": [
                {
                    "special": "any artisan's tools except a dragon's hoard",
                    "text_uk": "any artisan's tools except a dragon's hoard",
                    "quantity": 1,
                }
            ]
        }
    ]


#: dnd's starting_equipment shape (dnd-sheet `contract/compendium-format.json` homebrew.background_mechanics, commit
#: 2a1ff49): `text_uk` is required on `special` and written on a kind with `except`; the reader writes the English
#: there (ruling R8, as `name_uk` / `text_uk` of an `.en.json`), the translation step the Ukrainian.
SHAPES = {"item": {"item", "quantity"}, "equipment_type": {"equipment_type", "except", "quantity", "text_uk"}}
SHAPES |= {"special": {"special", "text_uk", "quantity"}, "money": {"money"}}


def test_every_equipment_line_has_dnds_shape():
    for key, data in RECORDS.items():
        a5e = data["document"]["key"].startswith("a5e")
        for group in read_benefits(data["benefits"], a5e=a5e).equipment:
            keys = list(group)
            assert keys == ["_"] or (len(keys) >= 2 and keys == [chr(ord("a") + i) for i in range(len(keys))]), key
            for entries in group.values():
                assert entries, key
                for entry in entries:
                    kind = next(kind for kind in SHAPES if kind in entry)
                    assert set(entry) <= SHAPES[kind] and set(entry) - {"except", "quantity", "text_uk"} == {kind}, (
                        key,
                        entry,
                    )
                    if kind == "special":
                        assert entry["text_uk"] == entry["special"], (key, entry)
                        assert entry["text_uk"].strip(), (key, entry)
                    elif "except" in entry:  # the whole line, as the special lines write it (ruling R8)
                        expected = f"any artisan's tools except {', '.join(entry['except'])}"
                        assert entry["text_uk"] == expected, (key, entry)
                    else:
                        assert "text_uk" not in entry, (key, entry)
                    if kind == "money":
                        assert keys == ["_"] and set(entry["money"]) <= {"pp", "gp", "ep", "sp", "cp"}, key
                        assert all(isinstance(n, int) and n >= 1 for n in entry["money"].values()), key
                    else:
                        assert 1 <= entry["quantity"] <= 1000, (key, entry)
                    if kind == "item":
                        assert entry["item"] == entry["item"].casefold(), (key, entry)


def test_a_2024_equipment_choice_is_unread():
    desc = next(item["desc"] for item in RECORDS["srd-2024_acolyte"]["benefits"] if item["type"] == "equipment")
    assert desc.startswith("*Choose A or B:* (A) Calligrapher's Supplies")
    reading = equipment(desc)
    assert (reading.equipment, reading.unread) == ([], (desc,))


def _dnd_item_names() -> set[str]:
    """dnd's item names as its backgrounds write them: `Clothes, common` is `common clothes`."""
    names = set()
    for pinned in json.loads(DND_NAMES.read_text(encoding="utf-8"))["item"]:
        name = pinned.replace("’", "'").casefold()
        names.add(name)
        inverted = re.fullmatch(r"([^,(]+), ([^(]+?)( \(.*\))?", name)
        if inverted:
            names.add(f"{inverted[2]} {inverted[1]}{inverted[3] or ''}")
    return names


def test_every_item_the_reader_names_is_dnds():
    assert set(ITEMS.values()) - _dnd_item_names() == set()


# --- whole records -------------------------------------------------------------


def test_feature_and_by_the_book_of_a_whole_record():
    reading = record("a5e-ag_acolyte")
    assert reading.feature is None  # Open5e lists no feature benefit for A5E's Acolyte
    assert reading.skills == ("religion",)
    assert reading.languages_any_standard == 1
    assert (
        reading.by_the_book == "one skill from Insight or Persuasion; +1 to Wisdom and +1 to one other ability score."
    )
    assert record("toh_court-servant").feature == "Servant's Invisibility"
    assert record("toh_court-servant").by_the_book == "one tool from artisan's tools."


#: The benefit texts no rule reads, by record: `srd-2024` (not taken) writes 2024 ability lists and A/B equipment.
EXPECTED_UNREAD = {
    "srd-2024_acolyte": ("ability_score", "equipment"),
    "srd-2024_criminal": ("ability_score", "equipment"),
    "srd-2024_sage": ("ability_score", "equipment"),
    "srd-2024_soldier": ("ability_score", "equipment"),
}


def _contributed(reading: BackgroundReading, kind: str) -> bool:
    picks = {choice.category for choice in reading.choices}
    return {
        "skill_proficiency": bool(reading.skills or reading.skill_any or "skill" in picks),
        "tool_proficiency": bool(reading.tools or reading.tools_any or "tool" in picks),
        "language": bool(reading.languages or reading.languages_any_standard or reading.languages_custom_any),
        "ability_score": bool(reading.ability_fixed or reading.ability_choice),
        "equipment": bool(reading.equipment),
    }[kind]


NOTHING = re.compile(r"no additional (tool proficiencies|languages)", re.IGNORECASE)


def test_every_open5e_background_is_read_or_reported():
    unread: dict[str, tuple[str, ...]] = {}
    for key, data in RECORDS.items():
        a5e = data["document"]["key"].startswith("a5e")
        for item in data["benefits"]:
            if item["type"] not in READ_TYPES:
                continue
            reading = read_benefits([item], a5e=a5e)
            if reading.unread:
                assert reading.unread == (item["desc"],)
                unread[key] = (*unread.get(key, ()), item["type"])
            else:
                assert _contributed(reading, item["type"]) or NOTHING.fullmatch(item["desc"]), (key, item)
    listing = "\n".join(
        f"{key} {item['type']}: {item['desc']}"
        for key, kinds in unread.items()
        for item in RECORDS[key]["benefits"]
        if item["type"] in kinds
    )
    assert {key: tuple(sorted(kinds)) for key, kinds in unread.items()} == EXPECTED_UNREAD, listing


def test_a_whole_record_reads_as_the_sum_of_its_benefits():
    reading = record("a5e-gpg_haunted")
    assert reading.choices == (Choice("skill", 1, A5E_SKILLS),)
    spirit = hinted(1, "the spirit's native language")
    assert (reading.languages_any_standard, reading.languages_custom_any) == (1, (spirit,))
    assert reading.ability_fixed == {"wis": 1}
    assert reading.feature == "Silent Aid"
    assert reading.by_the_book == (
        "one skill of your choice that the spirit has imparted to you; two languages of your choice, one of which is "
        "the spirit's native language; +1 to Wisdom and +1 to one other ability score."
    )


@pytest.mark.parametrize(
    "desc",
    [
        "Common clothes, dagger, mace, or spear.",  # where the pick starts is not written: common clothes may be given
        "A club, handaxe, or spear, common clothes, dagger, mace, or spear",  # nor when the walk meets an earlier pick
    ],
)
def test_an_or_run_with_no_word_to_start_it_is_unread(desc):
    reading = equipment(desc)
    assert (reading.equipment, reading.unread) == ([], (desc,))


def test_an_or_run_that_is_the_whole_list_or_starts_at_an_article_is_a_pick():
    assert equipment("Dagger, mace, or spear").equipment == [
        {
            "a": [{"item": "dagger", "quantity": 1}],
            "b": [{"special": "mace", "text_uk": "mace", "quantity": 1}],
            "c": [{"item": "spear", "quantity": 1}],
        }
    ]
    assert equipment("Common clothes, shovel, and a dagger, mace, or spear").equipment[0] == {
        "_": [{"item": "common clothes", "quantity": 1}, {"item": "shovel", "quantity": 1}]
    }


def test_a_fix_replaces_its_fields_of_the_reading_with_a_copy():
    """`apply_fixes`: the one place the mapper and the effects tools take `BACKGROUND_FIXES` from."""
    reading = read_benefits(RECORDS["a5e-ag_acolyte"]["benefits"], a5e=True)
    fixed = apply_fixes("a5e-ag_acolyte", reading)

    assert fixed.equipment == BACKGROUND_FIXES["a5e-ag_acolyte"]["equipment"]
    assert (fixed.skills, fixed.languages, fixed.choices) == (reading.skills, reading.languages, reading.choices)
    fixed.equipment[0]["_"].clear()
    assert BACKGROUND_FIXES["a5e-ag_acolyte"]["equipment"][0]["_"]  # the table is never shared
    assert apply_fixes("toh_innkeeper", reading) == reading
