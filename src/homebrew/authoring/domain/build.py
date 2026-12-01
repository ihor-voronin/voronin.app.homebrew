"""Builders: a draft becomes the two records dnd-sheet reads, the compendium entry and (for class, species,
background) the mechanics record. The shape is dnd-sheet's `contract/`; `FormatContract` checks the result."""

import copy
import functools
import json
import re
from importlib import resources

from homebrew.authoring.domain.completeness import completeness_problems
from homebrew.authoring.domain.contract import FormatContract, Problem
from homebrew.authoring.domain.draft import Draft, Feature, is_int

CATEGORIES = ("class", "subclass", "species", "background", "feat", "optionalfeature", "spell", "item")
MECHANICS_CATEGORIES = ("class", "species", "background")
FEATURE_CATEGORIES = ("class", "subclass", "species")
#: The record format this builder writes for the feature categories (`data.homebrew.format`): every feature with its
#: text, uses scaled or counted (`compendium-format.json` → `homebrew.data_extra`). The other categories have no
#: `data.homebrew` and build as before.
FORMAT = 2
CASTER_PROGRESSIONS = ("none", "full", "1/2", "1/3", "pact")

SOURCE_ID = "homebrew"
SITE = "https://homebrew.voronin.app"
#: An entry id: `hb-` and 10 characters of the base32 alphabet (50 bits).
ENTRY_ID_PATTERN = r"hb-[a-z2-7]{10}"
ENTRY_ID = re.compile(ENTRY_ID_PATTERN)
#: The constant fields of every mechanics record we build.
MECHANICS_CONSTANTS = {"source_id": SOURCE_ID, "edition": "classic", "srd": False, "basic_rules": False}


def build_records(
    entry_id: str, category: str, draft: Draft, contract: FormatContract
) -> tuple[dict, dict | None] | list[Problem]:
    """Both records of the draft, exactly as publishing makes them (the compendium's `data` in the contract's key
    order), or everything that stops them: the builder's error, what is incomplete, and what the contract refuses
    (a path already named as incomplete is not repeated). Its code is part of the build key, with this module."""
    try:
        compendium = build_compendium(entry_id, category, draft)
        mechanics = build_mechanics(entry_id, category, draft)
    except ValueError as error:
        return [Problem("draft", str(error))]
    compendium["data"] = normalize_data(compendium["data"], contract.data_keys(category))
    problems = completeness_problems(category, draft)
    named = {problem.path for problem in problems}  # the contract would only say the same again
    refused = contract.problems(category, compendium, mechanics)
    problems += [problem for problem in refused if problem.path not in named]
    return problems if problems else (compendium, mechanics)


def build_compendium(entry_id: str, category: str, draft: Draft) -> dict:
    """The compendium record (`compendium-entry/1`): keys in dnd-sheet's `entry_keys` order."""
    _check(entry_id, category)
    features = _features(category, draft)
    text = _text(draft.text_uk, features)
    return {
        "id": f"{SOURCE_ID}/{category}/{entry_id}",
        "schema": "compendium-entry/1",
        "source_id": SOURCE_ID,
        "category": category,
        "name_en": _name_en(draft),
        "name_uk": draft.name_uk,
        "edition": "2014",
        "license": "homebrew",
        "url": f"{SITE}/e/{entry_id}",
        "page": None,
        "text_en": text,
        "text_uk": text,
        "data": _data(category, draft.data, features),
        "status": "verified",
        "fetched_at": None,
        "notes": [],
    }


def build_mechanics(entry_id: str, category: str, draft: Draft) -> dict | None:
    """The mechanics record for class, species and background; None for the other categories.

    The author's fields are copied as they are (the contract checks them); the constants are ours, and for a
    class the slot tables and the feature list are derived from the draft.
    """
    _check(entry_id, category)
    if category not in MECHANICS_CATEGORIES:
        return None
    record: dict = {"name_en": _name_en(draft), **MECHANICS_CONSTANTS}
    for key, value in (draft.mechanics or {}).items():
        record.setdefault(key, copy.deepcopy(value))
    if category == "class":
        record.update(_class_fields(record.get("caster_progression"), _features(category, draft)))
    if category == "species":
        record = _with_own_bonuses(record)
    return record


#: The six abilities in the order dnd-sheet's formats list them (`compendium-format.json`: a species'
#: `data.ability_increases` has exactly these keys, in this order).
ABILITIES = ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")


def normalize_data(data: dict, key_order: tuple[str, ...] | list[str]) -> dict:
    """`data` with its keys in the category's order (`compendium-format.json`), then any others, `homebrew` last,
    so the same content always serializes (and is stored) the same way."""
    known = [key for key in key_order if key in data]
    other = [key for key in data if key not in key_order and key != "homebrew"]
    last = ["homebrew"] if "homebrew" in data else []
    return {key: copy.deepcopy(data[key]) for key in (*known, *other, *last)}


