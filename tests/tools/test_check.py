"""`tools.open5e.check`: every rule a translated batch is held to, and the pinned dnd-sheet files."""

import copy
import json
import re
import subprocess
from pathlib import Path

import pytest
import yaml

from homebrew.authoring.domain.dnd_reference import normalise_name
from tools.open5e.check import (
    TRANSLATION,
    Problem,
    check_batch,
    english_path,
    load_rules,
    main,
    name_rows,
    read_overrides,
    read_source,
    read_waivers,
    split_waived,
)
from tools.open5e.common import A5E_RENAMED_SUFFIX, INCLUDED, NO_NOTICE, PARSED_DOCUMENTS, REPO
from tools.open5e.map import map_background, renamed

RULES = load_rules()
DND_SHEET = REPO.parent / "dnd-sheet"

TEXT = (
    "You imbue a terrifying visage onto a gourd and toss it ahead of you to a spot of your choosing within range. "
    "Each creature within 15 feet of that spot takes 6d8 psychic damage and becomes frightened of you for 1 minute; "
    "a successful Wisdom saving throw halves the damage and negates the fright."
)
TEXT_UK = (
    "Ви надаєте гарбузу жахливого обличчя й кидаєте його в обрану точку в межах дистанції. Кожна істота в межах "
    "15 футів від цієї точки отримує 6d8 психічного урону й стає переляканою вами на 1 хвилину; успішний рятівний "
    "кидок Мудрості вдвічі зменшує урон і скасовує переляк."
)
HIGHER = (
    "If you cast this spell using a spell slot of 5th level or higher, the damage increases by 1d8 for each slot "
    "level above 4th."
)
HIGHER_UK = (
    "Якщо ви чаруєте це закляття, використовуючи комірку 5-го рівня або вищого, урон збільшується на 1d8 за кожен "
    "рівень комірки вище 4-го."
)
SOURCE = {
    "document_key": "deepm",
    "document_title": "Deep Magic for 5th Edition",
    "publisher": "Kobold Press",
    "authors": "Dan Dillon, Chris Harris, and Jeff Lee",
    "game_system": "5e-2014",
    "license": "OGL-1.0a",
    "url": "https://open5e.com/spells/deepm_abhorrent-apparition",
}


def spell_en(key: str = "deepm_abhorrent-apparition", name: str = "Abhorrent Apparition") -> dict:
    return {
        "source_key": key,
        "kind": "spell",
        "draft": {
            "name_uk": name,
            "name_en": name,
            "text_uk": TEXT,
            "data": {
                "level": 4,
                "school": "illusion",
                "ritual": False,
                "concentration": False,
                "casting_time": "1 action",
                "range": "60 feet",
                "components": "M (a gourd with a face carved on it)",
                "duration": "Instantaneous",
                "classes": ["bard", "sorcerer", "wizard"],
                "at_higher_levels": HIGHER,
            },
            "mechanics": None,
            "features": [],
        },
        "source": dict(SOURCE),
    }


def spell_uk(
    key: str = "deepm_abhorrent-apparition", name: str = "Жахлива примара", name_en: str = "Abhorrent Apparition"
) -> dict:
    record = spell_en(key, name_en)
    record["draft"].update(name_uk=name, text_uk=TEXT_UK)
    record["draft"]["data"].update(
        casting_time="1 дія",
        range="60 футів",
        components="М (гарбуз із вирізаним на ньому обличчям)",
        duration="Миттєва",
        at_higher_levels=HIGHER_UK,
    )
    return record


def item_en() -> dict:
    return {
        "source_key": "vom_test-blade",
        "kind": "item",
        "draft": {
            "name_uk": "Test Blade",
            "name_en": "Test Blade",
            "text_uk": "You gain a +1 bonus to attack and damage rolls made with this magic weapon. It weighs 3 lb.",
            "data": {
                "item_type": "weapon",
                "rarity": "uncommon",
                "magical": True,
                "attunement": False,
                "base_item": "Longsword",
                "group": "martial weapon",
                "cost": None,
                "weight": "3 lb.",
                "armor_class": None,
                "damage": "1d8 slashing",
                "properties": "Versatile (1d10)",
                "stealth": None,
                "strength": None,
            },
            "mechanics": None,
            "features": [],
        },
        "source": {**SOURCE, "document_key": "vom", "url": "https://open5e.com/magic-items/vom_test-blade"},
    }


def item_uk() -> dict:
    record = item_en()
    record["draft"].update(
        name_uk="Випробувальний клинок",
        text_uk="Ви отримуєте бонус +1 до кидків атаки й урону цією магічною зброєю. Вона важить 3 фнт.",
    )
    record["draft"]["data"].update(
        base_item="Довгий меч",
        group="Військова зброя",
        weight="3 фнт.",
        damage="1d8 рубаний",
        properties="Універсальна (1d10)",
    )
    return record


def batch(*records: dict) -> dict:
    return {"records": [copy.deepcopy(record) for record in records]}


def problems(en: dict, uk: dict) -> list[str]:
    return [problem.line() for problem in check_batch(en, uk, RULES)]


def one_uk(change) -> list[str]:
    """The problems of a one-spell batch whose Ukrainian record `change` edits in place."""
    uk = spell_uk()
    change(uk)
    return problems(batch(spell_en()), batch(uk))


def text(value: str):
    def change(record: dict) -> None:
        record["draft"]["text_uk"] = value

    return change


# --- a good batch -------------------------------------------------------------


def test_a_good_translation_passes():
    assert problems(batch(spell_en(), item_en()), batch(item_uk(), spell_uk())) == []


def test_problem_line_is_key_and_reason():
    assert Problem("deepm_x", "немає запису").line() == "deepm_x: немає запису"


# --- records and fields -------------------------------------------------------


def test_missing_record_is_reported_by_key():
    found = problems(batch(spell_en(), item_en()), batch(spell_uk()))
    assert found == ["vom_test-blade: немає запису в перекладі"]


def test_records_are_matched_by_key_not_position():
    other_en, other_uk = spell_en("deepm_other", "Other"), spell_uk("deepm_other", "Інша примара", "Other")
    assert problems(batch(spell_en(), other_en), batch(other_uk, spell_uk())) == []


def test_extra_and_repeated_records_are_reported():
    found = problems(batch(spell_en()), batch(spell_uk(), spell_uk(), spell_uk("deepm_stray")))
    assert "deepm_abhorrent-apparition: запис повторюється" in found
    assert "deepm_stray: зайвий запис: в англійському файлі його немає" in found


def test_a_file_that_is_not_a_batch_is_reported():
    assert problems(batch(spell_en()), {"rows": []}) == ["файл: немає списку records"]


def test_missing_field_is_reported():
    found = one_uk(lambda r: r["draft"]["data"].pop("range"))
    assert found == ["deepm_abhorrent-apparition: немає поля draft.data.range"]


def test_extra_field_is_reported():
    found = one_uk(lambda r: r["draft"].update(notes="мої нотатки"))
    assert found == ["deepm_abhorrent-apparition: зайве поле draft.notes"]


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("kind",), "feat"),
        (("source", "authors"), "Хтось"),
        (("draft", "data", "level"), 5),
        (("draft", "data", "school"), "ілюзія"),
        (("draft", "data", "classes"), ["бард"]),
        (("draft", "mechanics"), {}),
    ],
)
def test_fields_that_are_not_text_must_stay_as_in_english(path, value):
    def change(record: dict) -> None:
        target = record
        for step in path[:-1]:
            target = target[step]
        target[path[-1]] = value

    found = one_uk(change)
    assert len(found) == 1
    assert found[0].startswith(f"deepm_abhorrent-apparition: змінено {'.'.join(path)}")


def test_name_en_must_stay_unchanged():
    found = one_uk(lambda r: r["draft"].update(name_en="Жахлива примара"))
    assert found == ["deepm_abhorrent-apparition: змінено draft.name_en (було «Abhorrent Apparition»)"]


def test_a_null_text_field_stays_null():
    en, uk = spell_en(), spell_uk()
    en["draft"]["data"]["at_higher_levels"] = None
    assert problems(batch(en), batch(uk)) == [
        "deepm_abhorrent-apparition: draft.data.at_higher_levels: в англійському null, у перекладі теж має бути null"
    ]


# --- empty text and names -----------------------------------------------------


@pytest.mark.parametrize("value", ["", "   ", None])
def test_empty_text_is_reported(value):
    assert one_uk(text(value)) == ["deepm_abhorrent-apparition: draft.text_uk: порожній текст"]


def test_empty_data_text_is_reported():
    found = one_uk(lambda r: r["draft"]["data"].update(duration=""))
    assert found == ["deepm_abhorrent-apparition: draft.data.duration: порожній текст"]


def test_name_uk_must_be_present():
    found = one_uk(lambda r: r["draft"].update(name_uk=" "))
    assert found == ["deepm_abhorrent-apparition: draft.name_uk: порожній текст"]


def test_name_uk_has_no_parentheses():
    found = one_uk(lambda r: r["draft"].update(name_uk="Жахлива примара (Abhorrent Apparition)"))
    assert "deepm_abhorrent-apparition: draft.name_uk: без дужок — англійську назву сайт додає сам" in found


def test_a_name_dnd_sheet_has_must_be_dnd_sheets():
    en, uk = spell_en("deepm_fireball", "Fireball"), spell_uk("deepm_fireball", "Куля полум’я", "Fireball")
    assert problems(batch(en), batch(uk)) == [
        "deepm_fireball: draft.name_uk: dnd-sheet називає «Fireball» «Вогняна куля» — пишіть так само"
    ]
    assert problems(batch(en), batch(spell_uk("deepm_fireball", "Вогняна куля", "Fireball"))) == []


