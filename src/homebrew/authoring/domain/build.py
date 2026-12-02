"""Builders: a draft becomes the two records dnd-sheet reads, the compendium entry and (for class, species,
background) the mechanics record. The shape is dnd-sheet's `contract/`; `FormatContract` checks the result.

A subspecies is built merged with its parent (`merge_subspecies`, dnd-sheet's rule): the caller resolves the parent
(`ParentSpecies`) and passes it in, so building stays a pure function of what it is given."""

import copy
import functools
import json
import re
from dataclasses import dataclass, field, replace
from importlib import resources
from typing import Any

from homebrew.authoring.domain.completeness import HOMEBREW_SPECIES, blank, completeness_problems
from homebrew.authoring.domain.contract import FormatContract, Problem
from homebrew.authoring.domain.dnd_reference import dnd_species
from homebrew.authoring.domain.draft import Draft, Feature, is_int
from homebrew.authoring.domain.effects import DATA_KEYS as EFFECT_DATA_KEYS
from homebrew.authoring.domain.effects import item_base, parse_effects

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
#: A species' mechanics fields in the order of dnd-sheet's `origin-mechanics.json` records (after `name_en` and the
#: constants); fields not listed follow in the draft's order.
SPECIES_FIELDS = (
    "subrace_of",
    "size",
    "speed",
    "ability_fixed",
    "own_ability_fixed",
    "ability_choice",
    "skill_proficiencies",
    "skill_any",
    "weapon_proficiencies",
    "tool_proficiencies",
    "tools_any",
    "languages",
    "languages_any_standard",
    "languages_custom",
    "languages_custom_any",
    "darkvision",
    "resistances",
    "shared_cantrips",
    "cantrip_choice",
    "granted_spells",
)
#: What a subspecies adds to its parent's lists (each item once, the parent's first), and to its counts.
MERGED_LISTS = (
    "skill_proficiencies",
    "weapon_proficiencies",
    "tool_proficiencies",
    "languages",
    "resistances",
    "shared_cantrips",
    "granted_spells",
)
MERGED_COUNTS = ("skill_any", "tools_any", "languages_any_standard")
#: A record's own languages (`compendium-format.json` → `homebrew.languages`, dnd 528a87b), for which dnd defines no
#: merge: `languages_custom` joined like the lists, one language per English name (`name_en`), the parent's first;
#: `languages_custom_any`, picks each with its own hint, the parent's and then the subspecies' own. Written only when
#: either side has the field.
OWN_LANGUAGES = "languages_custom"
LANGUAGE_PICKS = "languages_custom_any"
#: The problem of a subspecies whose parent the caller could not give: never a record without the parent's numbers.
SUBRACE_OF = "data.subrace_of"
PARENT_UNAVAILABLE = "Батьківський вид недоступний"
#: dnd's wizard nests one level: a homebrew parent must be a base species (its `subrace_of` null).
PARENT_IS_SUBSPECIES = "Батьківський вид сам є підвидом"
#: A subspecies' own size and speed, each said in both records or in neither (then both are the parent's), with
#: the author's name for it.
OWN_OR_PARENTS = (("size", "Розмір"), ("speed", "Швидкість"))


@dataclass(frozen=True)
class ParentSpecies:
    """The parent a subspecies is merged with: `ref` as the subspecies names it (`data.subrace_of`: dnd's key or
    `homebrew/species/hb-…`), the parent's mechanics record and compendium `data`, and the version merged (`None`
    for dnd's own species)."""

    ref: str
    mechanics: dict = field(hash=False)
    data: dict = field(hash=False)
    version: int | None


def dnd_parent(key: str) -> ParentSpecies | None:
    """dnd's species `key` (`dnd_species`) as a parent, or None when dnd has no such species. Its compendium `data`
    is what its mechanics say: the fixed bonuses by the six long names, the first size, the speed."""
    mechanics = dnd_species(key)
    if mechanics is None:
        return None
    sizes = mechanics.get("size") or []
    data = {
        "ability_increases": _long_bonuses(mechanics.get("ability_fixed")),
        "size": sizes[0] if sizes else None,
        "speed": mechanics.get("speed"),
    }
    return ParentSpecies(key, mechanics, data, None)