def slot_tables() -> dict:
    """The SRD slot tables (`slot_tables.json`): `spell_slots` by `full`/`1/2`/`1/3`, `pact_slots` by `pact`."""
    return copy.deepcopy(_slot_tables())


@functools.cache
def _slot_tables() -> dict:
    text = resources.files(__package__).joinpath("slot_tables.json").read_text(encoding="utf-8")
    return {kind: tables for kind, tables in json.loads(text).items() if not kind.startswith("$")}


def _class_fields(progression: object, features: tuple[Feature, ...]) -> dict:
    progression = "none" if progression is None else progression
    if progression not in CASTER_PROGRESSIONS:
        allowed = ", ".join(CASTER_PROGRESSIONS)
        raise ValueError(f"caster_progression: невідомий тип заклинателя {progression!r}; можна: {allowed}")
    tables = slot_tables()
    # Like dnd-sheet's own fighter, rogue and warlock: a class without a table has `[]`, not rows of zeros.
    return {
        "caster_progression": None if progression == "none" else progression,
        "spell_slots": tables["spell_slots"].get(progression, []),
        "pact_slots": tables["pact_slots"].get(progression, []),
        "features": [{"name": feature.name, "level": feature.level} for feature in features],
    }


def _with_own_bonuses(record: dict) -> dict:
    """`own_ability_fixed` right after `ability_fixed` (the order of dnd's `origin-mechanics.json`): the species' own
    fixed bonuses, which for a species without a parent are all of them. The builder's, not the author's."""
    if "ability_fixed" not in record:
        return record  # the contract names the missing field
    result: dict = {}
    for key, value in record.items():
        if key == "own_ability_fixed":
            continue
        result[key] = value
        if key == "ability_fixed":
            result["own_ability_fixed"] = copy.deepcopy(value)
    return result


def _check(entry_id: str, category: str) -> None:
    if category not in CATEGORIES:
        raise ValueError(f"Категорія {category!r} не підтримується: лише {', '.join(CATEGORIES)}")
    if not isinstance(entry_id, str) or not ENTRY_ID.fullmatch(entry_id):
        raise ValueError(f"Неправильний id запису {entry_id!r}: очікується hb- і 10 символів [a-z2-7]")


def _features(category: str, draft: Draft) -> tuple[Feature, ...]:
    if draft.features and category not in FEATURE_CATEGORIES:
        raise ValueError(f"Категорія {category} не має вмінь за рівнями")
    return tuple(sorted(draft.features, key=lambda feature: feature.level))


def _in_order(value: dict, order: tuple[str, ...]) -> dict:
    """`value` with the keys of `order` first, in that order, then any others as they were."""
    return {**{key: value[key] for key in order if key in value}, **{k: v for k, v in value.items() if k not in order}}


def _name_en(draft: Draft) -> str:
    return (draft.name_en or "").strip() or draft.name_uk


def _text(author_text: str, features: tuple[Feature, ...]) -> str:
    parts = [author_text.strip()] if author_text.strip() else []
    for feature in features:
        heading = f"### {feature.name} ({feature.level}-й рівень)"
        parts.append(f"{heading}\n\n{feature.text_uk.strip()}" if feature.text_uk.strip() else heading)
    return "\n\n".join(parts)


def record_format(compendium: dict) -> int:
    """The format of a built compendium record: 2 when its `data.homebrew.format` says so, else 1 (wave 1's
    builder, and every category without features)."""
    data = compendium.get("data")
    block = data.get("homebrew") if isinstance(data, dict) else None
    version = block.get("format") if isinstance(block, dict) else None
    return FORMAT if is_int(version) and version == FORMAT else 1


def _data(category: str, data: dict, features: tuple[Feature, ...]) -> dict:
    result = copy.deepcopy(data)
    result.pop("homebrew", None)  # the builder owns data.homebrew: it is rebuilt from the features alone
    # A draft read back from PostgreSQL has its objects' keys in jsonb's order (shorter keys first), not the
    # author's: the records are built in the contract's order whatever order the draft is stored in.
    if isinstance(result.get("ability_increases"), dict):
        result["ability_increases"] = _in_order(result["ability_increases"], ABILITIES)
    if isinstance(result.get("subclass_spells"), dict):
        result["subclass_spells"] = _spells_in_order(result["subclass_spells"])
    if category in FEATURE_CATEGORIES:
        result["homebrew"] = {"format": FORMAT, "features": [feature.to_record() for feature in features]}
    return result


def _spells_in_order(spells: dict) -> dict:
    """`mode` before `by_level`, and the levels from the lowest (as dnd's examples write them)."""
    spells = _in_order(spells, ("mode", "by_level"))
    levels = spells.get("by_level")
    if isinstance(levels, dict) and all(isinstance(level, str) and level.isdecimal() for level in levels):
        spells["by_level"] = {level: levels[level] for level in sorted(levels, key=int)}
    return spells