def test_the_same_name_exceptions_keep_their_own_name():
    en = item_en()
    en["source_key"] = "vom_feather-token"
    en["draft"]["name_uk"] = en["draft"]["name_en"] = "Feather Token"
    uk = item_uk()
    uk["source_key"] = "vom_feather-token"
    uk["draft"].update(name_en="Feather Token", name_uk="Пір’яний жетон")
    assert all("dnd-sheet називає" not in line for line in problems(batch(en), batch(uk)))


# --- numbers, dice, markdown --------------------------------------------------


def test_lost_dice_is_reported():
    found = one_uk(text(TEXT_UK.replace("6d8", "6к8")))
    assert "deepm_abhorrent-apparition: draft.text_uk: загублено кістку 6d8" in found


def test_changed_dice_is_reported_both_ways():
    found = one_uk(text(TEXT_UK.replace("6d8", "6d6")))
    assert "deepm_abhorrent-apparition: draft.text_uk: загублено кістку 6d8" in found
    assert "deepm_abhorrent-apparition: draft.text_uk: зайва кістка 6d6" in found


def test_lost_number_is_reported():
    found = one_uk(text(TEXT_UK.replace("15 футів", "4,5 метра")))
    assert "deepm_abhorrent-apparition: draft.text_uk: загублено число 15" in found


def test_numbers_in_data_fields_are_checked():
    found = one_uk(lambda r: r["draft"]["data"].update(range="18 метрів"))
    assert found == [
        "deepm_abhorrent-apparition: draft.data.range: загублено число 60",
        "deepm_abhorrent-apparition: draft.data.range: зайве число 18",
    ]


def test_ordinals_and_thousands_are_not_false_alarms():
    en, uk = spell_en(), spell_uk()
    en["draft"]["text_uk"] = TEXT + " It costs 1,000 gp at 5th level."
    uk["draft"]["text_uk"] = TEXT_UK + " На 5-му рівні це коштує 1 000 зм."
    assert problems(batch(en), batch(uk)) == []


def test_a_changed_ordinal_is_reported():
    found = one_uk(
        lambda r: r["draft"]["data"].update(at_higher_levels=HIGHER_UK.replace("5-го", "7-го").replace("4-го", "9-го"))
    )
    assert found == [
        "deepm_abhorrent-apparition: draft.data.at_higher_levels: загублено число 4",
        "deepm_abhorrent-apparition: draft.data.at_higher_levels: загублено число 5",
        "deepm_abhorrent-apparition: draft.data.at_higher_levels: зайве число 7",
        "deepm_abhorrent-apparition: draft.data.at_higher_levels: зайве число 9",
    ]


def test_ordinals_in_both_languages_compare_by_number():
    en, uk = spell_en(), spell_uk()
    en["draft"]["text_uk"] = TEXT + " A 1st-level or 3rd level slot, the 2nd time."
    uk["draft"]["text_uk"] = TEXT_UK + " Комірка 1-го чи 3-го рівня, удруге — 2-й раз."
    assert problems(batch(en), batch(uk)) == []


def test_an_added_number_is_reported():
    found = one_uk(text(TEXT_UK.replace("15 футів", "15 футів (99999 кроків)")))
    assert found == ["deepm_abhorrent-apparition: draft.text_uk: зайве число 99999"]


def test_a_die_dropped_from_a_pair_is_reported():
    en, uk = spell_en(), spell_uk()
    en["draft"]["text_uk"] = TEXT + " Roll 2d6 and then 2d6 again."
    uk["draft"]["text_uk"] = TEXT_UK + " Киньте 2d6, а потім ще раз."
    assert problems(batch(en), batch(uk)) == ["deepm_abhorrent-apparition: draft.text_uk: загублено кістку 2d6"]


def test_a_number_repeated_less_often_is_reported():
    en, uk = spell_en(), spell_uk()
    en["draft"]["text_uk"] = TEXT + " It lasts 10 rounds, then 10 more."
    uk["draft"]["text_uk"] = TEXT_UK + " Це триває 10 раундів, а потім ще стільки ж."
    assert problems(batch(en), batch(uk)) == ["deepm_abhorrent-apparition: draft.text_uk: загублено число 10"]


@pytest.mark.parametrize(
    ("english", "ukrainian"),
    [
        ("V, S, M (silver powder worth at least 100gp)", "В, С, М (срібний порошок вартістю щонайменше 100 зм)"),
        ("V, M (a lead-based ink worth at least 10gp)", "В, М (свинцеве чорнило вартістю щонайменше 10 зм)"),
        ("V, S, M (a ruby worth 1,500gp and 5sp)", "В, С, М (рубін вартістю 1 500 зм і 5 ср)"),
    ],
)
def test_numbers_glued_to_units_in_english_count(english, ukrainian):
    en, uk = spell_en(), spell_uk()
    en["draft"]["data"]["components"] = english
    uk["draft"]["data"]["components"] = ukrainian
    assert problems(batch(en), batch(uk)) == []


def test_feet_glued_to_the_number_count_too():
    en, uk = spell_en(), spell_uk()
    en["draft"]["data"]["range"] = "60 ft"
    uk["draft"]["data"]["range"] = "60 футів"
    en["draft"]["text_uk"] = TEXT + " Its speed is 5ft. and it can't fly."
    uk["draft"]["text_uk"] = TEXT_UK + " Його швидкість 5 футів, і літати воно не може."
    assert problems(batch(en), batch(uk)) == []


def test_a_number_glued_to_a_unit_is_still_compared():
    en, uk = spell_en(), spell_uk()
    en["draft"]["data"]["components"] = "M (a gourd worth 100gp)"
    uk["draft"]["data"]["components"] = "М (гарбуз вартістю 200 зм)"
    assert problems(batch(en), batch(uk)) == [
        "deepm_abhorrent-apparition: draft.data.components: загублено число 100",
        "deepm_abhorrent-apparition: draft.data.components: зайве число 200",
    ]


def table(header: str, rows: int = 2) -> str:
    return f"\n\n| {header} | Effect |\n|---|---|\n" + "\n".join(f"| {n} | — |" for n in range(1, rows + 1))


@pytest.mark.parametrize(
    ("english", "ukrainian"),
    [("D6", "К6"), ("D20", "к20"), ("D4", "d4"), ("d10", "К10"), ("D%", "К%")],
)
def test_capital_table_dice_count_as_dice_and_match_ukrainian_k_dice(english, ukrainian):
    en, uk = spell_en(), spell_uk()
    en["draft"]["text_uk"] = TEXT + table(english, 6)
    uk["draft"]["text_uk"] = TEXT_UK + table(ukrainian, 6).replace("Effect", "Ефект")
    assert problems(batch(en), batch(uk)) == []


def test_a_changed_table_die_is_reported():
    en, uk = spell_en(), spell_uk()
    en["draft"]["text_uk"] = TEXT + table("D6")
    uk["draft"]["text_uk"] = TEXT_UK + table("К8").replace("Effect", "Ефект")
    assert problems(batch(en), batch(uk)) == [
        "deepm_abhorrent-apparition: draft.text_uk: загублено кістку d6",
        "deepm_abhorrent-apparition: draft.text_uk: зайва кістка d8",
    ]


def test_a_ukrainian_k_die_outside_a_table_is_still_lost():
    found = one_uk(text(TEXT_UK.replace("6d8", "к8")))
    assert "deepm_abhorrent-apparition: draft.text_uk: загублено кістку 6d8" in found


@pytest.mark.parametrize(("english", "ukrainian"), [("takes a5d8 damage", "отримує 5d8 урону"), ("take1d10", "1d10")])
def test_a_die_glued_to_a_word_in_the_english_counts(english, ukrainian):
    en, uk = spell_en(), spell_uk()
    en["draft"]["text_uk"] = TEXT + f" It {english} more."
    uk["draft"]["text_uk"] = TEXT_UK + f" Вона {ukrainian} ще."
    assert problems(batch(en), batch(uk)) == []


def test_markdown_links_keep_their_target():
    en, uk = spell_en(), spell_uk()
    en["draft"]["text_uk"] = TEXT + " As [dispel magic](https://api.open5e.com/spells/dispel-magic)."
    uk["draft"]["text_uk"] = TEXT_UK + " Як [розвіювання магії](https://api.open5e.com/spells/dispel-magic)."
    assert problems(batch(en), batch(uk)) == []
    uk["draft"]["text_uk"] = TEXT_UK + " Як розвіювання магії."
    assert problems(batch(en), batch(uk)) == [
        "deepm_abhorrent-apparition: draft.text_uk: загублено посилання https://api.open5e.com/spells/dispel-magic"
    ]


def test_markdown_structure_must_stay():
    en, uk = spell_en(), spell_uk()
    en["draft"]["text_uk"] = TEXT + "\n\n- one\n- two\n\n| a | b |\n|---|---|\n| 1 | 2 |"
    uk["draft"]["text_uk"] = TEXT_UK + "\n\n- один\n- два\n\n| а | б |\n|---|---|\n| 1 | 2 |"
    assert problems(batch(en), batch(uk)) == []
    uk["draft"]["text_uk"] = TEXT_UK + "\n\nОдин і два.\n\n| а | б |\n|---|---|\n| 1 | 2 |"
    assert problems(batch(en), batch(uk)) == [
        "deepm_abhorrent-apparition: draft.text_uk: markdown змінено: пунктів списку 2 → 0"
    ]