def build_records(
    entry_id: str, category: str, draft: Draft, contract: FormatContract, parent: ParentSpecies | None = None
) -> tuple[dict, dict | None] | list[Problem]:
    """Both records of the draft, exactly as publishing makes them (the compendium's `data` in the contract's key
    order), or everything that stops them: the builder's error, what is incomplete, and what the contract refuses
    (a path already named as incomplete is not repeated). A subspecies is merged with `parent`, which must be the
    species its `subrace_of` names: without it nothing is built (`PARENT_UNAVAILABLE`, or what is wrong with the
    name); a homebrew parent must be a base species itself (`PARENT_IS_SUBSPECIES`), and the subspecies says its own
    size and speed in both records or in neither (`OWN_OR_PARENTS`). A parent given for a species that names none
    is ignored. Its code is part of the build key, with this module."""
    ref = _subrace_of(draft) if category == "species" else None
    if ref is None:
        parent = None
    elif parent is None or parent.ref != ref:
        named = [problem for problem in completeness_problems(category, draft) if problem.path == SUBRACE_OF]
        return named or [Problem(SUBRACE_OF, PARENT_UNAVAILABLE)]
    elif HOMEBREW_SPECIES.fullmatch(parent.ref) and _is_subspecies(parent):
        return [Problem(SUBRACE_OF, PARENT_IS_SUBSPECIES)]
    try:
        compendium = build_compendium(entry_id, category, draft, parent)
        mechanics = build_mechanics(entry_id, category, draft, parent)
    except ValueError as error:
        return [Problem("draft", str(error))]
    compendium["data"] = normalize_data(compendium["data"], contract.data_keys(category))
    problems = _own_or_parents_problems(draft) if parent is not None else []
    lone = {problem.path for problem in problems}
    built_draft = species_draft(draft, parent) if category == "species" else draft
    problems += [problem for problem in completeness_problems(category, built_draft) if problem.path not in lone]
    named = {problem.path for problem in problems}  # the contract would only say the same again
    refused = [_in_draft(problem, draft) for problem in contract.problems(category, compendium, mechanics)]
    inherited = _inherited_languages(mechanics, parent)
    problems += [problem for problem in refused if problem.path not in named and problem.path not in inherited]
    return problems if problems else (compendium, mechanics)


def _inherited_languages(mechanics: dict | None, parent: ParentSpecies | None) -> set[str]:
    """The paths of the merged `languages` a subspecies has from its parent (`mechanics.languages.<i>`): the contract
    holds `languages` to dnd's keys (dnd 528a87b), but a parent's are the parent's (dnd's own kenku says `auran`, a
    homebrew species published before the rule may say any word), so only the subspecies' own are held to it. dnd
    e78fb62 keeps its own species to its keys, but the reference is still 528a87b's (its source is git-crypt
    encrypted): the exemption goes once a re-pin is clean (`test_the_parent_language_exemption_waits_for_a_clean_pin`).
    """
    if parent is None or not isinstance(mechanics, dict) or not isinstance(mechanics.get("languages"), list):
        return set()
    theirs = parent.mechanics.get("languages")
    theirs = theirs if isinstance(theirs, list) else []
    return {f"mechanics.languages.{index}" for index, name in enumerate(mechanics["languages"]) if name in theirs}


#: A path into a feature's effects in the record (`data.homebrew.features.<index>.effects…`).
_RECORD_FEATURE_EFFECTS = re.compile(r"data\.homebrew\.features\.(\d+)(\.effects(?:\..*)?)")


def _in_draft(problem: Problem, draft: Draft) -> Problem:
    """A problem of a feature's effects at the draft's path (`features.<i>.effects…`, the record lists the features
    by level), as the domain names its own effects problems; any other problem as the contract says it."""
    match = _RECORD_FEATURE_EFFECTS.fullmatch(problem.path)
    order = sorted(range(len(draft.features)), key=lambda index: draft.features[index].level)
    if match is None or int(match[1]) >= len(order):
        return problem
    return replace(problem, path=f"features.{order[int(match[1])]}{match[2]}")