def test_dropped_italics_and_changed_table_cells_are_reported():
    en, uk = spell_en(), spell_uk()
    en["draft"]["text_uk"] = TEXT + " See *wish*.\n\n| a | b |\n|---|---|\n| 1 | 2 |"
    uk["draft"]["text_uk"] = TEXT_UK + " Див. бажання.\n\n| а | б |\n|---|---|\n| 1, 2 |"
    assert problems(batch(en), batch(uk)) == [
        "deepm_abhorrent-apparition: draft.text_uk: markdown змінено: комірок у рядках таблиці (позначок |) "
        "[3, 3, 3] → [3, 3, 2]",
        "deepm_abhorrent-apparition: draft.text_uk: markdown змінено: позначок * (курсив) 2 → 0",
    ]


# --- Latin letters ------------------------------------------------------------


def test_a_latin_word_left_is_reported():
    found = one_uk(text(TEXT_UK.replace("Мудрості", "Wisdom")))
    assert "deepm_abhorrent-apparition: draft.text_uk: латиницею «Wisdom»" in found


def test_abbreviations_left_in_latin_are_reported():
    found = one_uk(lambda r: r["draft"]["data"].update(components="M (гарбуз із вирізаним на ньому обличчям)"))
    assert found == ["deepm_abhorrent-apparition: draft.data.components: латиницею «M»"]


def test_dice_roman_numerals_and_links_are_allowed_in_latin():
    en, uk = spell_en(), spell_uk()
    en["draft"]["text_uk"] = TEXT + " Roll a d20 and a d% for type II, see [wish](https://api.open5e.com/spells/wish)."
    uk["draft"]["text_uk"] = (
        TEXT_UK + " Киньте d20 і d% для типу II, див. [бажання](https://api.open5e.com/spells/wish)."
    )
    assert problems(batch(en), batch(uk)) == []


def test_a_roman_numeral_the_english_has_not_is_reported():
    found = one_uk(text(TEXT_UK + " Тип II."))
    assert "deepm_abhorrent-apparition: draft.text_uk: латиницею «II»" in found


def test_components_allow_no_latin_letter():
    en, uk = spell_en(), spell_uk()
    en["draft"]["data"]["components"] = "V"
    uk["draft"]["data"]["components"] = "V"
    assert problems(batch(en), batch(uk)) == ["deepm_abhorrent-apparition: draft.data.components: латиницею «V»"]
    uk["draft"]["data"]["components"] = "В"
    assert problems(batch(en), batch(uk)) == []


def test_a_latin_name_is_reported():
    found = one_uk(lambda r: r["draft"].update(name_uk="Abhorrent Apparition"))
    assert "deepm_abhorrent-apparition: draft.name_uk: латиницею «Abhorrent», «Apparition»" in found


# --- forbidden words ----------------------------------------------------------


def test_a_glossary_avoid_hit_is_reported():
    found = one_uk(text(TEXT_UK.replace("рятівний кидок", "кидок порятунку")))
    assert "deepm_abhorrent-apparition: draft.text_uk: «кидок порятунку» — за глосарієм «Рятівний кидок»" in found


def test_a_homebrew_avoid_hit_is_reported():
    found = one_uk(
        lambda r: r["draft"]["data"].update(at_higher_levels=HIGHER_UK.replace("5-го рівня", "5-го уровня"))
    )
    assert found == ["deepm_abhorrent-apparition: draft.data.at_higher_levels: «уровн» — пишіть «Рівень»"]


def test_the_wrong_genitive_plural_of_spells_is_reported():
    found = one_uk(text(f"{TEXT_UK} Ви чаруєте одне з таких закляттів."))
    assert found == ["deepm_abhorrent-apparition: draft.text_uk: «закляттів» — пишіть «заклять»"]


def test_a_spelling_both_lists_forbid_is_reported_once_by_the_glossary():
    found = one_uk(lambda r: r["draft"]["data"].update(at_higher_levels=HIGHER_UK.replace("комірку", "ячейку")))
    assert found == [
        "deepm_abhorrent-apparition: draft.data.at_higher_levels: «ячейк» — за глосарієм «Комірка закляття»"
    ]


@pytest.mark.parametrize(
    ("russianism", "fixed"),
    [
        ("заклинание", "закляття"),
        ("персонаж першого уровня", "персонаж першого рівня"),
        ("ЯЧЕЙКА", "КОМІРКА"),
        ("палаючий гарбуз", "вогняний гарбуз"),
        ("магический гарбуз", "магічний гарбуз"),
        ("если гарбуз", "якщо гарбуз"),
    ],
)
def test_russianisms_are_reported(russianism, fixed):
    assert one_uk(text(f"{TEXT_UK} {fixed}.")) == []
    found = one_uk(text(f"{TEXT_UK} {russianism}."))
    assert len(found) == 1
    assert "— пишіть" in found[0]


def test_a_dnd_sheet_name_is_never_a_forbidden_word():
    # «Бойовий заклинатель» (War Caster) is dnd-sheet's name; «Вогняна сфера» (Flaming Sphere) too.
    assert one_uk(text(f"{TEXT_UK} Риса «Бойовий заклинатель» і закляття вогняна сфера.")) == []


def test_a_declined_dnd_sheet_name_is_never_a_forbidden_word():
    declined = "Завдяки рисі бойового заклинателя ви, як і всі з бойових заклинателів, чаруєте вогняну сферу"
    assert one_uk(text(f"{TEXT_UK} {declined}.")) == []


@pytest.mark.parametrize(
    "dropped", ["палаючу сферу", "літаючий диск Тензера", "догляд за помираючим", "надихаючого лідера"]
)
def test_a_name_dnd_sheet_has_renamed_is_no_longer_exempt(dropped):
    # dnd-sheet 30fd265 renamed Flaming Sphere, Tenser's Floating Disk, Spare the Dying and Inspiring Leader.
    found = one_uk(text(f"{TEXT_UK} Ви чаруєте {dropped}."))
    assert len(found) == 1
    assert "— пишіть" in found[0]


def test_a_forbidden_word_outside_a_name_is_still_reported():
    found = one_uk(text(f"{TEXT_UK} Палаючий вогонь лиже бойового заклинателя."))
    assert len(found) == 1
    assert found[0].startswith("deepm_abhorrent-apparition: draft.text_uk: «Палаючий» — пишіть")


@pytest.mark.parametrize("wand", ["Ця палочка", "палочкою", "палочки", "Палочка зими"])
def test_the_wand_is_palychka_everywhere(wand):
    found = one_uk(text(f"{TEXT_UK} {wand}."))
    assert len(found) == 1
    assert "— за глосарієм «Паличка»" in found[0]


#: Correct Ukrainian that no forbidden pattern may reject (the review's examples and their neighbours).
CORRECT_UKRAINIAN = (
    "з’являються",
    "з’являється",
    "являють собою",
    "являє собою",
    "цілющий",
    "колючий",
    "найкращий",
    "наносять отруту",
    "наносите олію на клинок",
    "наносить мазь",
    "існує",
    "заклинання",
    "заклинань",
    "заклинач",
    "заклять",
    "закляттям",
    "закляттях",
    "заговори",
    "заговору",
    "паличка",
    "кістка",
    "кість хітів",
    "клітинка",
    "свитка",
    "посох",
    "його",
    "хода",
    "футів",
    "отримуєте",
    "використовуючи",
    "починаючи",
    "зелень",
    "урон",
    "завдає урону",
)


@pytest.mark.parametrize("word", CORRECT_UKRAINIAN)
def test_correct_ukrainian_trips_no_forbidden_pattern(word):
    assert RULES.forbidden_hits(word) == []
    assert one_uk(text(f"{TEXT_UK} {word}.")) == []


def test_canonical_terms_trip_no_forbidden_pattern():
    terms = [term["uk"] for term in yaml.safe_load(read(TRANSLATION / "glossary.uk.yml"))["terms"]]
    assert [term for term in terms if RULES.forbidden_hits(term)] == []


def test_few_dnd_names_need_the_exemption_and_all_are_multi_word():
    # A pattern that matched many of dnd-sheet's names would be too broad: only a handful may need the exemption.
    assert 0 < len(RULES.exempt_names) < 30
    assert "бойовий заклинатель" in RULES.exempt_names
    assert all(len(name.split()) > 1 for name in RULES.exempt_names)
    assert not [name for name in RULES.exempt_names if "палочк" in name]


def test_name_overrides_match_the_pinned_names_and_trip_nothing():
    rows = name_rows()
    overrides = read_overrides()  # none since dnd-sheet 085eb33; the next one is held to the same
    for override in overrides:
        pinned = json.loads(read(TRANSLATION / override["file"]))
        pinned_rows = pinned["items"] if isinstance(pinned, dict) else pinned
        assert {"id": override["id"], "name_uk": override["dnd"]} in [
            {"id": row["id"], "name_uk": row["name_uk"]} for row in pinned_rows
        ]
        assert any(row["name_uk"] == override["uk"] for row in rows[override["file"]])
        assert RULES.forbidden_hits(override["uk"]) == []


def test_dnd_sheets_pinned_names_write_the_wand_palychka():
    """dnd-sheet 085eb33 writes «Паличка …» itself, which is why names-override.yml is empty now."""
    names = [row["name_uk"] for found in name_rows().values() for row in found]
    assert not [name for name in names if "палочк" in name.lower()]
    assert "Паличка зими" in names


def test_a_wand_dnd_sheet_has_is_named_as_dnd_sheet_names_it():
    en = item_en()
    en["source_key"] = "vom_wand-of-winter"
    en["draft"]["name_uk"] = en["draft"]["name_en"] = "Wand of Winter"
    uk = item_uk()
    uk["source_key"] = "vom_wand-of-winter"
    uk["draft"].update(name_en="Wand of Winter", name_uk="Жезл зими")
    assert problems(batch(en), batch(uk)) == [
        "vom_wand-of-winter: draft.name_uk: dnd-sheet називає «Wand of Winter» «Паличка зими» — пишіть так само"
    ]


def test_every_forbidden_pattern_compiles_and_has_a_replacement():
    data = yaml.safe_load(read(TRANSLATION / "avoid-homebrew.yml"))
    for term in data["terms"]:
        assert term["uk"].strip()
        for pattern in term["avoid"]:
            re.compile(pattern)


# --- apostrophe and length ----------------------------------------------------


@pytest.mark.parametrize("apostrophe", ["'", "ʼ"])
def test_the_apostrophe_is_typographic(apostrophe):
    found = one_uk(text(TEXT_UK.replace("обличчя", f"обличчя м{apostrophe}яке")))
    assert found == [f"deepm_abhorrent-apparition: draft.text_uk: апостроф {apostrophe} — пишіть ’"]


def test_too_short_translation_is_reported():
    found = one_uk(text("Кожна істота в межах 15 футів отримує 6d8 психічного урону на 1 хвилину."))
    assert found == ["deepm_abhorrent-apparition: draft.text_uk: довжина 24% від англійського (норма 60–180%)"]


def test_too_long_translation_is_reported():
    longer = TEXT_UK.replace("6d8", "ще раз").replace("15", "ці").replace("1 ", "").replace(".", ",")
    found = one_uk(text(TEXT_UK[:-1] + ", " + longer))
    assert found == ["deepm_abhorrent-apparition: draft.text_uk: довжина 184% від англійського (норма 60–180%)"]


LONG_EN = " ".join(f"Sentence number {n} tells the reader one more rule of this spell in detail." for n in range(10))
LONG_UK = " ".join(f"Речення номер {n} докладно розповідає читачеві ще одне правило закляття." for n in range(10))


def test_three_of_ten_sentences_dropped_are_reported():
    en, uk = spell_en(), spell_uk()
    en["draft"]["text_uk"] = LONG_EN
    uk["draft"]["text_uk"] = LONG_UK
    assert problems(batch(en), batch(uk)) == []
    en["draft"]["text_uk"] = LONG_EN.replace(" 7 ", " seven ").replace(" 8 ", " eight ").replace(" 9 ", " nine ")
    uk["draft"]["text_uk"] = LONG_UK.split(" Речення номер 7")[0]
    found = problems(batch(en), batch(uk))
    reason = "речень менше, ніж в англійському: 10 → 7 (пропущено чи додано речення?)"
    assert f"deepm_abhorrent-apparition: draft.text_uk: {reason}" in found


def test_one_merged_sentence_of_ten_is_fine():
    en, uk = spell_en(), spell_uk()
    en["draft"]["text_uk"] = LONG_EN
    uk["draft"]["text_uk"] = LONG_UK.replace("закляття. Речення номер 5", "закляття, а речення номер 5", 1)
    assert problems(batch(en), batch(uk)) == []


def test_the_length_rule_is_per_paragraph():
    en, uk = spell_en(), spell_uk()
    en["draft"]["text_uk"] = TEXT + "\n\n" + TEXT
    uk["draft"]["text_uk"] = TEXT_UK + "\n\n" + "Кожна істота отримує 6d8 урону на 1 хвилину в межах 15 футів."
    found = problems(batch(en), batch(uk))
    assert len(found) == 1
    assert found[0].startswith("deepm_abhorrent-apparition: draft.text_uk: абзац 2: довжина ")


MORE = " The details are here and there, in another book."


@pytest.mark.parametrize("abbreviation", ["див.", "Див.", "напр.", "т. д.", "т.д.", "т. ін.", "с.", "хв.", "год."])
def test_common_ukrainian_abbreviations_never_end_a_sentence(abbreviation):
    en, uk = spell_en(), spell_uk()
    en["draft"]["text_uk"] = TEXT + MORE
    uk["draft"]["text_uk"] = TEXT_UK + f" Подробиці {abbreviation} Тут і {abbreviation} Там, в іншій книжці."
    assert problems(batch(en), batch(uk)) == []


def test_a_word_that_only_looks_like_an_abbreviation_still_ends_a_sentence():
    en, uk = spell_en(), spell_uk()
    en["draft"]["text_uk"] = TEXT + MORE
    uk["draft"]["text_uk"] = TEXT_UK + " Подробиці ліс. Тут і дім. Там, в іншій книжці."
    assert problems(batch(en), batch(uk)) == [
        "deepm_abhorrent-apparition: draft.text_uk: речень більше, ніж в англійському: 3 → 5 "
        "(пропущено чи додано речення?)"
    ]


def test_short_fields_have_no_length_rule():
    assert one_uk(lambda r: r["draft"]["data"].update(duration="Миттєва дія закляття, що триває одну мить")) == []


# --- the command --------------------------------------------------------------


def write(path: Path, value: object) -> Path:
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    return path


def test_command_reads_the_english_next_to_the_file(tmp_path, capsys):
    write(tmp_path / "deepm-001.en.json", batch(spell_en()))
    uk = write(tmp_path / "deepm-001.uk.json", batch(spell_uk()))
    assert main([str(uk)]) == 0
    assert "deepm-001.uk.json: записів 1, зауважень немає" in capsys.readouterr().out


def test_command_lists_problems_and_fails(tmp_path, capsys):
    en = write(tmp_path / "english.json", batch(spell_en(), item_en()))
    uk = write(tmp_path / "deepm-001.uk.json", batch(spell_uk()))
    assert main([str(uk), "--en", str(en)]) == 1
    assert "vom_test-blade: немає запису в перекладі" in capsys.readouterr().out.splitlines()


def test_command_reports_unreadable_json(tmp_path, capsys):
    write(tmp_path / "deepm-001.en.json", batch(spell_en()))
    uk = tmp_path / "deepm-001.uk.json"
    uk.write_text("{", encoding="utf-8")
    assert main([str(uk)]) == 1
    assert "файл: невалідний JSON" in capsys.readouterr().out


def write_waivers(path: Path, *waivers: tuple[str, str]) -> Path:
    entries = [{"source_key": key, "problem": problem, "reason": "Reviewed."} for key, problem in waivers]
    path.write_text(yaml.safe_dump({"waivers": entries}, allow_unicode=True), encoding="utf-8")
    return path


def test_command_applies_the_waivers_and_prints_what_it_waived(tmp_path, capsys):
    write(tmp_path / "deepm-001.en.json", batch(spell_en()))
    uk_record = spell_uk()
    uk_record["draft"]["text_uk"] += " 7"
    uk = write(tmp_path / "deepm-001.uk.json", batch(uk_record))
    waivers = write_waivers(
        tmp_path / "check-waivers.yml", ("deepm_abhorrent-apparition", "draft.text_uk: зайве число 7")
    )
    assert main([str(uk), "--waivers", str(waivers)]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "deepm_abhorrent-apparition: draft.text_uk: зайве число 7 (виняток з check-waivers.yml)",
        "deepm-001.uk.json: записів 1, зауважень немає, винятків 1",
    ]