def build_compendium(entry_id: str, category: str, draft: Draft, parent: ParentSpecies | None = None) -> dict:
    """The compendium record (`compendium-entry/1`): keys in dnd-sheet's `entry_keys` order. A species is built as
    `species_draft` makes it (merged with `parent`, when given)."""
    _check(entry_id, category)
    if category == "species":
        parent = _named_parent(draft, parent)
        draft = species_draft(draft, parent)
    else:
        parent = None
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
        "data": _data(category, draft.data, features, _parent_version(parent)),
        "status": "verified",
        "fetched_at": None,
        "notes": [],
    }


def build_mechanics(entry_id: str, category: str, draft: Draft, parent: ParentSpecies | None = None) -> dict | None:
    """The mechanics record for class, species and background; None for the other categories.

    The author's fields are copied as they are (the contract checks them); the constants are ours, and for a
    class the slot tables and the feature list are derived from the draft. A species is built as `species_draft`
    makes it (merged with `parent`, when given), its fields in dnd-sheet's order (`SPECIES_FIELDS`).
    """
    _check(entry_id, category)
    if category not in MECHANICS_CATEGORIES:
        return None
    if category == "species":
        draft = species_draft(draft, parent)
    record: dict = {"name_en": _name_en(draft), **MECHANICS_CONSTANTS}
    for key, value in (draft.mechanics or {}).items():
        record.setdefault(key, copy.deepcopy(value))
    if category == "class":
        record.update(_class_fields(record.get("caster_progression"), _features(category, draft)))
    if category == "species":
        record = _in_order(record, ("name_en", *MECHANICS_CONSTANTS, *SPECIES_FIELDS))
    return record


def species_draft(draft: Draft, parent: ParentSpecies | None = None) -> Draft:
    """A species' draft as it is built. `subrace_of` (blank read as null) is the same in `data` and `mechanics`,
    and `tools_any` is 0 unless the author says otherwise. With a `parent` (ignored when the draft names none), the
    mechanics are `merge_subspecies` and `data` takes the merged numbers: the size and speed the parent's where the
    subspecies says them in neither record (one said in one record only is a problem of `build_records`), the
    ability increases the merged fixed bonuses. Without one, `own_ability_fixed` is a copy of `ability_fixed` (a
    species without a parent owns all its bonuses). `own_ability_fixed` is the builder's, never the author's."""
    parent = _named_parent(draft, parent)
    data = copy.deepcopy(draft.data)
    data["subrace_of"] = _subrace_of(draft)
    mechanics = copy.deepcopy(draft.mechanics) if isinstance(draft.mechanics, dict) else {}
    mechanics["subrace_of"] = data["subrace_of"]
    mechanics.setdefault("tools_any", 0)
    mechanics.pop("own_ability_fixed", None)
    if parent is not None:
        own = mechanics
        mechanics = merge_subspecies(own, parent)
        for key, _ in OWN_OR_PARENTS:
            if blank(data.get(key)) and blank(own.get(key)):
                data[key] = copy.deepcopy(parent.data.get(key))
        fixed = mechanics["ability_fixed"]
        if isinstance(fixed, dict) and all(is_int(amount) for amount in fixed.values()):
            data["ability_increases"] = _long_bonuses(fixed)
    elif "ability_fixed" in mechanics:
        mechanics["own_ability_fixed"] = copy.deepcopy(mechanics["ability_fixed"])
    return replace(draft, data=data, mechanics=mechanics)