def test_command_still_fails_on_a_problem_no_waiver_names(tmp_path, capsys):
    write(tmp_path / "deepm-001.en.json", batch(spell_en()))
    uk_record = spell_uk()
    uk_record["draft"]["text_uk"] += " 7 8"
    uk = write(tmp_path / "deepm-001.uk.json", batch(uk_record))
    waivers = write_waivers(
        tmp_path / "check-waivers.yml", ("deepm_abhorrent-apparition", "draft.text_uk: зайве число 7")
    )
    assert main([str(uk), "--waivers", str(waivers)]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert "deepm_abhorrent-apparition: draft.text_uk: зайве число 8" in lines
    assert "deepm-001.uk.json: записів 1, зауважень 1, винятків 1" in lines


def test_command_reports_a_waiver_that_matches_nothing(tmp_path, capsys):
    """A waiver of a record the command checked that no problem matches is stale (a failure, as in the gate); one of
    a record it did not check is not its business (a run on one batch)."""
    write(tmp_path / "deepm-001.en.json", batch(spell_en()))
    uk = write(tmp_path / "deepm-001.uk.json", batch(spell_uk()))
    waivers = write_waivers(
        tmp_path / "check-waivers.yml",
        ("deepm_abhorrent-apparition", "draft.text_uk: зайве число 7"),
        ("vom_somewhere-else", "draft.text_uk: зайве число 9"),
    )
    assert main([str(uk), "--waivers", str(waivers)]) == 1
    assert capsys.readouterr().out.splitlines() == [
        "deepm-001.uk.json: записів 1, зауважень немає",
        "check-waivers.yml: виняток нічого не знаходить (приберіть його): "
        "deepm_abhorrent-apparition: draft.text_uk: зайве число 7",
    ]


def test_command_refuses_a_waivers_file_that_does_not_exist(tmp_path):
    write(tmp_path / "deepm-001.en.json", batch(spell_en()))
    uk = write(tmp_path / "deepm-001.uk.json", batch(spell_uk()))
    with pytest.raises(SystemExit) as stopped:
        main([str(uk), "--waivers", str(tmp_path / "check-waiver.yml")])
    assert stopped.value.code == 2


def test_command_refuses_a_waiver_without_its_problem(tmp_path, capsys):
    write(tmp_path / "deepm-001.en.json", batch(spell_en()))
    uk = write(tmp_path / "deepm-001.uk.json", batch(spell_uk()))
    waivers = tmp_path / "check-waivers.yml"
    waivers.write_text("waivers:\n  - source_key: deepm_abhorrent-apparition\n    reason: x\n", encoding="utf-8")
    with pytest.raises(SystemExit) as stopped:
        main([str(uk), "--waivers", str(waivers)])
    assert stopped.value.code == 2
    assert "check-waivers.yml" in capsys.readouterr().err


def test_command_reads_the_committed_waivers_by_default(capsys):
    """The command applies every committed waiver as the gate below does: the batches that hold the waived records
    pass, and each waived problem is printed as waived."""
    waivers = read_waivers()
    keys = {waiver.source_key for waiver in waivers}
    paths = [
        path
        for path in committed_translations()
        if keys & {record["source_key"] for record in json.loads(read(path))["records"]}
    ]
    assert main([str(path) for path in paths]) == 0
    out = capsys.readouterr().out.splitlines()
    for waiver in waivers:
        assert f"{waiver.source_key}: {waiver.problem} (виняток з check-waivers.yml)" in out


def test_command_needs_an_english_file(tmp_path):
    uk = write(tmp_path / "notes.json", batch(spell_uk()))
    with pytest.raises(SystemExit) as stopped:
        main([str(uk)])
    assert stopped.value.code == 2


def test_command_checks_every_path_before_reading_any(tmp_path, capsys):
    write(tmp_path / "deepm-001.en.json", batch(spell_en(), item_en()))
    first = write(tmp_path / "deepm-001.uk.json", batch(spell_uk()))
    second = write(tmp_path / "notes.json", batch(spell_uk()))
    with pytest.raises(SystemExit) as stopped:
        main([str(first), str(second)])
    assert stopped.value.code == 2
    assert "немає запису" not in capsys.readouterr().out


# --- wave 2: species and subclasses -------------------------------------------


def species_en(key: str = "toh_alseid", name: str = "Alseid") -> dict:
    return {
        "source_key": key,
        "kind": "species",
        "draft": {
            "name_uk": name,
            "name_en": name,
            "text_uk": (
                "Alseid are fast.\n\n**Ability Score Increase.** Your Dexterity score increases by 2.\n\n"
                "**Speed.** Your base walking speed is 40 feet.\n\n"
                "**Darkvision.** You can see in dim light within 60 feet of you."
            ),
            "data": {
                "ability_increases": {
                    "strength": 0,
                    "dexterity": 2,
                    "constitution": 0,
                    "intelligence": 0,
                    "wisdom": 0,
                    "charisma": 0,
                },
                "size": "medium",
                "speed": 40,
                "subrace_of": None,
            },
            "mechanics": {"size": ["medium"], "speed": 40, "ability_fixed": {"dex": 2}, "darkvision": 60},
            "features": [
                {
                    "name": "Light Hooves",
                    "level": 1,
                    "text_uk": "Once you use this trait, you can't use it again until you finish a long rest.",
                    "uses": {"count": 1, "per": "long"},
                }
            ],
        },
        "source": {**SOURCE, "document_key": "toh", "url": f"https://open5e.com/species/{key}"},
    }


def species_uk(key: str = "toh_alseid", name: str = "Алсейд", name_en: str = "Alseid") -> dict:
    record = species_en(key, name_en)
    record["draft"]["name_uk"] = name
    record["draft"]["text_uk"] = (
        "Алсейди швидкі.\n\n**Збільшення характеристик.** Ваша Спритність збільшується на 2.\n\n"
        "**Швидкість.** Ваша базова швидкість ходьби — 40 футів.\n\n"
        "**Темний зір.** Ви бачите в тьмяному світлі в межах 60 футів від себе."
    )
    record["draft"]["features"][0].update(
        name="Легкі копита",
        text_uk="Використавши цю рису, ви не можете використати її знову, доки не завершите тривалий відпочинок.",
    )
    return record


def test_a_good_species_translation_passes():
    assert problems(batch(species_en()), batch(species_uk())) == []


def test_feature_names_and_texts_are_translated_their_level_and_uses_kept():
    uk = species_uk()
    feature = uk["draft"]["features"][0]
    feature.update(name="Light Hooves", text_uk="")
    feature["uses"] = {"count": 1, "per": "short"}
    found = problems(batch(species_en()), batch(uk))
    assert "toh_alseid: змінено draft.features.0.uses.per (було «long»)" in found
    assert "toh_alseid: draft.features.0.text_uk: порожній текст" in found
    assert "toh_alseid: draft.features.0.name: латиницею «Light», «Hooves»" in found


def test_a_dropped_feature_is_reported():
    uk = species_uk()
    uk["draft"]["features"] = []
    assert problems(batch(species_en()), batch(uk)) == ["toh_alseid: змінено draft.features: вмінь було 1, стало 0"]


EARS = {"name": "Keen Ears", "level": 1, "text_uk": "You can hear a whisper within 30 feet of you.", "uses": None}
EARS_UK = {**EARS, "name": "Чуткі вуха", "text_uk": "Ви чуєте шепіт у межах 30 футів від себе."}
LEAP = {"name": "Leap", "level": 1, "text_uk": "Your long jump is up to 10 feet, with or without a run.", "uses": None}
LEAP_UK = {**LEAP, "name": "Стрибок", "text_uk": "Ваш стрибок у довжину — до 10 футів, з розбігом чи без."}


def two_level_one(en_features: list[dict], uk_features: list[dict]) -> list[str]:
    """The problems of a species with the given features (after its own Light Hooves) in English and Ukrainian."""
    en, uk = species_en(), species_uk()
    en["draft"]["features"] += copy.deepcopy(en_features)
    uk["draft"]["features"] += copy.deepcopy(uk_features)
    return problems(batch(en), batch(uk))


def test_same_level_features_keep_the_english_order():
    """M6: the effects overlay addresses a feature by index and level; a translation that swapped two features of
    one level would get the other's effects. Their numbers, dice, links and Markdown tell them apart."""
    assert two_level_one([EARS, LEAP], [EARS_UK, LEAP_UK]) == []

    found = two_level_one([EARS, LEAP], [LEAP_UK, EARS_UK])

    order = "порядок вмінь рівня 1 змінено: тут переклад «{}» (вміння {}), а не «{}» — тримайте порядок англійського"
    assert f"toh_alseid: draft.features.1: {order.format('Leap', 2, 'Keen Ears')}" in found
    assert f"toh_alseid: draft.features.2: {order.format('Keen Ears', 1, 'Leap')}" in found


def test_same_level_features_with_nothing_to_tell_them_apart_are_taken_in_order():
    """With no number, die, link or Markdown of their own the order is the contract: nothing to compare."""
    ears = {**EARS, "text_uk": "You can hear a whisper far away."}
    ears_uk = {**EARS_UK, "text_uk": "Ви чуєте шепіт здалеку."}
    leap = {**LEAP, "text_uk": "Your long jump is longer, with or without a run."}
    leap_uk = {**LEAP_UK, "text_uk": "Ваш стрибок у довжину довший, з розбігом чи без."}
    assert two_level_one([ears, leap], [leap_uk, ears_uk]) == []


def test_a_feature_level_or_count_per_level_differing_from_the_english_is_refused():
    """The levels by index are the English ones: one moved to another level is a changed level."""
    moved = {**LEAP_UK, "level": 3}
    assert two_level_one([EARS, LEAP], [EARS_UK, moved]) == ["toh_alseid: змінено draft.features.2.level (було «1»)"]


def test_a_species_name_dnd_shows_is_a_name_clash():
    found = problems(batch(species_en()), batch(species_uk(name="Мінотавр")))
    assert found == ["toh_alseid: draft.name_uk: name-clash: «Мінотавр» — так називається вид у dnd-sheet"]


def background_en(key: str, name: str) -> dict:
    mechanics = {
        "name_en": name,
        "source_id": "a5e-ag",
        "edition": "classic",
        "skill_proficiencies": ["religion"],
        "skill_any": 0,
        "tool_proficiencies": [],
        "tools_any": 0,
        "languages": [],
        "languages_any_standard": 1,
        "feature": None,
        "starting_equipment": [{"_": [{"item": "common clothes", "quantity": 1}]}],
    }
    draft = {"name_uk": name, "name_en": name, "text_uk": "You served a temple.", "data": {"feature": None}}
    return {
        "source_key": key,
        "kind": "background",
        "draft": {**draft, "mechanics": mechanics, "features": []},
        "source": {**SOURCE, "document_key": "a5e-ag", "url": f"https://open5e.com/backgrounds/{key}"},
    }


def background_uk(key: str, name: str, name_uk: str) -> dict:
    record = background_en(key, name)
    record["draft"].update(name_uk=name_uk, text_uk="Ви служили в храмі.")
    return record


def test_a_background_named_as_dnds_other_background_is_a_name_clash():
    en, uk = (
        background_en("a5e-ag_monks-aide", "Monk's Aide"),
        background_uk("a5e-ag_monks-aide", "Monk's Aide", "Послушник"),
    )
    assert [line for line in problems(batch(en), batch(uk)) if "name-clash" in line] == [
        "a5e-ag_monks-aide: draft.name_uk: name-clash: «Послушник» — так називається передісторія у dnd-sheet"
    ]


def test_an_a5e_background_under_dnds_name_with_the_a5e_mark_checks_clean():
    en = background_en("a5e-ag_acolyte", "Acolyte (A5E)")
    uk = background_uk("a5e-ag_acolyte", "Acolyte (A5E)", "Послушник (A5E)")
    assert problems(batch(en), batch(uk)) == []


def test_an_a5e_background_under_dnds_name_without_the_a5e_mark_is_refused():
    en = background_en("a5e-ag_acolyte", "Acolyte (A5E)")
    uk = background_uk("a5e-ag_acolyte", "Acolyte (A5E)", "Служитель храму")
    assert problems(batch(en), batch(uk)) == [
        "a5e-ag_acolyte: draft.name_uk: англійська назва закінчується « (A5E)» — українська теж має: «… (A5E)»"
    ]


def test_an_a5e_mark_allows_no_other_parentheses():
    en = background_en("a5e-ag_acolyte", "Acolyte (A5E)")
    uk = background_uk("a5e-ag_acolyte", "Acolyte (A5E)", "Послушник (храму) (A5E)")
    assert problems(batch(en), batch(uk)) == [
        "a5e-ag_acolyte: draft.name_uk: без дужок — англійську назву сайт додає сам"
    ]


def test_the_a5e_mark_only_where_the_english_has_it():
    en = background_en("a5e-ag_artisan", "Artisan")
    uk = background_uk("a5e-ag_artisan", "Artisan", "Ремісник (A5E)")
    assert "a5e-ag_artisan: draft.name_uk: без дужок — англійську назву сайт додає сам" in problems(
        batch(en), batch(uk)
    )


def test_a_name_clash_ignores_case_apostrophes_and_spaces():
    found = problems(batch(species_en()), batch(species_uk(name="мінотавр ")))
    assert any("name-clash" in line for line in found)


def test_a_name_another_batch_of_the_kind_has_is_a_name_clash():
    taken = {normalise_name("Алсейд"): "toh-002.uk.json, toh_other"}
    found = [problem.line() for problem in check_batch(batch(species_en()), batch(species_uk()), RULES, taken)]
    assert found == ["toh_alseid: draft.name_uk: name-clash: «Алсейд» уже має toh-002.uk.json, toh_other"]


def test_two_records_of_one_batch_with_one_name_clash():
    other_en, other_uk = species_en("toh_other", "Other"), species_uk("toh_other", "Алсейд", "Other")
    found = problems(batch(species_en(), other_en), batch(species_uk(), other_uk))
    assert found == ["toh_other: draft.name_uk: name-clash: «Алсейд» уже має toh_alseid"]


def test_two_spells_of_one_batch_with_one_name_clash():
    other_en, other_uk = spell_en("deepm_other", "Other"), spell_uk("deepm_other", "Жахлива примара", "Other")
    found = problems(batch(spell_en(), other_en), batch(spell_uk(), other_uk))
    assert [line for line in found if "name-clash" in line] == [
        "deepm_other: draft.name_uk: name-clash: «Жахлива примара» уже має " + spell_en()["source_key"]
    ]


def test_a_spell_item_or_feat_named_as_another_dnd_entry_is_a_name_clash():
    en, uk = spell_en("deepm_other", "Other"), spell_uk("deepm_other", "Вогняна куля", "Other")
    assert problems(batch(en), batch(uk)) == [
        "deepm_other: draft.name_uk: name-clash: «Вогняна куля» — так називається закляття у dnd-sheet"
    ]


def test_every_mechanics_number_is_in_the_english_text():
    en, uk = species_en(), species_uk()
    for record in (en, uk):
        record["draft"]["mechanics"].update(speed=45, ability_fixed={"dex": 2, "wis": 1})
    found = problems(batch(en), batch(uk))
    assert found == [
        "toh_alseid: mechanics.speed: числа 45 немає в англійському тексті",
        "toh_alseid: mechanics.ability_fixed.wis: числа 1 немає в англійському тексті",
    ]


def test_a_feature_text_counts_as_english_text_for_mechanics():
    en, uk = species_en(), species_uk()
    for record in (en, uk):
        record["draft"]["mechanics"]["ability_choice"] = {"count": 1, "amount": 1, "from": ["wis", "cha"]}
    en["draft"]["features"][0]["text_uk"] += " It costs 1 action."
    uk["draft"]["features"][0]["text_uk"] += " Це коштує 1 дію."
    assert problems(batch(en), batch(uk)) == []


def test_command_compares_names_with_the_other_batches_of_the_kind(tmp_path, capsys):
    write(tmp_path / "toh-001.en.json", batch(species_en()))
    first = write(tmp_path / "toh-001.uk.json", batch(species_uk()))
    write(tmp_path / "toh-002.en.json", batch(species_en("toh_other", "Other")))
    write(tmp_path / "toh-002.uk.json", batch(species_uk("toh_other", "Алсейд", "Other")))
    assert main([str(first)]) == 1
    assert "toh_alseid: draft.name_uk: name-clash: «Алсейд» уже має toh-002.uk.json, toh_other" in (
        capsys.readouterr().out.splitlines()
    )


# --- wave 3: backgrounds ---------------------------------------------------------------------------------------------

BACKGROUNDS_RAW = {
    record["key"]: record
    for record in json.loads((Path(__file__).parent / "fixtures" / "open5e_backgrounds.json").read_text("utf-8"))
}


def mapped_background(key: str, desc: str, keep: set[str], feature_desc: str, suffix: str = "") -> dict:
    """The mapper's batch record of a fixture background, shortened for a hand translation: its `desc`, the benefits
    of the `keep` types, the feature's text."""
    raw = copy.deepcopy(BACKGROUNDS_RAW[key])
    raw["desc"] = desc
    raw["benefits"] = [item for item in raw["benefits"] if item["type"] in keep]
    for item in raw["benefits"]:
        if item["type"] == "feature":
            item["desc"] = feature_desc
    draft = map_background(raw, raw["document"]["key"])
    url = f"https://open5e.com/backgrounds/{key}"
    return {
        "source_key": key,
        "kind": "background",
        "draft": renamed(draft, suffix) if suffix else draft,
        "source": {**SOURCE, "document_key": raw["document"]["key"], "url": url},
    }


#: Special equipment, money, an a/b pick, a feature, «Choice by the book».
MYSTERIOUS = mapped_background(
    "toh_mysterious-origins",
    "Your origins are a mystery even to you. You might recall fragments of your previous life.",
    {"equipment", "language", "skill_proficiency", "tool_proficiency", "feature"},
    "Even though you can't recall them, someone from your past will recognize you and offer to aid you—or to impede "
    "you.",
)
#: A kind of equipment with an exception, A5E's increase, the « (A5E)» mark.
FOLK_HERO = mapped_background(
    "a5e-ag_folk-hero",
    "",
    {"ability_score", "equipment", "feature", "skill_proficiency", "tool_proficiency"},
    "Unless you conceal your identity, you're universally recognized and admired near the site of your exploits.",
    suffix=A5E_RENAMED_SUFFIX,
)


def translated(record: dict, name_uk: str, text_uk: str, feature: str | None, equipment: dict[str, str]) -> dict:
    """`record` translated: its name, text and feature name (data and mechanics), and the `text_uk` of its equipment
    by path (`0._.0`)."""
    uk = copy.deepcopy(record)
    draft = uk["draft"]
    draft.update(name_uk=name_uk, text_uk=text_uk)
    draft["data"]["feature"] = draft["mechanics"]["feature"] = feature
    for where, text in equipment.items():
        group, option, index = where.split(".")
        draft["mechanics"]["starting_equipment"][int(group)][option][int(index)]["text_uk"] = text
    return uk


def mysterious_uk() -> dict:
    return translated(
        MYSTERIOUS,
        "Таємниче походження",
        "Ваше походження — загадка навіть для вас. Ви можете пам’ятати уривки свого минулого життя.\n\n"
        "**Спорядження:** Таємнича дрібничка з вашого минулого життя, набір ремісничих інструментів або музичний "
        "інструмент (на ваш вибір), комплект звичайного одягу й поясний гаманець, у якому 5 зм\n\n"
        "**Мови:** Одна на ваш вибір\n\n"
        "**Володіння навичками:** Обман, Виживання\n\n"
        "**Володіння інструментами:** Один вид ремісничих інструментів або один вид музичних інструментів\n\n"
        "**Несподіване знайомство:** Хоч ви цього й не пам’ятаєте, хтось із вашого минулого впізнає вас і "
        "запропонує допомогу — або стане на заваді.\n\n"
        "**Вибір за книгою:** один інструмент із ремісничих або музичних інструментів.",
        "Несподіване знайомство",
        {"0._.0": "таємнича дрібничка з вашого минулого життя"},
    )


def folk_hero_uk() -> dict:
    return translated(
        FOLK_HERO,
        "Народний герой (A5E)",
        "**Збільшення характеристик:** +1 до Статури й ще однієї характеристики.\n\n"
        "**Спорядження:** Будь-які ремісничі інструменти, крім алхімічних припасів, звичайний одяг.\n\n"
        "**Місцева слава:** Якщо ви не приховуєте, хто ви, вас упізнають і шанують усюди поблизу місць ваших "
        "звершень.\n\n"
        "**Володіння навичками:** Виживання, а також Поводження з тваринами або Природа.\n\n"
        "**Володіння інструментами:** Один вид ремісничих інструментів, один транспорт.\n\n"
        "**Вибір за книгою:** одна навичка з Поводження з тваринами або Природи; один інструмент із ремісничих "
        "інструментів; один інструмент із транспорту; +1 до Статури й +1 до ще однієї характеристики.",
        "Місцева слава",
        {"0._.0": "будь-які ремісничі інструменти, крім алхімічних припасів"},
    )


def background_problems(uk: dict, en: dict = MYSTERIOUS) -> list[str]:
    return problems(batch(en), batch(uk))


def test_a_background_batch_translated_by_hand_checks_clean():
    assert problems(batch(MYSTERIOUS, FOLK_HERO), batch(mysterious_uk(), folk_hero_uk())) == []


def test_the_english_batch_holds_english_in_the_equipments_text_uk():
    equipment = MYSTERIOUS["draft"]["mechanics"]["starting_equipment"]
    assert equipment[0]["_"][0] == {
        "special": "mysterious trinket from your past life",
        "text_uk": "mysterious trinket from your past life",
        "quantity": 1,
    }
    assert FOLK_HERO["draft"]["mechanics"]["starting_equipment"][0]["_"][0]["except"] == ["alchemist's supplies"]


@pytest.mark.parametrize(
    ("record", "uk", "path"),
    [
        (MYSTERIOUS, mysterious_uk, "0._.0"),
        (FOLK_HERO, folk_hero_uk, "0._.0"),
    ],
)
def test_an_equipment_text_uk_left_in_english_is_not_translated(record, uk, path):
    untranslated = uk()
    group, option, index = path.split(".")
    entry = untranslated["draft"]["mechanics"]["starting_equipment"][int(group)][option][int(index)]
    entry["text_uk"] = record["draft"]["mechanics"]["starting_equipment"][int(group)][option][int(index)]["text_uk"]

    assert background_problems(untranslated, record) == [
        f"{record['source_key']}: draft.mechanics.starting_equipment.{path}.text_uk: не перекладено"
    ]


def test_an_equipment_text_uk_without_cyrillic_is_not_translated():
    uk = mysterious_uk()
    uk["draft"]["mechanics"]["starting_equipment"][0]["_"][0]["text_uk"] = "Trinket"
    assert background_problems(uk) == [
        "toh_mysterious-origins: draft.mechanics.starting_equipment.0._.0.text_uk: не перекладено"
    ]


def _equipment(uk: dict) -> list:
    return uk["draft"]["mechanics"]["starting_equipment"]


@pytest.mark.parametrize(
    ("change", "line"),
    [
        (
            lambda eq: eq[0]["_"][1].update(item="fine clothes"),
            "змінено draft.mechanics.starting_equipment.0._.1.item (було «common clothes»)",
        ),
        (
            lambda eq: eq[0]["_"][0].update(special="дрібничка"),
            "змінено draft.mechanics.starting_equipment.0._.0.special (було «mysterious trinket from your past life»)",
        ),
        (
            lambda eq: eq[0]["_"][1].update(quantity=2),
            "змінено draft.mechanics.starting_equipment.0._.1.quantity (було «1»)",
        ),
        (
            lambda eq: eq[0]["_"][3].update(money={"gp": 50}),
            "змінено draft.mechanics.starting_equipment.0._.3.money.gp (було «5»)",
        ),
        (
            lambda eq: eq[1].update(c=eq[1].pop("b")),
            "немає поля draft.mechanics.starting_equipment.1.b",
        ),
        (
            lambda eq: eq[1]["a"][0].update(equipment_type="setGaming"),
            "змінено draft.mechanics.starting_equipment.1.a.0.equipment_type (було «toolArtisan»)",
        ),
        (
            lambda eq: eq[0]["_"][0].pop("text_uk"),
            "немає поля draft.mechanics.starting_equipment.0._.0.text_uk",
        ),
        (
            lambda eq: eq[0]["_"][1].update(text_uk="звичайний одяг"),
            "зайве поле draft.mechanics.starting_equipment.0._.1.text_uk",
        ),
        (
            lambda eq: eq[0]["_"].pop(2),
            "змінено draft.mechanics.starting_equipment.0._",
        ),
        (
            lambda eq: eq.pop(1),
            "змінено draft.mechanics.starting_equipment",
        ),
    ],
)
def test_everything_else_of_the_equipment_stays_as_in_the_english(change, line):
    uk = mysterious_uk()
    change(_equipment(uk))
    found = background_problems(uk)
    assert any(problem.startswith(f"toh_mysterious-origins: {line}") for problem in found), found


def test_an_exception_stays_as_in_the_english():
    uk = folk_hero_uk()
    _equipment(uk)[0]["_"][0]["except"] = ["herbalism kit"]
    assert background_problems(uk, FOLK_HERO) == [
        "a5e-ag_folk-hero: змінено draft.mechanics.starting_equipment.0._.0.except.0 (було «alchemist's supplies»)"
    ]


def test_an_equipment_text_uk_keeps_the_english_numbers():
    en = copy.deepcopy(MYSTERIOUS)
    _equipment(en)[0]["_"][0].update(special="2 pieces of chalk", text_uk="2 pieces of chalk")
    uk = mysterious_uk()
    _equipment(uk)[0]["_"][0].update(special="2 pieces of chalk", text_uk="шматки крейди")
    assert background_problems(uk, en) == [
        "toh_mysterious-origins: draft.mechanics.starting_equipment.0._.0.text_uk: загублено число 2"
    ]


def test_the_feature_name_is_translated_alike_in_data_and_mechanics():
    uk = mysterious_uk()
    uk["draft"]["mechanics"]["feature"] = "Несподівана зустріч"
    assert background_problems(uk) == [
        "toh_mysterious-origins: draft.mechanics.feature: має збігатися з draft.data.feature "
        "(«Несподіване знайомство»)"
    ]


def test_a_feature_name_left_in_english_is_not_translated():
    uk = mysterious_uk()
    uk["draft"]["data"]["feature"] = uk["draft"]["mechanics"]["feature"] = "Unexpected Acquaintance"
    uk["draft"]["text_uk"] = uk["draft"]["text_uk"].replace("Несподіване знайомство", "Unexpected Acquaintance")
    found = background_problems(uk)
    assert "toh_mysterious-origins: draft.data.feature: не перекладено" in found
    assert "toh_mysterious-origins: draft.mechanics.feature: не перекладено" in found


def test_the_feature_name_heads_its_paragraph_in_the_ukrainian_text():
    uk = mysterious_uk()
    uk["draft"]["data"]["feature"] = uk["draft"]["mechanics"]["feature"] = "Несподівана зустріч"
    assert background_problems(uk) == [
        "toh_mysterious-origins: draft.text_uk: немає заголовка «**Несподівана зустріч:**» — назва особливості з "
        "draft.data.feature"
    ]


def test_a_null_feature_stays_null():
    en = copy.deepcopy(MYSTERIOUS)
    en["draft"]["data"]["feature"] = en["draft"]["mechanics"]["feature"] = None
    found = background_problems(mysterious_uk(), en)
    assert "toh_mysterious-origins: draft.data.feature: в англійському null, у перекладі теж має бути null" in found


def test_choice_by_the_book_is_translated_with_its_heading():
    uk = mysterious_uk()
    uk["draft"]["text_uk"] = uk["draft"]["text_uk"].replace("**Вибір за книгою:**", "**Choice by the book:**")
    assert (
        "toh_mysterious-origins: draft.text_uk: «**Choice by the book:**» — пишіть «**Вибір за книгою:**»"
        in background_problems(uk)
    )


def test_a_dropped_choice_by_the_book_line_is_refused():
    uk = mysterious_uk()
    uk["draft"]["text_uk"] = uk["draft"]["text_uk"].rsplit("\n\n", 1)[0]
    assert (
        "toh_mysterious-origins: draft.text_uk: немає рядка «**Вибір за книгою:** …»: в англійському він є"
        in background_problems(uk)
    )


def test_a_choice_by_the_book_line_the_english_has_not_is_refused():
    en, uk = (
        background_en("a5e-ag_acolyte", "Acolyte (A5E)"),
        background_uk("a5e-ag_acolyte", "Acolyte (A5E)", "Послушник (A5E)"),
    )
    uk["draft"]["text_uk"] += "\n\n**Вибір за книгою:** одна навичка."
    assert "a5e-ag_acolyte: draft.text_uk: зайвий рядок «**Вибір за книгою:**»: в англійському його немає" in problems(
        batch(en), batch(uk)
    )


# --- own languages (dnd 528a87b): `languages_custom[].name_uk`, `languages_custom_any[].text_uk` -----------------


def with_own_languages(record: dict, names_uk: tuple[str, str], hint_uk: str) -> dict:
    """`record` with an own language and a hinted pick in its mechanics, their Ukrainian texts as given (the English
    batch has the English there, for the translation to replace)."""
    changed = copy.deepcopy(record)
    mechanics = changed["draft"]["mechanics"]
    mechanics["languages_custom"] = [
        {"name_en": "Machine Speech", "name_uk": names_uk[0]},
        {"name_en": "Void Speech", "name_uk": names_uk[1]},
    ]
    mechanics["languages_custom_any"] = [{"count": 2, "text_uk": hint_uk, "text_en": "2 dead languages"}]
    return changed


def own_languages_en() -> dict:
    return with_own_languages(MYSTERIOUS, ("Machine Speech", "Void Speech"), "2 dead languages")


def own_languages_uk() -> dict:
    return with_own_languages(mysterious_uk(), ("машинна мова", "мова Порожнечі"), "2 мертві мови")


def test_own_languages_translated_check_clean():
    assert background_problems(own_languages_uk(), own_languages_en()) == []


@pytest.mark.parametrize(
    ("change", "path"),
    [
        (lambda m: m["languages_custom"][0].update(name_uk="Machine Speech"), "languages_custom.0.name_uk"),
        (lambda m: m["languages_custom"][1].update(name_uk="Voidspeak"), "languages_custom.1.name_uk"),
        (lambda m: m["languages_custom_any"][0].update(text_uk="2 dead languages"), "languages_custom_any.0.text_uk"),
    ],
)
def test_an_own_language_left_in_english_is_not_translated(change, path):
    uk = own_languages_uk()
    change(uk["draft"]["mechanics"])
    assert background_problems(uk, own_languages_en()) == [
        f"toh_mysterious-origins: draft.mechanics.{path}: не перекладено"
    ]


def test_a_hinted_pick_keeps_the_english_numbers():
    uk = own_languages_uk()
    uk["draft"]["mechanics"]["languages_custom_any"][0]["text_uk"] = "мертві мови"
    assert background_problems(uk, own_languages_en()) == [
        "toh_mysterious-origins: draft.mechanics.languages_custom_any.0.text_uk: загублено число 2"
    ]


@pytest.mark.parametrize(
    ("change", "line"),
    [
        (
            lambda m: m["languages_custom"][0].update(name_en="Machine Tongue"),
            "змінено draft.mechanics.languages_custom.0.name_en (було «Machine Speech»)",
        ),
        (
            lambda m: m["languages_custom_any"][0].update(count=3),
            "змінено draft.mechanics.languages_custom_any.0.count (було «2»)",
        ),
        (
            lambda m: m["languages_custom_any"][0].update(text_en="dead languages"),
            "змінено draft.mechanics.languages_custom_any.0.text_en (було «2 dead languages»)",
        ),
        (
            lambda m: m["languages_custom_any"][0].pop("text_en"),
            "немає поля draft.mechanics.languages_custom_any.0.text_en",
        ),
    ],
)
def test_everything_else_of_the_own_languages_stays_as_in_the_english(change, line):
    uk = own_languages_uk()
    change(uk["draft"]["mechanics"])
    assert background_problems(uk, own_languages_en()) == [f"toh_mysterious-origins: {line}"]


def test_an_own_language_added_or_dropped_is_a_change():
    uk = own_languages_uk()
    uk["draft"]["mechanics"]["languages_custom"].pop()
    [line] = background_problems(uk, own_languages_en())
    assert line.startswith("toh_mysterious-origins: змінено draft.mechanics.languages_custom (було ")


# --- pinned dnd-sheet files ---------------------------------------------------


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_source_names_the_commit_and_every_pinned_file():
    commit, files = read_source()
    assert re.fullmatch(r"[0-9a-f]{40}", commit)
    pinned = sorted(
        str(path.relative_to(TRANSLATION)).replace("\\", "/")
        for path in TRANSLATION.rglob("*")
        if path.is_file() and path.parent != TRANSLATION / "licenses"
    )
    ours = {
        "SOURCE",
        "avoid-homebrew.yml",
        "names-override.yml",
        "BRIEF.md",
        "BRIEF-wave2.md",
        "BRIEF-wave3.md",
        "BRIEF-effects.md",
        "terms-homebrew.yml",
        "terms-report-notes.md",
    }
    assert sorted(files) == [path for path in pinned if path not in ours]
    assert {"translation-rules.md", "glossary.uk.yml", "names/spells.json"} <= set(files)


@pytest.mark.skipif(not (DND_SHEET / ".git").exists(), reason="the dnd-sheet checkout is not next to this repo")
def test_pinned_files_equal_dnd_sheet_at_the_source_commit():
    commit, files = read_source()
    for here, there in files.items():
        original = subprocess.run(
            ["git", "-C", str(DND_SHEET), "show", f"{commit}:{there}"], check=True, capture_output=True
        ).stdout
        assert (TRANSLATION / here).read_bytes() == original, here


# --- licenses -----------------------------------------------------------------

LICENSES = TRANSLATION / "licenses"
HEADINGS = {"OGL-1.0a": "## OGL Section 15", "CC-BY-4.0": "## Атрибуція (CC-BY-4.0)"}


def test_every_document_taken_has_its_license_file_and_none_left_out_has():
    # PARSED_DOCUMENTS: documents taken from elsewhere than Open5e (a5e-tt, A5E's magic items, since 2026-12-04)
    taken = [*INCLUDED, *PARSED_DOCUMENTS]
    assert sorted(path.stem for path in LICENSES.glob("*.md")) == sorted([*taken, "OGL-1.0a"])
    assert not set(NO_NOTICE) & set(taken)
    assert not set(INCLUDED) & set(PARSED_DOCUMENTS)
    assert "END OF LICENSE" in read(LICENSES / "OGL-1.0a.md")


def test_ogl_section_15_quotes_every_ogl_documents_notice():
    ogl = read(LICENSES / "OGL-1.0a.md")
    section_15 = ogl[ogl.index("15. COPYRIGHT NOTICE") : ogl.index("END OF LICENSE")]
    ogl_documents = [key for key in INCLUDED if HEADINGS["OGL-1.0a"] in read(LICENSES / f"{key}.md")]
    # deepmx, wz and kp since the owner's decision of 2026-12-04: their notice «© Open Design LLC», as Open5e gives it
    assert sorted(ogl_documents) == ["deepm", "deepmx", "kp", "open5e", "tdcs", "toh", "vom", "wz"]
    for key in ogl_documents:
        notice = read(LICENSES / f"{key}.md").split(HEADINGS["OGL-1.0a"] + "\n\n", 1)[1].split("\n", 1)[0]
        assert notice.strip(), key
        assert notice in section_15, key


def test_every_batch_record_matches_its_documents_license_file():
    for path in sorted((REPO / "content" / "open5e").glob("*/*.en.json")):
        if path.parent.name.startswith("_"):
            continue
        for record in json.loads(read(path))["records"]:
            source = record["source"]
            assert source["document_key"] in (*INCLUDED, *PARSED_DOCUMENTS), record["source_key"]
            notice = read(LICENSES / f"{source['document_key']}.md")
            assert HEADINGS[source["license"]] in notice, record["source_key"]
            # no authors on the card where Open5e names none (deepmx, kp): the file says so (2026-12-04)
            authors = f"{source['authors']}\n" if source["authors"] else "Open5e не називає авторів"
            assert f"- Автори: {authors}" in notice, record["source_key"]


def test_an_untranslated_text_names_a_few_latin_words_only():
    found = one_uk(text(TEXT))
    latin = [line for line in found if "латиницею" in line]
    assert latin == [
        "deepm_abhorrent-apparition: draft.text_uk: латиницею «You», «imbue», «a», «terrifying», «visage», «onto», "
        "«gourd», «and», «toss», «it» і ще 28"
    ]


# --- the brief ----------------------------------------------------------------


def brief_examples() -> list[tuple[str, dict, dict]]:
    """The brief's worked examples: (source_key, English draft, Ukrainian draft) as its JSON blocks give them."""
    brief = read(TRANSLATION / "BRIEF.md")
    brief = brief[brief.index("## Приклади") : brief.index("## Перевірка")]
    examples = []
    for section in re.split(r"^### ", brief, flags=re.M)[1:]:
        key = re.search(r"\(`([^`]+)`", section).group(1)
        blocks = [json.loads("{" + block + "}") for block in re.findall(r"```json\n(.*?)\n```", section, re.S)]
        examples.append((key, *blocks))
    return examples


def test_the_brief_examples_pass_the_check():
    examples = brief_examples()
    assert [key for key, *_ in examples] == ["deepm_boiling-oil", "vom_blackguards-handaxe", "toh_harrier"]
    by_key = {
        record["source_key"]: record
        for path in (REPO / "content" / "open5e").glob("*/*.en.json")
        for record in json.loads(read(path))["records"]
    }
    for key, english, ukrainian in examples:
        record = by_key[key]
        assert {name: record["draft"][name] for name in english} == english, key
        translated = copy.deepcopy(record)
        translated["draft"].update(ukrainian)
        assert problems(batch(record), batch(translated)) == [], key


# --- the gate on committed translations -----------------------------------------------------------------------------

CONTENT = REPO / "content" / "open5e"


def committed_translations() -> list[Path]:
    """Every committed `*.uk.json` the import would take (not under a `_` directory such as `_excluded`)."""
    return sorted(
        path
        for path in CONTENT.rglob("*.uk.json")
        if not any(part.startswith("_") for part in path.relative_to(CONTENT).parts)
    )


def waiver_entries() -> list[dict[str, str]]:
    """The waivers file as written (the checker reads it with `read_waivers`)."""
    return list(yaml.safe_load(read(CONTENT / "check-waivers.yml"))["waivers"] or [])


def test_the_waivers_file_is_well_formed():
    for waiver in waiver_entries():
        assert set(waiver) == {"source_key", "problem", "reason"}, waiver
        assert all(isinstance(value, str) and value.strip() for value in waiver.values()), waiver


def test_every_committed_translation_passes_the_check():
    """The gate: the import does not run the checker (it is not in the image), so what is merged must be clean, with
    every exception reviewed in content/open5e/check-waivers.yml, matched as the command matches them
    (`read_waivers`, `split_waived`). Vacuous until the first translated batch."""
    waivers = read_waivers()
    used = set()
    failures: list[str] = []
    for path in committed_translations():
        english = english_path(path)
        if english is None or not english.is_file():
            failures.append(f"{path.relative_to(REPO)}: no English batch beside it")
            continue
        uk = json.loads(read(path))
        kept, waived = split_waived(check_batch(json.loads(read(english)), uk, RULES), waivers)
        failures += [f"{path.relative_to(REPO)}: {problem.line()}" for problem in kept]
        used |= {waiver for waiver in waivers for problem in waived if waiver.waives(problem)}
        for record in uk.get("records", []):
            source = record.get("source") or {}
            key = source.get("document_key")
            heading = HEADINGS.get(source.get("license"))
            if (
                key not in (*INCLUDED, *PARSED_DOCUMENTS)
                or heading is None
                or heading not in read(LICENSES / f"{key}.md")
            ):
                failures.append(f"{path.relative_to(REPO)}: {record.get('source_key')}: no license text for {key}")
    assert failures == []
    assert [waiver for waiver in waivers if waiver not in used] == [], "waivers no batch needs any more"


def test_the_gate_takes_translations_only():
    assert all(path.name.endswith(".uk.json") for path in committed_translations())
    assert not [path for path in committed_translations() if "_excluded" in path.parts]