def merge_subspecies(own: dict, parent: ParentSpecies) -> dict:
    """The subspecies' mechanics merged with its parent's, as dnd-sheet merges them (`mechanics.py`
    `merge_standard`, `origin.species_rules`): `ability_fixed` summed (the parent's abilities first),
    `own_ability_fixed` the subspecies' own; the lists (`MERGED_LISTS`) joined in order without repeats, the
    parent's first; the counts (`MERGED_COUNTS`) added; the own languages as `OWN_LANGUAGES` says; `darkvision` the
    larger; `ability_choice` and `cantrip_choice` the parent's where the subspecies has none; `size` and `speed` the
    parent's where the subspecies says none; `subrace_of` the parent's ref. A value of the subspecies that is not of
    its type is kept as it is, for the contract to name."""
    base = parent.mechanics
    merged = copy.deepcopy(own)
    merged["subrace_of"] = parent.ref
    for key, _ in OWN_OR_PARENTS:
        if blank(own.get(key)):
            merged[key] = copy.deepcopy(base.get(key))
    own_fixed = {} if own.get("ability_fixed") is None else own["ability_fixed"]
    merged["ability_fixed"] = _summed(base.get("ability_fixed"), own_fixed)
    merged["own_ability_fixed"] = copy.deepcopy(own_fixed)
    for key in ("ability_choice", "cantrip_choice"):
        if not own.get(key):
            merged[key] = copy.deepcopy(base.get(key))
    for key in MERGED_LISTS:
        mine = [] if own.get(key) is None else own[key]
        if isinstance(mine, list):
            merged[key] = _joined(base.get(key) if isinstance(base.get(key), list) else [], mine)
    for key in MERGED_COUNTS:
        mine = 0 if own.get(key) is None else own[key]
        if is_int(mine):
            merged[key] = _count(base.get(key)) + mine
    mine = 0 if own.get("darkvision") is None else own["darkvision"]
    if is_int(mine):
        merged["darkvision"] = max(_count(base.get("darkvision")), mine)
    for key, join in ((OWN_LANGUAGES, _joined_by_name), (LANGUAGE_PICKS, _concatenated)):
        mine = [] if own.get(key) is None else own[key]
        if isinstance(mine, list) and (key in own or key in base):
            merged[key] = join(base.get(key) if isinstance(base.get(key), list) else [], mine)
    return merged


#: The six abilities in the order dnd-sheet's formats list them (`compendium-format.json`: a species'
#: `data.ability_increases` has exactly these keys, in this order).
ABILITIES = ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")


def normalize_data(data: dict, key_order: tuple[str, ...] | list[str]) -> dict:
    """`data` with its keys in the category's order (`compendium-format.json`), then the effects keys
    (`item_base`, `magic_bonus`, `effects`), then any others, `homebrew` last, so the same content always serializes
    (and is stored) the same way."""
    known = [key for key in key_order if key in data]
    effects = [key for key in EFFECT_DATA_KEYS if key in data and key not in key_order]
    other = [key for key in data if key not in key_order and key not in EFFECT_DATA_KEYS and key != "homebrew"]
    last = ["homebrew"] if "homebrew" in data else []
    return {key: copy.deepcopy(data[key]) for key in (*known, *effects, *other, *last)}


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


#: The short ability keys of mechanics records, by `ABILITIES`' long names.
SHORT_ABILITIES = dict(zip(ABILITIES, ("str", "dex", "con", "int", "wis", "cha"), strict=True))


def _long_bonuses(fixed: Any) -> dict:
    """`data.ability_increases` of fixed bonuses: every ability by its long name, 0 where there is none."""
    fixed = fixed if isinstance(fixed, dict) else {}
    return {long: fixed.get(short, 0) for long, short in SHORT_ABILITIES.items()}


def _summed(parent: Any, own: Any) -> Any:
    """The parent's fixed bonuses plus the subspecies' own, the parent's abilities first; the own value as it is
    when it is not a dict of whole numbers."""
    if not isinstance(own, dict) or not all(is_int(amount) for amount in own.values()):
        return copy.deepcopy(own)
    parent = parent if isinstance(parent, dict) else {}
    result = {ability: amount for ability, amount in parent.items() if is_int(amount)}
    for ability, amount in own.items():
        result[ability] = result.get(ability, 0) + amount
    return result


def _joined(parent: list, own: list) -> list:
    """Each item of the parent's list and then of the own one, once, in that order."""
    result: list = []
    for item in [*parent, *own]:
        if item not in result:
            result.append(copy.deepcopy(item))
    return result


def _joined_by_name(parent: list, own: list) -> list:
    """The parent's own languages and then the subspecies', each English name (`name_en`, case and outer spaces aside)
    once; an item that is no `{name_en: …}` is kept as it is, for the contract to name."""
    result: list = []
    names: set[str] = set()
    for item in [*parent, *own]:
        name = item.get("name_en") if isinstance(item, dict) else None
        key = name.strip().casefold() if isinstance(name, str) else None
        if key is not None and key in names:
            continue
        if key is not None:
            names.add(key)
        result.append(copy.deepcopy(item))
    return result


def _concatenated(parent: list, own: list) -> list:
    return copy.deepcopy([*parent, *own])


def _count(value: Any) -> int:
    return value if is_int(value) else 0


def _subrace_of(draft: Draft) -> Any:
    """The species' parent as its draft names it (`data.subrace_of`); null when blank."""
    value = draft.data.get("subrace_of")
    return None if blank(value) else value


def _named_parent(draft: Draft, parent: ParentSpecies | None) -> ParentSpecies | None:
    """`parent`, when the species' draft names a parent at all (`data.subrace_of`): never merged into, or recorded
    on, a species that is no subspecies."""
    return parent if _subrace_of(draft) is not None else None


def _own_or_parents_problems(draft: Draft) -> list[Problem]:
    """A subspecies' size or speed said in one record only (`data` or `mechanics`): the parent's would fill the
    other, and the two records would disagree. The problem is on the blank one."""
    mechanics = draft.mechanics if isinstance(draft.mechanics, dict) else {}
    found = []
    for key, label in OWN_OR_PARENTS:
        in_data, in_mechanics = not blank(draft.data.get(key)), not blank(mechanics.get(key))
        if in_data != in_mechanics:
            where = "mechanics" if in_data else "data"
            message = f"«{label}» підвиду вкажіть і в описі, і в механіці або ніде (тоді він як у батьківського виду)"
            found.append(Problem(f"{where}.{key}", message))
    return found


def _is_subspecies(parent: ParentSpecies) -> bool:
    """Whether the parent's records name a parent of their own (`data.subrace_of` or `mechanics.subrace_of`)."""
    return not blank(parent.data.get("subrace_of")) or not blank(parent.mechanics.get("subrace_of"))


def _parent_version(parent: ParentSpecies | None) -> int | None:
    """`data.homebrew.parent_version`: the version of the homebrew parent the subspecies was merged with."""
    if parent is None or not HOMEBREW_SPECIES.fullmatch(parent.ref) or not is_int(parent.version):
        return None
    return parent.version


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


def _data(category: str, data: dict, features: tuple[Feature, ...], parent_version: int | None = None) -> dict:
    result = copy.deepcopy(data)
    result.pop("homebrew", None)  # the builder owns data.homebrew: it is rebuilt from the features alone
    # A draft read back from PostgreSQL has its objects' keys in jsonb's order (shorter keys first), not the
    # author's: the records are built in the contract's order whatever order the draft is stored in.
    if isinstance(result.get("ability_increases"), dict):
        result["ability_increases"] = _in_order(result["ability_increases"], ABILITIES)
    if isinstance(result.get("subclass_spells"), dict):
        result["subclass_spells"] = _spells_in_order(result["subclass_spells"])
    # The effects as the author wrote them, in the contract's key order (the schema names what is wrong).
    if isinstance(result.get("effects"), dict):
        result["effects"] = parse_effects(result["effects"]).to_json()
    if "item_base" in result:
        result["item_base"] = item_base(result["item_base"])
    if category in FEATURE_CATEGORIES:
        block: dict = {"format": FORMAT}
        if parent_version is not None:
            block["parent_version"] = parent_version
        result["homebrew"] = {**block, "features": [feature.to_record() for feature in features]}
    return result


def _spells_in_order(spells: dict) -> dict:
    """`mode` before `by_level`, and the levels from the lowest (as dnd's examples write them)."""
    spells = _in_order(spells, ("mode", "by_level"))
    levels = spells.get("by_level")
    if isinstance(levels, dict) and all(isinstance(level, str) and level.isdecimal() for level in levels):
        spells["by_level"] = {level: levels[level] for level in sorted(levels, key=int)}
    return spells
