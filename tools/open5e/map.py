"""`uv run python -m tools.open5e.map`: the fetched Open5e records → homebrew's English batch files and a report.

Reads what `tools.open5e.fetch` wrote (`var/open5e/raw/`) and writes `content/open5e/<kind>/<document>-NNN.en.json`
(at most `BATCH_SIZE` records each, `BATCH_SIZES` for backgrounds, species, subclasses and classes; sorted by
`source_key`, in the import command's format with the draft still in English: `name_uk` and `text_uk` hold the English
to translate; a record whose parent is another Open5e record of the run has its `parent_key`) and
`content/open5e/report.md`. Every record ends up in exactly one place:

- `mapped`: in a batch. Its draft builds and passes dnd-sheet's contract with homebrew's own builder, and the record
  passes the import command's own parser, so a batch never carries a record the import would refuse for its shape.
- `skipped-dnd`: dnd-sheet's compendium has an entry of the same kind with the same (normalised) English name, or
  dnd-sheet offers it under another name (an Open5e Original, `DND_HAS`, `DND_PEOPLE`). An A5E background is the
  exception: it is another background, mapped as «<Name> (A5E)» (`A5E_RENAMED_SUFFIX`) with a note. So is an A5E
  Adventurer's Guide spell whose rules differ from dnd-sheet's spell (`A5E_SPELL_DECISIONS`, written by
  `tools.a5esrd.spell_dedupe`): mapped as «<Name> (A5E)» with a note; one the list skips keeps its reason.
  The `a5e-ag` spells are completed from the A5E SRD's spell chapter (`A5E_SPELL_FILL`, `tools.a5esrd.spell_fill`):
  Target, Area and Saving Throw lines at the head of the text, the material's text, cost and consumption, and the
  classes where Open5e gives none.
- `skipped-dup`: another taken document has the same name; the one listed first in `INCLUDED` keeps it.
- `unmappable`: the mapper cannot say it in homebrew's format (an unknown school, no level, …): listed with the reason.
- `held`: it maps, but `HELD_OUT` keeps it out of the batches until the owner decides: listed with the reason.

What the draft has no field for stays in the text (a reaction's trigger, an attunement's condition, per-level options
when the book gives no higher-levels text); nothing is dropped without saying so in `tools/open5e/README.md`.
English `*.en.json` batches no run writes any more are deleted; translations (`*.uk.json`) are never touched.
"""

import argparse
import copy
import difflib
import functools
import json
import logging
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from pathlib import Path

from homebrew.authoring.application.service import MAX_DRAFT_BYTES
from homebrew.authoring.domain.build import ParentSpecies, build_records, dnd_parent
from homebrew.authoring.domain.contract import FormatContract, Problem
from homebrew.authoring.domain.dnd_reference import dnd_class, dnd_names, dnd_spells
from homebrew.authoring.domain.entry import source_entry_id
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.imports.open5e import SOURCE_FIELDS, parse_record, resolve
from tools.open5e.backgrounds import LANGUAGES as DND_LANGUAGES
from tools.open5e.backgrounds import SECRET_LANGUAGES, apply_fixes, read_benefits
from tools.open5e.common import (
    A5E_RENAMED_SUFFIX,
    A5E_SPELL_DECISIONS,
    A5E_SPELL_FILL,
    AUTHORS,
    CATEGORIES,
    CLASS,
    DND_HAS,
    DND_NAMES,
    DND_PEOPLE,
    HELD_OUT,
    INCLUDED,
    KINDS,
    OUT_DIR,
    PARSED_BATCHES,
    PINNED_NAME_KINDS,
    RAW_DIR,
    SAME_NAME_AS_DND,
    SRD_SPELL_NAMES,
    V1_SPELLS,
    Kind,
    compact_name,
    entry_license,
    normalise_name,
    read_json,
    record_url,
    write_json,
)

logger = logging.getLogger("tools.open5e.map")

BATCH_SIZE = 40
#: Fewer records a file where the texts are long (a subclass's features, a class's whole chapter), for translators.
BATCH_SIZES = {"background": 20, "species": 20, "subclass": 10, CLASS: 1}
#: An English draft may take half of the import's size limit: Ukrainian letters take two bytes in UTF-8.
MAX_ENGLISH_BYTES = MAX_DRAFT_BYTES // 2

STATUSES = ("mapped", "skipped-dnd", "skipped-dup", "unmappable", "held")

#: Two same-name records of different documents are one reprint (the later one skipped) when their texts are at
#: least this alike (`difflib` ratio) and their key facts (level and school, type and rarity, prerequisite) agree;
#: otherwise both are imported.
REPRINT_RATIO = 0.8


class Unmappable(Exception):
    """The record cannot be said in homebrew's format; the message is why."""


class V1BookMismatch(Exception):
    """Open5e v1's spells fetched for a taken document (`V1_DOCUMENTS`) are not that book's: too few of the v2 book's
    spells (by name and level) are among them. The message names the document and the counts."""


# --- spells -------------------------------------------------------------------

SCHOOLS = (
    "abjuration",
    "conjuration",
    "divination",
    "enchantment",
    "evocation",
    "illusion",
    "necromancy",
    "transmutation",
)
#: Open5e's misspelt school keys → the school: `a5e-ag_haste` (v1 and v2 alike) is «transformation», a school 5e
#: and A5E do not have; the spell is the PHB's transmutation.
SCHOOL_FIXES = {"transformation": "transmutation"}
#: The document whose spells `A5E_SPELL_DECISIONS` lists: one whose English name dnd-sheet has is imported as
#: «<Name> (A5E)» where the list says its rules differ, else skipped with the list's reason.
A5E_SPELLS_DOCUMENT = "a5e-ag"
#: Open5e's class keys → dnd-sheet's; any other class is dropped (dnd-sheet has no such list).
CLASSES = {
    f"srd_{name}": name for name in ("bard", "cleric", "druid", "paladin", "ranger", "sorcerer", "warlock", "wizard")
}
#: The least share of a v2 book's spells (`normalise_name` and level) that Open5e v1's list for it (`V1_DOCUMENTS`)
#: must have for the two to be one book; less is `V1BookMismatch` (deepm 514 of 515, toh 91 of 91, a5e-ag 371 of 371).
V1_MATCH_RATIO = 0.9
#: The one class taken from Open5e v1's `dnd_class` for a spell v2 does list classes for: v2's lists come from v1's
#: `spell_lists`, which has no paladin list, so v2 never names Paladin for the books whose own class line does (deepm:
#: 58 spells by the book's line, 0 by v2). Any other difference between v1 and v2 stays v2's.
PALADIN_FROM_V1 = "paladin"
#: A spell's `Outcome.classes_from` where v2's classes got Paladin from v1.
FROM_V2_AND_V1_PALADIN = "v2+v1 paladin"
#: A spell's `Outcome.classes_from` where neither v2 nor v1 gives classes and the A5E SRD's own class line does
#: (`A5E_SPELL_FILL`).
FROM_A5E_SRD = "a5e srd"
#: Open5e v1's misspelt class words (`dnd_class`, casefolded) → the word as dnd-sheet's class key spells it.
CLASS_WORD_FIXES = {"sorceror": "sorcerer"}
#: A5E's classes that are a 5e class's counterpart → that class's key (owner-side ruling, 2026-12-05): the Herald is
#: A5E's paladin, so a spell on the Herald's list is on the Paladin's. A5E's Adept, Berserker and Marshal cast no
#: spells. Used for Open5e v1's `dnd_class` (`v1_classes`) and the A5E SRD's own class lines (`tools.a5esrd.spells`).
CLASS_COUNTERPARTS = {"herald": "paladin"}
CASTING_TIMES = {
    "action": "1 action",
    "bonus-action": "1 bonus action",
    "reaction": "1 reaction",
    "turn": "1 turn",
    "round": "1 round",
}
TIMED_CAST = re.compile(r"(\d+)(minute|hour|day|week)s?")
#: A casting time in the book's words (the A5E SRD's, `with_pdf_fill`), as the draft takes it: «1 action (rapid) or 8
#: hours (enlarged)».
BOOK_CASTING = re.compile(r"\d+ (?:bonus action|action|reaction|minutes?|hours?)\b.*")
#: The book's casting times → Open5e's words for them (`with_pdf_fill`).
OPEN5E_CASTING = {"1 action": "action", "1 bonus action": "bonus-action", "1 reaction": "reaction"}
#: Ranges Open5e garbles (a missing number with the unit `any`).
RANGE_FIXES = {"anys": "Unlimited"}
SLOT_OPTION = re.compile(r"slot_level_(\d)")
PLAYER_OPTION = re.compile(r"player_level_(\d+)")


def map_spell(record: dict, v1_dnd_class: str | None = None) -> dict:
    """The spell's draft. Its classes are v2's `classes`; where those are empty, `v1_dnd_class` (Open5e v1's
    `dnd_class` of the same spell of the same book, `_v1_spell`) gives them (`v1_classes`); where v2 lists classes
    without Paladin and v1's `dnd_class` names it, Paladin is added (`PALADIN_FROM_V1`), and no other v1 class."""
    name = _name(record)
    level = record.get("level")
    if not isinstance(level, int) or isinstance(level, bool):
        raise Unmappable(f"no level ({level!r})")
    school = _key(record.get("school"))
    school = SCHOOL_FIXES.get(school or "", school)
    if school is None:
        raise Unmappable("no school")
    if school not in SCHOOLS:
        raise Unmappable(f"unknown school {school!r}")
    concentration = bool(record.get("concentration"))
    classes = v2_classes(record)
    if v1_dnd_class:
        if not classes:
            classes = v1_classes(v1_dnd_class)[0]
        elif PALADIN_FROM_V1 in v1_classes(v1_dnd_class)[0]:
            classes = sorted({*classes, PALADIN_FROM_V1})
    data = {
        "level": level,
        "school": school,
        "ritual": bool(record.get("ritual")),
        "concentration": concentration,
        "casting_time": _casting_time(record),
        "range": _range(record),
        "components": _components(record),
        "duration": _duration(record.get("duration"), concentration),
        "classes": classes or None,
        "at_higher_levels": _higher_levels(record),
    }
    return _draft(name, _text(record.get("desc")), data)


#: The A5E SRD's stat lines that Open5e's A5E spell records leave out, as they open the text (owner-side ruling,
#: 2026-12-05): bold run-ins, one line each, in the book's order.
HEADER_LINES = (("target", "Target"), ("area", "Area"), ("saving_throw", "Saving Throw"))


def header_paragraph(lines: dict) -> str | None:
    """The first paragraph of an A5E spell's text: its Target, Area and Saving Throw lines as the book has them
    («**Target:** One creature», «**Saving Throw:** Dexterity halves»), one a line; None when it has none."""
    found = [f"**{label}:** {' '.join(text.split())}" for key, label in HEADER_LINES if (text := lines.get(key))]
    return "\n".join(found) or None


def with_pdf_fill(record: dict, fill: dict) -> dict:
    """An Open5e `a5e-ag` spell record completed and corrected from the A5E SRD (`A5E_SPELL_FILL`'s entry; the book is
    the source of truth where the two disagree on a rule, controller's ruling 2026-12-05): the casting time, range,
    duration and component letters the book gives otherwise (`casting_time`, `range`, `duration`, `components`: set
    only where they disagree); the rules text the book's where Open5e's lacks a rule (`text`, `higher_level`: read by
    hand); the book's tables and stat blocks Open5e's text lacks (`extras`) after the text; the Target, Area and
    Saving Throw lines open the text (`header_paragraph`); where Open5e has a material component, its text, cost and
    consumption are the book's (what `map_spell` makes the components of). The rest stays Open5e's."""
    found = dict(record)
    if casting := fill.get("casting_time"):
        found["casting_time"] = OPEN5E_CASTING.get(casting, casting)
        found["reaction_condition"] = None
    if fill.get("range"):
        found["range_text"] = fill["range"]
    if fill.get("duration"):
        found["duration"] = fill["duration"]
    if letters := fill.get("components"):  # «VSM», «VS», …: the book's letters
        flags = zip("VSM", ("verbal", "somatic", "material"), strict=True)
        found.update({flag: letter in letters for letter, flag in flags})
        if not found["material"]:  # no material in the book: none in the components either
            found.update({"material_specified": "", "material_cost": None, "material_consumed": False})
    if fill.get("higher_level"):
        found["higher_level"] = fill["higher_level"]
    desc = (fill.get("text") or record.get("desc") or "").strip()
    parts = [header_paragraph(fill), desc, *(fill.get("extras") or [])]
    found["desc"] = "\n\n".join(part for part in parts if part)
    if found.get("material") and fill.get("material_text"):
        cost = fill.get("material_cost")
        found["material_specified"] = fill["material_text"]
        found["material_cost"] = f"{cost:.2f}" if isinstance(cost, int) else None
        found["material_consumed"] = bool(fill.get("material_consumed"))
    return found


def v2_classes(record: dict) -> list[str]:
    """The dnd-sheet classes of a v2 spell's `classes` (sorted, each once); a list naming none of them is none."""
    return sorted({CLASSES[key] for key in (_key(c) for c in record.get("classes") or []) if key in CLASSES})


def v1_classes(text: str) -> tuple[list[str], list[str]]:
    """Open5e v1's `dnd_class` («Sorceror, Warlock, Wizard») → dnd-sheet's class keys (sorted, each once) and the
    words that name no dnd-sheet class (in order, each once: reported, never a class). A word is trimmed, casefolded,
    its known typo fixed (`CLASS_WORD_FIXES`) and an A5E class read as its 5e counterpart (`CLASS_COUNTERPARTS`:
    Herald → Paladin); an empty word is no class."""
    keys: set[str] = set()
    unknown: list[str] = []
    for word in (part.strip() for part in text.split(",")):
        if not word:
            continue
        key = CLASS_WORD_FIXES.get(word.casefold(), word.casefold())
        key = CLASS_COUNTERPARTS.get(key, key)
        if dnd_class(key):
            keys.add(key)
        elif word not in unknown:
            unknown.append(word)
    return sorted(keys), unknown


def _casting_time(record: dict) -> str:
    raw = (record.get("casting_time") or "").strip()
    if raw in CASTING_TIMES:
        text = CASTING_TIMES[raw]
    elif match := TIMED_CAST.fullmatch(raw):
        count, unit = int(match[1]), match[2]
        text = f"{count} {unit}{'' if count == 1 else 's'}"
    elif BOOK_CASTING.fullmatch(raw):  # the A5E SRD's words (`with_pdf_fill`): «1 action (rapid) or 8 hours …»
        text = raw
    else:
        raise Unmappable(f"unknown casting time {raw!r}")
    condition = " ".join((record.get("reaction_condition") or "").split())
    return f"{text}, {condition}" if condition else text


def _range(record: dict) -> str | None:
    text = (record.get("range_text") or "").strip()
    text = RANGE_FIXES.get(text, text)
    return _sentence(text)


def _components(record: dict) -> str | None:
    parts = [letter for letter, flag in (("V", "verbal"), ("S", "somatic")) if record.get(flag)]
    material = _material(record)
    if material:
        parts.append(f"M ({material})")
    elif record.get("material"):
        parts.append("M")
    return ", ".join(parts) or None


#: A material text that already states a price, or what happens to the material.
_PRICED = re.compile(r"\d\s*(gp|sp|cp|pp|gold|silver|copper|platinum)\b|\bworth\b", re.IGNORECASE)
_CONSUMED = re.compile(r"consum", re.IGNORECASE)


def _material(record: dict) -> str:
    """The material text, with Open5e's cost and consumed flags added in the book's words where the text does not
    say them already (`a ruby` + 50 gp, consumed: `a ruby worth at least 50 gp, which the spell consumes`)."""
    text = (record.get("material_specified") or "").strip()
    if not text:
        return ""
    cost = _decimal(record.get("material_cost"))
    if cost and not _PRICED.search(text):
        text += f" worth at least {_number(cost)} gp"
    if record.get("material_consumed") and not _CONSUMED.search(text):
        text += ", which the spell consumes"
    return text


def _duration(raw: object, concentration: bool) -> str | None:
    text = raw.strip() if isinstance(raw, str) else ""
    if not text:
        return None
    lowered = text.lower()
    if concentration and not lowered.startswith("concentration"):
        return "Concentration, " + (text if lowered.startswith("up to ") else f"up to {text}")
    return _sentence(text)


def _higher_levels(record: dict) -> str | None:
    text = _text(record.get("higher_level"))
    if text:
        return text
    # Open5e's per-level options restate the higher-levels text; with no such text they are all there is.
    lines = []
    for option in record.get("casting_options") or []:
        desc = _text(option.get("desc"))
        kind = option.get("type") or ""
        if not desc:
            continue
        if match := SLOT_OPTION.fullmatch(kind):
            lines.append(f"- **Spell slot level {match[1]}:** {desc}")
        elif match := PLAYER_OPTION.fullmatch(kind):
            lines.append(f"- **Character level {match[1]}:** {desc}")
        else:
            lines.append(f"- **{kind.replace('_', ' ').capitalize()}:** {desc}")
    return "\n".join(lines) or None


# --- magic items --------------------------------------------------------------

ITEM_TYPES = {
    "wondrous-item": "wondrous item",
    "weapon": "weapon",
    "armor": "armor",
    "shield": "shield",
    "potion": "potion",
    "ring": "ring",
    "rod": "rod",
    "scroll": "scroll",
    "staff": "staff",
    "wand": "wand",
    "ammunition": "ammunition",
    "adventuring-gear": "adventuring gear",
    "tools": "tool",
    "tool": "tool",
}
RARITIES = {
    "common": "common",
    "uncommon": "uncommon",
    "rare": "rare",
    "very-rare": "very rare",
    "legendary": "legendary",
    "artifact": "artifact",
    "varies": "varies",
}


def map_item(record: dict) -> dict:
    name = _name(record)
    category = _key(record.get("category"))
    if category is None:
        raise Unmappable("no item category")
    if category not in ITEM_TYPES:
        raise Unmappable(f"unknown item category {category!r}")
    rarity = _key(record.get("rarity"))
    if rarity is not None and rarity not in RARITIES:
        raise Unmappable(f"unknown rarity {rarity!r}")
    weapon, armor = record.get("weapon") or {}, record.get("armor") or {}
    data = {
        "item_type": ITEM_TYPES[category],
        "rarity": None if rarity is None else RARITIES[rarity],
        "magical": True,
        "attunement": bool(record.get("requires_attunement")),
        "base_item": _str(weapon.get("name")) or _str(armor.get("name")),
        "group": _weapon_group(weapon) or _armor_group(armor),
        "cost": _cost(record.get("cost")),
        "weight": _weight(record.get("weight"), record.get("weight_unit")),
        "armor_class": _str(armor.get("ac_display")),
        "damage": _damage(weapon),
        "properties": _properties(weapon),
        "stealth": "Disadvantage" if armor.get("grants_stealth_disadvantage") else None,
        "strength": f"Str {armor['strength_score_required']}" if armor.get("strength_score_required") else None,
    }
    paragraphs = [_text(record.get("desc"))]
    detail = _str(record.get("attunement_detail"))
    if detail:
        paragraphs.append(f"*Requires attunement {detail.rstrip('.')}.*")
    return _draft(name, "\n\n".join(p for p in paragraphs if p), data)


def _weapon_group(weapon: dict) -> str | None:
    for flag, group in (("is_simple", "simple"), ("is_martial", "martial"), ("is_improvised", "improvised")):
        if weapon.get(flag):
            return f"{group} weapon"
    return None


def _armor_group(armor: dict) -> str | None:
    category = _str(armor.get("category"))
    return f"{category} armor" if category else None


def _damage(weapon: dict) -> str | None:
    dice = _str(weapon.get("damage_dice"))
    if not dice:
        return None
    damage_type = _key(weapon.get("damage_type"))
    return f"{dice} {damage_type}" if damage_type else dice


def _properties(weapon: dict) -> str | None:
    names = []
    for item in weapon.get("properties") or []:
        name = _str((item.get("property") or {}).get("name"))
        if not name:
            continue
        detail = _str(item.get("detail"))
        names.append(f"{name} ({detail})" if detail else name)
    return ", ".join(names) or None


def _cost(raw: object) -> str | None:
    amount = _decimal(raw)
    if not amount:
        return None
    return f"{_number(amount)} gp"


def _weight(raw: object, unit: object) -> str | None:
    amount = _decimal(raw)
    if not amount:
        return None
    return f"{_number(amount)} {unit or 'lb'}."


def _decimal(raw: object) -> Decimal | None:
    try:
        return Decimal(str(raw)) if raw is not None else None
    except InvalidOperation:
        return None


def _number(amount: Decimal) -> str:
    """`1500.00` → `1,500`, `0.50` → `0.5`."""
    whole = amount.to_integral_value()
    return f"{int(whole):,}" if amount == whole else f"{amount.normalize():,f}"


# --- feats --------------------------------------------------------------------

NO_PREREQUISITE = {"", "n/a", "none", "-", "—"}


def map_feat(record: dict) -> dict:
    name = _name(record)
    benefits = [_text(benefit.get("desc")) for benefit in record.get("benefits") or []]
    items = "\n".join(f"- {benefit}" for benefit in benefits if benefit)  # one list, not a paragraph each
    text = "\n\n".join(part for part in (_text(record.get("desc")), items) if part)
    return _draft(name, text, {"prerequisite": normalise_prerequisite(record.get("prerequisite"))})


def normalise_prerequisite(raw: object) -> str | None:
    """Open5e's prerequisite as plain text: a whole-italic one (`*Wisdom 13 or higher*`) loses its asterisks, and
    `*N/A*` or an empty one is none."""
    text = raw.strip() if isinstance(raw, str) else ""
    if len(text) > 1 and text.startswith("*") and text.endswith("*") and not text.startswith("**"):
        text = re.sub(r"\s*\*\s*", " ", text).strip()
        text = re.sub(r"\s{2,}", " ", text)
    return None if text.lower().rstrip(".") in NO_PREREQUISITE else text


# --- uses ---------------------------------------------------------------------

#: The anchored phrases a limited use is read from; anything else leaves a feature without uses (its text says it).
#: A count: `a number of times equal to your proficiency bonus` or `… your Wisdom modifier (minimum of once)`, with
#: its rest from `you regain all expended uses when you finish a long rest`; or once per rest: `Once you use this
#: feature, you can't use it again until you finish a short or long rest`.
USES_COUNT = re.compile(
    r"a number of times (?:per day )?equal to your (?:(proficiency bonus)|(\w+) modifier \((?:a )?minimum of once\))"
)
USES_REGAIN = re.compile(
    r"regain (?:all |any )?expended uses(?: of (?:it|this feature|this trait))? when you finish a "
    r"(short or long|long|short) rest"
)
USES_ONCE = re.compile(
    r"Once you use this (?:feature|trait), you can't use it again until you finish a (short or long|long) rest"
)
#: `short or long` is spent on a short rest.
RESTS = {"short or long": "short", "short": "short", "long": "long"}
_TYPOGRAPHIC = str.maketrans({"’": "'", "‘": "'", "ʼ": "'"})


def plain(text: str) -> str:
    """`text` as the anchored phrases are written: typographic apostrophes as `'` (`can’t` = `can't`)."""
    return text.translate(_TYPOGRAPHIC)


def read_uses(text: str) -> dict | None:
    """The draft's `uses` (`{count, per}`; `count` an int or `proficiency_bonus` / `<abbr>_mod`) from one anchored
    phrase of `text`; None when there is none, or more than one (two counts, two rests: not guessed)."""
    text = plain(text)
    counts, regains, once = USES_COUNT.findall(text), USES_REGAIN.findall(text), USES_ONCE.findall(text)
    if len(counts) == 1 and not once and len(regains) == 1:
        bonus, ability = counts[0]
        count = "proficiency_bonus" if bonus else ABILITY_KEYS.get(ability.lower())
        if count is None:
            return None
        return {"count": count if bonus else f"{count}_mod", "per": RESTS[regains[0]]}
    if len(once) == 1 and not counts and not regains:
        return {"count": 1, "per": RESTS[once[0]]}
    return None


# --- species ------------------------------------------------------------------

#: The abilities as Open5e's prose names them → dnd-sheet's keys, in dnd-sheet's order.
ABILITY_KEYS = {
    "strength": "str",
    "dexterity": "dex",
    "constitution": "con",
    "intelligence": "int",
    "wisdom": "wis",
    "charisma": "cha",
}
SIZES = ("tiny", "small", "medium", "large", "huge", "gargantuan")
#: dnd-sheet's skill keys (`mechanics-format.json` `rules.skills`), by the name the prose writes.
SKILLS = {
    key.replace("_", " "): key
    for key in (
        "athletics",
        "acrobatics",
        "sleight_of_hand",
        "stealth",
        "arcana",
        "history",
        "investigation",
        "nature",
        "religion",
        "animal_handling",
        "insight",
        "medicine",
        "perception",
        "survival",
        "deception",
        "intimidation",
        "performance",
        "persuasion",
    )
}
DAMAGE_TYPES = frozenset(
    (
        "acid",
        "bludgeoning",
        "cold",
        "fire",
        "force",
        "lightning",
        "necrotic",
        "piercing",
        "poison",
        "psychic",
        "radiant",
        "slashing",
        "thunder",
    )
)
#: A species' own mechanics: dnd-sheet's `required_species` (`contract/mechanics-format.json`) without what the
#: builder writes itself (`name_en`, `source_id`, `edition`), in that order.
SPECIES_FIELDS = (
    "subrace_of",
    "size",
    "speed",
    "ability_fixed",
    "ability_choice",
    "skill_proficiencies",
    "skill_any",
    "weapon_proficiencies",
    "tool_proficiencies",
    "languages",
    "languages_any_standard",
    "darkvision",
    "resistances",
    "shared_cantrips",
    "cantrip_choice",
    "granted_spells",
)

#: The ability score increase, read whole or not at all (a number left unread makes the species unmappable).
ASI_EITHER = re.compile(r"\byour (\w+) or (\w+) score increases by (\d+)", re.IGNORECASE)
ASI_CHOOSE = re.compile(r"\byou can choose to increase either your (\w+) or (\w+) score by (\d+)", re.IGNORECASE)
ASI_ANY = re.compile(
    r"\b(one|two|three) (?:different )?ability scores? of your choice(?:, other than (\w+),)? increases? by (\d+)",
    re.IGNORECASE,
)
ASI_FIXED = re.compile(r"\byour (\w+) score increases by (\d+)", re.IGNORECASE)
COUNT_WORDS = {"one": 1, "two": 2, "three": 3}
#: The other numbers and lists, each from one anchored phrase of a trait.
WALKING_SPEED = re.compile(r"\bwalking speed (?:of|is) (\d+) feet")
SIZE = re.compile(r"\bYour size is (\w+)")
#: Darkvision within one sentence; in a trait named «… Darkvision», its `see in dim light within N feet` (unmappable
#: without it).
DARKVISION = re.compile(r"darkvision\b[^.]*?\bwithin (\d+) feet", re.IGNORECASE)
DIM_LIGHT = re.compile(r"\bsee in dim light within (\d+) feet")
SKILL_PROFICIENCY = re.compile(r"\bproficiency in the (.+?) skills?\b")
LANGUAGES = re.compile(r"\byou can speak(?:, read, and write)? ([\w ,]+)", re.IGNORECASE)
#: A language fragment that is a choice the player makes: it stays text.
LANGUAGE_CHOICE = re.compile(r"(?:your choice of|either|one of the following)\b.*", re.IGNORECASE)
#: A language named in one word (`Elvish`, `Erina`): dnd's key when dnd has it, else an own language of
#: `OWN_LANGUAGE_WORDS`, else unmappable.
LANGUAGE_NAME = re.compile(r"[A-Z][a-z]+")
#: The own languages (no dnd key) named in one word that a «Languages» trait may give, each checked against Open5e's
#: data (Tome of Heroes: Darakhul, Erina, Mushroomfolk): any other word is a typo or a language nobody checked, never
#: made up as `languages_custom`. One named in more words is its species' `SpeciesDefaults.own_languages`
#: (Gearforged's Machine Speech); Void Speech is only ever one of a choice there («one of the following: …»), text.
OWN_LANGUAGE_WORDS = ("Darakhul", "Erina", "Mushroomfolk")
#: A fragment that is one standard language of the player's choice (`languages_any_standard`).
LANGUAGE_ANY = re.compile(r"one (?:other|extra) language(?: of your choice)?", re.IGNORECASE)
#: An unconditional resistance (`You have resistance to necrotic damage and poison damage`); a sentence with a
#: condition (`while`, `when`, `if`, …) stays text, any other resistance wording is unmappable.
RESISTANCE = re.compile(r"\byou have resistance (?:to|against) (\w+) damage(?: and (\w+) damage)?", re.IGNORECASE)
CONDITION = re.compile(r"\b(?:while|when|whenever|if|until|during|as long as|unless)\b", re.IGNORECASE)
_SENTENCE = re.compile(r"(?<=[.!?])\s+")
_AND = re.compile(r",\s*(?:and\s+)?|\s+and\s+")


@dataclass(frozen=True)
class SpeciesDefaults:
    """What a species takes where its traits leave a number to subraces that never state it in Open5e."""

    #: Open5e's own fields (API v1 `size_raw`, `speed.walk`), taken only where the traits state no size or speed.
    size: str | None = None
    speed: int | None = None
    #: Own languages named in more than one word (`Machine Speech`): the fragment is the language's English name.
    own_languages: tuple[str, ...] = ()
    #: The language left to the subrace, in the book's words: one hinted pick each (`languages_custom_any`). Its
    #: fragment of the «Languages» trait is read as the pick; the words must be in the species' text.
    language_hints: tuple[str, ...] = ()


#: Owner decision 2026-12-01: Tome of Heroes' Darakhul, Gearforged and Mushroomfolk leave size, speed and a language
#: to their Heritage Subrace / Race Chassis / subrace («determined by …»), which Open5e's subraces never state (API
#: v1 and v2 and its source data alike). The base species takes Open5e's own fields (`size_raw: Medium`,
#: `speed.walk: 30`); since dnd 528a87b (Task 8c) the language left to the subrace is one hinted pick with the
#: book's words, and Machine Speech (no dnd key) is Gearforged's own language.
SPECIES_DEFAULTS = {
    "toh_darakhul": SpeciesDefaults(
        "medium", 30, language_hints=("a language associated with your Heritage Subrace",)
    ),
    "toh_gearforged": SpeciesDefaults(
        "medium", 30, ("Machine Speech",), ("a language associated with your Race Chassis",)
    ),
    "toh_mushroomfolk": SpeciesDefaults("medium"),
}


#: Hand fixes over the reader, each checked against the species' English traits (wave 2, PR #32): numbers its
#: phrases do not anchor. Keyed by the Open5e key, merged into `mechanics`.
SPECIES_FIXES: dict[str, dict] = {
    "toh_alseid": {"weapon_proficiencies": ["spear", "shortbow"]},  # «proficiency with spears and shortbows»
    "toh_far-touched": {"shared_cantrips": ["vicious mockery"]},  # «You know the vicious mockery cantrip»
}


def map_species(record: dict) -> tuple[dict, str | None]:
    """The species' draft with its own numbers, and the Open5e key of its parent species (a subspecies of a book
    species; its numbers are merged with the parent's when it is built). A base species must have a size and a
    walking speed."""
    draft = read_species(record)
    parent = _key_of(record.get("subspecies_of"))
    if record.get("is_subspecies") or parent:
        if not parent:
            raise Unmappable("a subspecies without its parent species")
        if match := re.fullmatch(r"srd(?:-2024)?_(.+)", parent):
            raise Unmappable(f"a subspecies of the SRD's {match[1]}: dnd-sheet's own parents are not taken")
        return draft, parent
    if not draft["mechanics"]["size"]:
        raise Unmappable("no size in its traits")
    if draft["mechanics"]["speed"] is None:
        raise Unmappable("no walking speed in its traits")
    return draft, None


def read_species(record: dict) -> dict:
    """The draft: the numbers its traits state in anchored phrases (`mechanics`, and `data` as the compendium has
    them), the traits with an anchored limited use as features, every other trait in the text."""
    name = _name(record)
    traits = [(_str(trait.get("name")) or "", _trait_text(trait)) for trait in record.get("traits") or []]
    if not traits:
        raise Unmappable("no traits in Open5e's data")
    defaults = SPECIES_DEFAULTS.get(_str(record.get("key")) or "", SpeciesDefaults())
    fixed: dict[str, int] = {}
    choice = None
    found: dict[str, set] = defaultdict(set)
    skills: list[str] = []
    languages: list[str] = []
    own_languages: list[str] = []
    resistances: list[str] = []
    paragraphs, features = [_text(record.get("desc"))], []
    any_language = 0
    for trait_name, text in traits:
        if trait_name.lower().startswith("ability score increase"):
            fixed, choice = _ability_increase(plain(text))
        else:
            _read_trait(trait_name, plain(text), found)
            skills += _skills(plain(text))
            named, own, extra = _languages(trait_name, plain(text), defaults)
            languages += named
            own_languages += own
            any_language += extra
            resistances += _resistances(plain(text))
        uses = read_uses(text)
        if uses is not None:
            features.append({"name": trait_name.rstrip("."), "level": 1, "text_uk": text, "uses": uses})
        else:
            paragraphs.append(f"**{trait_name.rstrip('.')}.** {text}" if trait_name else text)
    for what, values in found.items():
        if len(values) > 1:
            raise Unmappable(f"{what}: " + " or ".join(str(value) for value in sorted(values)))
    size = next(iter(found["size"]), None)
    speed = next(iter(found["walking speed"]), None)
    if not found["size"] and defaults.size:
        size = defaults.size
    if speed is None:
        speed = defaults.speed
    for hint in defaults.language_hints:
        if not any(hint in plain(text) for _, text in traits):
            raise Unmappable(f"language hint not in the text: «{hint}»")
    mechanics = {
        "subrace_of": None,
        "size": [size] if size else [],
        "speed": speed,
        "ability_fixed": {key: fixed[key] for key in ABILITY_KEYS.values() if key in fixed},
        "ability_choice": choice,
        "skill_proficiencies": list(dict.fromkeys(skills)),
        "skill_any": 0,
        "weapon_proficiencies": [],
        "tool_proficiencies": [],
        "languages": list(dict.fromkeys(languages)),
        "languages_any_standard": any_language,
        "darkvision": next(iter(found["darkvision"]), 0),
        "resistances": list(dict.fromkeys(resistances)),
        "shared_cantrips": [],
        "cantrip_choice": None,
        "granted_spells": [],
    }
    mechanics |= copy.deepcopy(SPECIES_FIXES.get(_str(record.get("key")) or "", {}))
    assert tuple(mechanics) == SPECIES_FIELDS
    hints = [{"count": 1, "text_uk": hint, "text_en": hint} for hint in defaults.language_hints]
    mechanics = with_own_languages(mechanics, list(dict.fromkeys(own_languages)), hints)
    data = {
        "ability_increases": {long: fixed.get(short, 0) for long, short in ABILITY_KEYS.items()},
        "size": size,
        "speed": speed,
        "subrace_of": None,
    }
    text = "\n\n".join(part for part in paragraphs if part)
    return {
        "name_uk": name,
        "name_en": name,
        "text_uk": text,
        "data": data,
        "mechanics": mechanics,
        "features": features,
    }


def _trait_text(trait: dict) -> str:
    """The trait's text without a bold label repeating its name (`**_Ability Score Increase._** Your …`)."""
    text = _text(trait.get("desc"))
    label = re.match(r"\*\*_?([^*_]+?)\.?_?\*\*\s*", text)
    if label and normalise_name(label[1]) == normalise_name(trait.get("name") or ""):
        return text[label.end() :]
    return text


#: Misspelt ability names in Open5e's text, each confirmed by the record's own `asi` data (Tome of Heroes' Dwarf
#: Heritage: «Your Wisdon score increases by 2», its `asi` Wisdom 2).
ABILITY_TYPOS = {"wisdon": "wisdom"}


def _ability(word: str, text: str) -> str:
    key = ABILITY_KEYS.get(ABILITY_TYPOS.get(word.lower(), word.lower()))
    if key is None:
        raise Unmappable(f"ability score increase not read: «{text}» (no ability {word!r})")
    return key


def _ability_increase(text: str) -> tuple[dict[str, int], dict | None]:
    """The fixed increases and the one choice of an «Ability Score Increase» trait; `Unmappable` when any number of
    it is left unread (or there are two choices)."""
    rest, fixed, choices = text, {}, []

    def take(match: re.Match[str]) -> str:
        return " " * len(match[0])

    for pattern in (ASI_EITHER, ASI_CHOOSE):
        for match in pattern.finditer(rest):
            choices.append(
                {"count": 1, "amount": int(match[3]), "from": [_ability(match[1], text), _ability(match[2], text)]}
            )
        rest = pattern.sub(take, rest)
    for match in ASI_ANY.finditer(rest):
        excluded = _ability(match[2], text) if match[2] else None
        keys = [key for key in ABILITY_KEYS.values() if key != excluded]
        choices.append({"count": COUNT_WORDS[match[1].lower()], "amount": int(match[3]), "from": keys})
    rest = ASI_ANY.sub(take, rest)
    for match in ASI_FIXED.finditer(rest):
        key = _ability(match[1], text)
        if key in fixed:
            raise Unmappable(f"ability score increase not read: «{text}» ({match[1]} twice)")
        fixed[key] = int(match[2])
    rest = ASI_FIXED.sub(take, rest)
    if re.search(r"\d", rest) or len(choices) > 1 or (not fixed and not choices):
        raise Unmappable(f"ability score increase not read: «{text}»")
    return fixed, choices[0] if choices else None


def _read_trait(name: str, text: str, found: dict[str, set]) -> None:
    if match := WALKING_SPEED.search(text):
        found["walking speed"].add(int(match[1]))
    if (match := SIZE.search(text)) and match[1].lower() in SIZES:
        found["size"].add(match[1].lower())
    darkvision_trait = "darkvision" in name.lower()
    matches = list((DIM_LIGHT if darkvision_trait else DARKVISION).finditer(text))
    if darkvision_trait and not matches:
        raise Unmappable(f"darkvision range not read: «{name}»")
    for match in matches:
        found["darkvision"].add(int(match[1]))


def _skills(text: str) -> list[str]:
    """The skills of `proficiency in the X (and Y) skill(s)`; a fragment that is no skill is unmappable."""
    found = []
    for match in SKILL_PROFICIENCY.finditer(text):
        for name in _AND.split(match[1]):
            if name.strip().lower() not in SKILLS:
                raise Unmappable(f"skill proficiency not read: «{match[0]}»")
            found.append(SKILLS[name.strip().lower()])
    return found


def _languages(
    name: str, text: str, defaults: SpeciesDefaults = SpeciesDefaults()
) -> tuple[list[str], list[str], int]:
    """dnd's languages named one word each (`Common and Elvish`), the species' own languages (a one-word name dnd has
    no key for that `OWN_LANGUAGE_WORDS` lists, `Erina`; a longer one its `defaults` name, `Machine Speech`) and how
    many standard languages of the player's choice (`one other language of your choice`); a choice among named ones
    (`your choice of Common or Undercommon`, `either Common or Sylvan`, `one of the following: …`) stays text (an
    effect), a fragment that is a hint of `defaults` is its hinted pick. Any other fragment (a word neither dnd's nor
    an own language, too), or a «Languages» trait without the phrase, is unmappable. Only the «Languages» trait is
    read (`you can speak only a few words of …` elsewhere is no language list)."""
    if not name.lower().startswith("language"):
        return [], [], 0
    named, own, extra, matches = [], [], 0, list(LANGUAGES.finditer(text))
    if not matches:
        raise Unmappable(f"languages not read: «{text}»")
    for match in matches:
        for fragment in (part.strip() for part in _AND.split(match[1].strip())):
            if fragment in defaults.language_hints:
                continue
            if fragment.lower() in DND_LANGUAGES + SECRET_LANGUAGES and LANGUAGE_NAME.fullmatch(fragment):
                named.append(fragment.lower())
            elif fragment in OWN_LANGUAGE_WORDS or fragment in defaults.own_languages:
                own.append(fragment)
            elif LANGUAGE_ANY.fullmatch(fragment):
                extra += 1
            elif not LANGUAGE_CHOICE.match(fragment):
                raise Unmappable(f"language not read: «{fragment}» in «{match[0].strip()}»")
    return named, own, extra


def with_own_languages(mechanics: dict, own: list[str], hints: list[dict]) -> dict:
    """`mechanics` with the record's own languages (dnd 528a87b, `compendium-format.json` → `homebrew.languages`):
    `languages_custom` (`{name_en, name_uk}`, the English name in `name_uk` too, ruling R8) and the hinted picks
    `languages_custom_any`, right after `languages_any_standard`, each only when there is one (dnd reads an absent
    field as none, so a record without own languages keeps exactly dnd's required fields)."""
    fields = {"languages_custom": [{"name_en": name, "name_uk": name} for name in own], "languages_custom_any": hints}
    result: dict = {}
    for key, value in mechanics.items():
        result[key] = value
        if key == "languages_any_standard":
            result |= {field: values for field, values in fields.items() if values}
    return result


def _resistances(text: str) -> list[str]:
    """The damage types of unconditional `You have resistance to X damage (and Y damage)`. A sentence with a
    condition stays text (not always-on); any other resistance wording, or an unknown damage type, is unmappable."""
    found = []
    for sentence in _SENTENCE.split(text):
        if "resistan" not in sentence.lower() or CONDITION.search(sentence):
            continue
        kinds = [kind for match in RESISTANCE.finditer(sentence) for kind in match.groups() if kind]
        rest = RESISTANCE.sub(" ", sentence)
        if not kinds or "resistan" in rest.lower() or any(kind.lower() not in DAMAGE_TYPES for kind in kinds):
            raise Unmappable(f"resistance not read: «{sentence}»")
        found += [kind.lower() for kind in kinds]
    return found


# --- subclasses ---------------------------------------------------------------

#: An Open5e Original: an open re-creation of a core subclass, which says so in its first italic line («*Compare to the
#: core book's Tempest Domain*», «*Defend Allies … Compare to the core book's Abjurer.*»). dnd-sheet has the originals.
ORIGINAL = re.compile(r"\A\s*\*([^*]*\bCompare to (?:the )?core book[^*]*)\*", re.IGNORECASE)
#: A subclass of a class dnd-sheet has (`srd_cleric`, `srd-2024_wizard`).
SRD_CLASS = re.compile(r"srd(?:-2024)?_([a-z]+)")
#: The features whose table lists the subclass spells: always prepared (domain, oath, circle), or added to the class's
#: list (a patron's expanded list).
PREPARED_SPELLS = re.compile(r"(?:.+ )?Domain Spells(?: \(table\))?|Oath Spells|Circle Spells|.+ Spells \(table\)")
EXPANDED_SPELLS = "Expanded Spell List"
#: A spell table's level cell (`1st`, `13th`, `3`).
LEVEL_CELL = re.compile(r"(\d+)(?:st|nd|rd|th)?")
#: A comma between spells (not one inside a note in parentheses).
SPELL_SEPARATOR = re.compile(r",(?![^(]*\))")


@dataclass(frozen=True)
class SpellBook:
    """Where a subclass spell's name points: dnd-sheet's spell (`{"name_en"}`), else a wave-1 spell of this run
    (`{"open5e": <source_key>}`; the import resolves it to the entry's id). `open5e`: by `normalise_name` of the
    English name; None for a name wave 1 has more than once (not guessed)."""

    open5e: dict[str, str | None]
    _compact: dict[str, str | None] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_compact", _by_compact_name(self.open5e))

    def ref(self, name: str) -> dict | None:
        """dnd-sheet's spell by the name as it is, else by the name with its spaces gone; then wave 1's the same way. A
        key two spells share is None: never a ref (reported as missing)."""
        dnd = _dnd_spells()
        for key in (normalise_name(name), compact_name(name)):
            if key in dnd:
                return {"name_en": dnd[key]} if dnd[key] else None
        exact = normalise_name(name)
        source = self.open5e[exact] if exact in self.open5e else self._compact.get(compact_name(name))
        return {"open5e": source} if source else None


def _by_compact_name(names: dict[str, str | None]) -> dict[str, str | None]:
    """`names` by `compact_name`; None where two of them meet."""
    found: dict[str, str | None] = {}
    for name, value in names.items():
        key = compact_name(name)
        found[key] = None if key in found and found[key] != value else value
    return found


@functools.cache
def _dnd_spells() -> dict[str, str]:
    """dnd-sheet's spell names (`name_en`) by `normalise_name`, SRD names included, and by `compact_name` (None where
    two different spells meet)."""
    names: dict[str, str | None] = {}
    for _, name in sorted(dnd_spells(), key=lambda pair: pair[1]):
        names.setdefault(normalise_name(name), name)
    for srd, book in SRD_SPELL_NAMES.items():
        if found := names.get(normalise_name(book)):
            names.setdefault(normalise_name(srd), found)
    compact = _by_compact_name(names)
    return {**{key: value for key, value in compact.items() if key not in names}, **names}


def map_subclass(record: dict, book: SpellBook) -> tuple[dict, str | None]:
    """The subclass's draft and the Open5e key of its class when that is a book class (A5E's Marshal), not dnd-sheet's.
    Each level a feature is gained at is a feature; a feature at no level goes to the text. Subclass spells come from
    the spell feature's table, named as `book` finds them."""
    name = _name(record)
    raw_features = record.get("features") or []
    if not raw_features:
        raise Unmappable("no features in Open5e's data")
    parent = _key_of(record.get("subclass_of"))
    if match := SRD_CLASS.fullmatch(parent or ""):
        if not dnd_class(match[1]):
            raise Unmappable(f"a subclass of the class {match[1]!r}, which dnd-sheet has not")
        dnd, parent = match[1], None
    else:
        dnd = None
    features, prose = [], [_text(record.get("desc"))]
    for feature in raw_features:
        feature_name = (_str(feature.get("name")) or "").rstrip(".").strip()
        text = _text(feature.get("desc"))
        levels = sorted({at["level"] for at in feature.get("gained_at") or [] if _level(at.get("level"))})
        for level in levels:
            features.append({"name": feature_name, "level": level, "text_uk": text, "uses": read_uses(text)})
        if not levels:
            prose.append(f"### {feature_name}\n\n{text}" if text else f"### {feature_name}")
    if not features:
        raise Unmappable("no feature gained at a level")
    features.sort(key=lambda feature: feature["level"])
    data: dict = {"class": dnd, "level": features[0]["level"]}
    if spells := _subclass_spells(raw_features, dnd, book):
        data["subclass_spells"] = spells
    text = "\n\n".join(part for part in prose if part)
    return {
        "name_uk": name,
        "name_en": name,
        "text_uk": text,
        "data": data,
        "mechanics": None,
        "features": features,
    }, parent


def _spells_header(text: str) -> bool:
    """The text's first table is headed like a spell list: a `… Level` column, then a column of `… Spells` (not a
    spellcasting progression's `Spells Known`)."""
    first = next((line for line in text.splitlines() if "|" in line), None)
    cells = _cells(first) if first is not None else []
    spells = any(cell.lower().endswith("spells") for cell in cells[1:])
    return len(cells) >= 2 and cells[0].lower().endswith("level") and spells


def _spell_mode(feature: dict) -> str | None:
    """`expanded` for «Expanded Spell List», `prepared` for a domain/oath/circle spells name or for any other feature
    whose table is a readable `… Level | Spells` list (a ranger's «… Magic», tenets carrying the oath's table); None
    for a feature without a spell list (or with a spell-list table that cannot be read: `unread_spell_tables`)."""
    name = (_str(feature.get("name")) or "").rstrip(".").strip()
    if name == EXPANDED_SPELLS:
        return "expanded"
    if PREPARED_SPELLS.fullmatch(name):
        return "prepared"
    text = _text(feature.get("desc"))
    if not _spells_header(text):
        return None
    try:
        spell_table(text)
    except Unmappable:
        return None
    return "prepared"


def unread_spell_tables(record: dict) -> list[str]:
    """The features (not named as a spell list) with a table headed like a spell list that cannot be read: their
    spells stay in the feature's text only (the report says so)."""
    found = []
    for feature in record.get("features") or []:
        text = _text(feature.get("desc"))
        if _spell_mode(feature) is None and _spells_header(text):
            found.append((_str(feature.get("name")) or "").rstrip(".").strip())
    return found


def _level(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 20


def _subclass_spells(features: list[dict], dnd: str | None, book: SpellBook) -> dict | None:
    """`{mode, by_level}` from the spell features' tables (class levels as keys), or None when there are none;
    `Unmappable` when a table cannot be read or a spell is neither dnd-sheet's nor wave 1's."""
    modes, by_level, missing = set(), {}, []
    for feature in features:
        mode = _spell_mode(feature)
        if mode is None:
            continue
        modes.add(mode)
        header, rows = spell_table(_text(feature.get("desc")))
        for level, names in rows:
            class_level = _class_level(header, level, dnd)
            for spell in names:
                ref = book.ref(spell)
                if ref is None:
                    missing.append(spell + (" (wave 1 has several)" if normalise_name(spell) in book.open5e else ""))
                else:
                    by_level.setdefault(str(class_level), []).append(ref)
    if not modes:
        return None
    if len(modes) > 1:
        raise Unmappable("both prepared and expanded subclass spells")
    if missing:
        raise Unmappable("spells neither dnd-sheet nor wave 1 has: " + ", ".join(missing))
    return {"mode": modes.pop(), "by_level": by_level}


def _class_level(header: str, level: int, dnd: str | None) -> int:
    """The class level a table row's spells come at. A patron's table by spell level (`Spell Level`: 1st–5th) is a
    warlock's, who gets spells of level n at warlock level 2n − 1."""
    if not header.lower().endswith("level"):
        raise Unmappable(f"a spell table by {header!r}")
    if header.lower() != "spell level":
        return level
    if dnd != "warlock" or not 1 <= level <= 5:
        raise Unmappable(f"a spell table by spell level for a {dnd or 'class not dnd-sheet’s'}")
    return 2 * level - 1


def spell_table(text: str) -> tuple[str, list[tuple[int, list[str]]]]:
    """The spell table of a feature's Markdown: the level column's header and (level, spell names) per row. A row
    with no letter or digit is a separator (Open5e garbles some); the first table line is the header, with or
    without its leading pipe."""
    lines = [line.strip() for line in text.splitlines() if "|" in line]
    if not lines:
        raise Unmappable("no spell table")
    header = _cells(lines[0])
    if len(header) != 2:
        raise Unmappable(f"a spell table of {len(header)} columns: {' | '.join(header)}")
    rows = []
    for line in lines[1:]:
        cells = _cells(line)
        if not any(re.search(r"[A-Za-z0-9]", cell) for cell in cells):
            continue
        match = LEVEL_CELL.fullmatch(cells[0]) if len(cells) == 2 else None
        if match is None:
            raise Unmappable(f"a spell table row not read: {line}")
        names = [spell for spell in map(_spell_name, SPELL_SEPARATOR.split(cells[1])) if spell]
        rows.append((int(match[1]), names))
    if not rows:
        raise Unmappable("an empty spell table")
    return header[0], rows


def _cells(line: str) -> list[str]:
    cells = line.strip().split("|")
    if cells and not cells[0].strip():
        cells = cells[1:]
    if cells and not cells[-1].strip():
        cells = cells[:-1]
    return [cell.strip() for cell in cells]


def _spell_name(text: str) -> str:
    """`*find familiar* (snakes only)` → `find familiar`; `*longstrider,*` → `longstrider` (the note stays in the
    text)."""
    return re.sub(r"\([^)]*\)", " ", text).replace("*", " ").replace("_", " ").strip(" \t,.;")


# --- backgrounds --------------------------------------------------------------

#: The benefit types `read_benefits` reads; a background with none of them has no mechanics to import.
READ_BENEFITS = frozenset(("skill_proficiency", "tool_proficiency", "language", "ability_score", "equipment"))


def map_background(record: dict, document: str) -> dict:
    """The background's draft: `mechanics` = dnd-sheet's background record with what Open5e's typed benefits say
    (`read_benefits`, then `BACKGROUND_FIXES`): the fixed skills, tools and languages, the `*_any` counts, the
    language picks the book hints at (`languages_custom_any`, only when there is one), the feature's name and the
    starting equipment in dnd's shape. A choice the book narrows and A5E's ability increase are
    no fields: they are effects (`tools.effects.parse` reads them back from the text). Text: Open5e's `desc`, then
    each benefit as `**<benefit name>:** <desc>` in Open5e's order, then `**Choice by the book:** …` when the reading
    has one. Unmappable: no benefit the reader reads (`no benefits`), or a benefit text it cannot read whole and no
    fix covers."""
    name = _name(record)
    benefits = [benefit for benefit in record.get("benefits") or [] if isinstance(benefit, dict)]
    if not any(benefit.get("type") in READ_BENEFITS for benefit in benefits):
        raise Unmappable("no benefits")
    reading = apply_fixes(_str(record.get("key")) or "", read_benefits(benefits, a5e=document.startswith("a5e")))
    if reading.unread:
        raise Unmappable("; ".join(f"benefit not read: «{' '.join(text.split())}»" for text in reading.unread))
    mechanics = {
        "name_en": name,
        "source_id": document,
        "edition": "classic",
        "skill_proficiencies": list(reading.skills),
        "skill_any": reading.skill_any,
        "tool_proficiencies": list(reading.tools),
        "tools_any": reading.tools_any,
        "languages": list(reading.languages),
        "languages_any_standard": reading.languages_any_standard,
        "feature": reading.feature,
        "starting_equipment": reading.equipment,
    }
    mechanics = with_own_languages(mechanics, [], copy.deepcopy(list(reading.languages_custom_any)))
    paragraphs = [_text(record.get("desc"))]
    for benefit in benefits:
        heading, desc = _str(benefit.get("name")), _text(benefit.get("desc"))
        paragraphs.append(f"**{heading}:** {desc}".rstrip() if heading else desc)
    if reading.by_the_book:
        paragraphs.append(f"**Choice by the book:** {reading.by_the_book}")
    text = "\n\n".join(part for part in paragraphs if part)
    return {
        "name_uk": name,
        "name_en": name,
        "text_uk": text,
        "data": {"feature": reading.feature},
        "mechanics": mechanics,
        "features": [],
    }


def renamed(draft: dict, suffix: str) -> dict:
    """The draft under its name with `suffix` (`name_en`, `name_uk` and the mechanics' `name_en`, if it has
    mechanics: a spell has none)."""
    name = draft["name_en"] + suffix
    mechanics = None if draft["mechanics"] is None else draft["mechanics"] | {"name_en": name}
    return draft | {"name_uk": name, "name_en": name, "mechanics": mechanics}


# --- classes ------------------------------------------------------------------

SAVES_IN_TEXT = re.compile(r"\*\*Saving Throws:\*\*\s*([^\n]+)")


def map_class(record: dict) -> dict:
    """A class: never guessed. Open5e has no structured multiclass requirements or starting equipment (its equipment is
    prose packages), so a class is always unmappable; the reason lists everything that cannot be read, its saving
    throws included where its data and its text disagree."""
    _name(record)
    problems = []
    hit_die = record.get("hit_dice")
    if not (isinstance(hit_die, str) and re.fullmatch(r"[dD]\d+", hit_die)):
        problems.append(f"hit die: {hit_die!r}")
    saves = [_str(save.get("name")) or "" for save in record.get("saving_throws") or []]
    for feature in record.get("features") or []:
        if match := SAVES_IN_TEXT.search(feature.get("desc") or ""):
            in_text = [name.strip() for name in _AND.split(match[1].strip().rstrip("."))]
            if sorted(in_text) != sorted(saves):
                problems.append(f"saving throws: {', '.join(saves)} in its data, {', '.join(in_text)} in its text")
    if (record.get("caster_type") or "NONE") != "NONE":
        problems.append(f"spellcasting ({record['caster_type']}): no spells known or slots in its data")
    problems += ["multiclass requirements: not in Open5e's data", "starting equipment: prose packages only"]
    raise Unmappable("class mechanics not read without guessing: " + "; ".join(problems))


MAPPERS: dict[str, Callable[[dict], dict]] = {"spell": map_spell, "item": map_item, "feat": map_feat}


# --- shared helpers -----------------------------------------------------------


def _draft(name: str, text: str, data: dict) -> dict:
    """The editor's draft JSON, in English: `name_uk` and `text_uk` hold what the translation replaces."""
    return {"name_uk": name, "name_en": name, "text_uk": text, "data": data, "mechanics": None, "features": []}


def _name(record: dict) -> str:
    name = _str(record.get("name"))
    if not name:
        raise Unmappable("no name")
    return name


def _key(value: object) -> str | None:
    return _str(value.get("key")) if isinstance(value, dict) else None


def _key_of(value: object) -> str | None:
    """An Open5e reference: `{"key": …}` or the key itself (`subspecies_of` is a plain key)."""
    return _str(value) if isinstance(value, str) else _key(value)


def _str(value: object) -> str | None:
    return value.strip() or None if isinstance(value, str) else None


def _text(value: object) -> str:
    """Markdown as Open5e has it (HTML in it as Markdown): CRLF as LF, no trailing spaces on lines, at most one
    blank line in a row, none at either end."""
    if not isinstance(value, str):
        return ""
    text = html_to_markdown(value.replace("\r\n", "\n").replace("\r", "\n"))
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    text = THOUSANDS_SPACE.sub(",", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


#: Open5e's A5E texts write some thousands with a space after the comma («2, 000 pounds», «50, 000 gold»): joined
#: back. Only before a three-digit group starting with 0, which no list of numbers has.
THOUSANDS_SPACE = re.compile(r"(?<=\d), (?=0\d\d(?!\d))")


#: An HTML tag (`<` and a letter or `/`: `5 < 6` has none).
HTML_TAG = re.compile(r"</?[a-zA-Z][^>]*>")
_INLINE = {"strong": "**", "b": "**", "em": "*", "i": "*"}
_BLOCK = {"p", "div", "ul", "ol"}
_IGNORED = {"thead", "tbody", "span"}
_SPACES = re.compile(r"\s+")


def html_to_markdown(text: str) -> str:
    """The HTML some Open5e texts carry, as Markdown: headings, paragraphs, lists, bold and italic, line breaks,
    quotes and tables. Any other tag is `Unmappable` (never shown as raw HTML, never silently dropped). A text
    without tags comes back as it is."""
    if not HTML_TAG.search(text):
        return text
    converter = _HtmlToMarkdown()
    converter.feed(text)
    converter.close()
    return converter.markdown()


class _HtmlToMarkdown(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._out: list[str] = []
        self._table: list[list[str]] | None = None
        self._cell: list[str] | None = None
        self._quote: list[str] | None = None

    def markdown(self) -> str:
        return re.sub(r"\n{3,}", "\n\n", "".join(self._out)).strip()

    def _emit(self, text: str) -> None:
        if self._cell is not None:
            self._cell.append(text)
        elif self._quote is not None:
            self._quote.append(text)
        else:
            self._out.append(text)

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if level := _heading_level(tag):
            self._emit("\n\n" + "#" * level + " ")
        elif tag in _INLINE:
            self._emit(_INLINE[tag])
        elif tag == "br":
            self._emit("\n")
        elif tag == "li":
            self._emit("\n- ")
        elif tag in _BLOCK:
            self._emit("\n\n")
        elif tag == "blockquote":
            self._quote = []
        elif tag == "table":
            self._table = []
        elif tag == "tr" and self._table is not None:
            self._table.append([])
        elif tag in ("td", "th") and self._table:
            self._cell = []
        elif tag not in _IGNORED:
            raise Unmappable(f"unsupported HTML <{tag}>")

    def handle_startendtag(self, tag: str, attrs: list) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if _heading_level(tag) or tag in _BLOCK:
            self._emit("\n\n")
        elif tag in _INLINE:
            self._emit(_INLINE[tag])
        elif tag == "blockquote" and self._quote is not None:
            quoted = _SPACES.sub(" ", "".join(self._quote)).strip()
            self._quote = None
            self._emit(f"\n\n> {quoted}\n\n")
        elif tag in ("td", "th") and self._cell is not None and self._table:
            self._table[-1].append(_SPACES.sub(" ", "".join(self._cell)).strip().replace("|", "\\|"))
            self._cell = None
        elif tag == "table" and self._table is not None:
            rows = [row for row in self._table if row]
            self._table = None
            if rows:
                width = max(len(row) for row in rows)
                lines = [_table_row(rows[0], width), "|" + "---|" * width]
                lines += [_table_row(row, width) for row in rows[1:]]
                self._emit("\n\n" + "\n".join(lines) + "\n\n")

    def handle_data(self, data: str) -> None:
        if self._table is not None and self._cell is None:
            return  # the whitespace between a table's tags
        self._emit(data)


def _heading_level(tag: str) -> int:
    return int(tag[1]) if len(tag) == 2 and tag[0] == "h" and tag[1] in "123456" else 0


def _table_row(cells: list[str], width: int) -> str:
    return "| " + " | ".join([*cells, *[""] * (width - len(cells))]) + " |"


def _sentence(text: str) -> str | None:
    return text[:1].upper() + text[1:] if text else None


# --- documents and provenance -------------------------------------------------


@dataclass(frozen=True)
class Document:
    key: str
    title: str
    publisher: str
    authors: str
    game_system: str
    licenses: tuple[str, ...]

    @property
    def license(self) -> str | None:
        return entry_license(list(self.licenses))


def load_documents(raw_dir: Path) -> dict[str, Document]:
    found = read_json(raw_dir / "documents.json")
    assert isinstance(found, dict)
    return {
        key: Document(
            key=key,
            title=(raw.get("name") or raw.get("display_name") or key).strip(),
            publisher=((raw.get("publisher") or {}).get("name") or "").strip(),
            authors=AUTHORS.get(key, (raw.get("author") or "").strip()),
            game_system=((raw.get("gamesystem") or {}).get("key") or "").strip(),
            licenses=tuple(sorted(_key(item) or "" for item in raw.get("licenses") or [])),
        )
        for key, raw in found.items()
    }


def source_of(kind: Kind, record: dict, document: Document) -> dict:
    """The record's provenance, as the import command's `source` (its fields, in its order)."""
    source = {
        "document_key": document.key,
        "document_title": document.title,
        "publisher": document.publisher,
        "authors": document.authors,
        "game_system": document.game_system,
        "license": document.license,
        "url": record_url(kind, record["key"]),
    }
    assert tuple(source) == SOURCE_FIELDS
    return source


# --- the run ------------------------------------------------------------------


@dataclass
class Outcome:
    category: str
    document: str
    key: str
    name: str
    status: str = "mapped"
    reason: str = ""
    record: dict | None = field(default=None, repr=False)  # the batch record (mapped only)
    facts: str = ""  # what a duplicate's reason compares: level and school, type and rarity, prerequisite
    text: str = ""
    note: str = ""  # a mapped record sharing its name with another one: why it is imported all the same
    remark: str = ""  # a mapped record with something the reader should know (a spell table not read)
    # a mapped spell's classes: "v2", "v1" (Open5e v1's `dnd_class`), "v2+v1 paladin" or "" (none)
    classes_from: str = ""
    unknown_classes: tuple[str, ...] = ()  # v1's class words naming no dnd-sheet class (not taken)


def check_record(record: dict, contract: FormatContract, parents: dict[str, dict] | None = None) -> list[str]:
    """Why the import would refuse this batch record (its parser, the draft's size, the builder and the contract),
    or nothing. The record is checked as the import will take it (`as_imported`); `parents` are the batch records
    of this run by source key. A subspecies is built merged with its parent as the import will merge it: a parent
    of this run as its batch record builds (version 1, a new entry's), dnd's own species from the pinned copy."""
    try:
        built = _built(record, contract, parents or {})
    except ValueError as error:
        return [str(error)]
    if isinstance(built, list):
        return [f"{problem.path}: {problem.message_uk}" for problem in built]
    return []


def _built(record: dict, contract: FormatContract, parents: dict[str, dict], depth: int = 0) -> tuple | list[Problem]:
    """`build_records` of the batch record as imported, a subspecies merged with its parent (`_parent`)."""
    imported = as_imported(record)
    parsed = parse_record(imported)
    size = len(json.dumps(parsed.draft.to_json(), ensure_ascii=False).encode())
    if size > MAX_ENGLISH_BYTES:
        raise ValueError(
            f"the English draft takes {size} bytes, more than {MAX_ENGLISH_BYTES} (half the import's limit)"
        )
    parent = _parent(record, parsed.draft.data.get("subrace_of"), contract, parents, depth)
    entry_id = source_entry_id(imported["source_key"])
    return build_records(entry_id, parsed.category, parsed.draft, contract, parent)


def _parent(
    record: dict, ref: object, contract: FormatContract, parents: dict[str, dict], depth: int
) -> ParentSpecies | None:
    """The `ParentSpecies` a species' `subrace_of` names: its parent of this run (`parent_key`) as that one builds,
    version 1; else dnd's species of that key. None when there is none (or it does not build)."""
    if record.get("kind") != "species" or not isinstance(ref, str):
        return None
    key = record.get("parent_key")
    if key is None:
        return dnd_parent(ref)
    found = parents.get(key)
    if found is None or depth > 1:  # Open5e's subspecies are one level deep
        return None
    try:
        built = _built(found, contract, parents, depth + 1)
    except ValueError:
        return None
    if isinstance(built, list) or built[1] is None:
        return None
    compendium, mechanics = built
    return ParentSpecies(ref, mechanics, compendium["data"], 1)


def as_imported(record: dict) -> dict:
    """A copy of the batch record with what the import resolves resolved (`homebrew.imports.open5e.resolve`), ids as
    the import makes them for a new entry (`source_entry_id`): `parent_key` becomes the parent's entry (`data.class`
    of a subclass, `subrace_of` of a subspecies) and a wave-1 spell ref `{"open5e": key}` its `{"homebrew": id}`. A
    subspecies keeps its own numbers: the builder merges it with its parent (`check_record`)."""
    return resolve(record, source_entry_id)


def map_records(  # noqa: PLR0913 (the run's inputs, the last two optional)
    raw: dict[tuple[str, str], list[dict]],
    documents: dict[str, Document],
    dnd_names: dict[str, dict[str, str]],
    contract: FormatContract,
    v1_spells: dict[str, dict[str, dict | None]] | None = None,
    *,
    a5e_spells: dict[str, dict] | None = None,
    a5e_fill: dict[str, dict] | None = None,
) -> list[Outcome]:
    """Every fetched record's outcome. `raw`: records by (endpoint, document); `v1_spells`: Open5e v1's spells
    (`load_v1_spells`), where a spell v2 lists without classes takes them from; `a5e_spells`: the decisions on the
    A5E spells whose name dnd-sheet has (`load_a5e_spells`; none: all skipped); `a5e_fill`: what the A5E SRD gives
    the `a5e-ag` spells (`load_a5e_spell_fill`). Spells, items and feats first (their
    reprints settled), so a subclass's spells can name this run's wave-1 spells; within species and classes, the
    records with no parent first, so a subspecies or a subclass of a book class knows whether its parent is
    imported."""
    check_v1_books(raw, v1_spells or {})
    outcomes: list[Outcome] = []
    by_key: dict[str, Outcome] = {}
    book: SpellBook | None = None
    for kind in KINDS:
        if kind.category not in PINNED_NAME_KINDS and book is None:
            _hold(outcomes)
            _skip_duplicates(outcomes)
            book = SpellBook(wave1_spells(outcomes))
        records = [
            (document, record)
            for document in INCLUDED
            for record in sorted(raw.get((kind.endpoint, document), []), key=lambda r: r["key"])
        ]
        records.sort(key=lambda pair: _parent_of(kind, pair[1]) is not None)  # stable: parents first
        for document, record in records:
            context = Context(
                dnd_names, contract, book or SpellBook({}), by_key, v1_spells or {}, a5e_spells or {}, a5e_fill or {}
            )
            outcome = _map_one(kind, record, documents[document], context)
            if outcome.key in by_key:  # source keys must be unique across kinds: the entry id hashes it
                outcome.status, outcome.reason, outcome.record = (
                    "unmappable",
                    f"its key is also a {by_key[outcome.key].category}'s",
                    None,
                )
            by_key.setdefault(outcome.key, outcome)
            outcomes.append(outcome)
    _hold(outcomes)
    _skip_duplicates(outcomes)
    _drop_orphans(outcomes, by_key)
    return outcomes


def _hold(outcomes: list[Outcome]) -> None:
    """A mapped record `HELD_OUT` names is held out of the batches (before the reprint check, so it keeps no other
    record out, and before wave 1's spells are listed, so no subclass names a held spell); one that does not map
    keeps its own outcome."""
    for outcome in outcomes:
        if outcome.status == "mapped" and outcome.key in HELD_OUT:
            outcome.status, outcome.reason, outcome.record, outcome.note = "held", HELD_OUT[outcome.key], None, ""


def _drop_orphans(outcomes: list[Outcome], by_key: dict[str, Outcome]) -> None:
    """A mapped child whose parent ended up not imported (the last reprint check skipped it) is not imported either,
    nor its own children in turn."""
    changed = True
    while changed:
        changed = False
        for outcome in outcomes:
            parent = (outcome.record or {}).get("parent_key")
            if outcome.status != "mapped" or parent is None:
                continue
            if reason := _parent_missing(outcome.category, parent, by_key):
                outcome.status, outcome.reason, outcome.record, changed = "unmappable", reason, None, True


def wave1_spells(outcomes: Iterable[Outcome]) -> dict[str, str | None]:
    """This run's mapped spells (what the spell batches hold) by `normalise_name` of the English name; None for a
    name two of them share (a ref to it would be a guess)."""
    found: dict[str, str | None] = {}
    for outcome in outcomes:
        if outcome.category == "spell" and outcome.status == "mapped" and outcome.record is not None:
            name = normalise_name(outcome.record["draft"]["name_en"])
            found[name] = None if name in found else outcome.key
    return found


@dataclass(frozen=True)
class Context:
    """What mapping one record may consult: dnd-sheet's names, the contract, the spells a subclass may name, the
    outcomes so far by source key (a parent's), Open5e v1's spells of the taken books (`load_v1_spells`) and the
    decisions on the A5E spells whose name dnd-sheet has (`load_a5e_spells`) and what the A5E SRD gives the `a5e-ag`
    spells (`load_a5e_spell_fill`)."""

    dnd_names: dict[str, dict[str, str]]
    contract: FormatContract
    book: SpellBook
    outcomes: dict[str, Outcome]
    v1_spells: dict[str, dict[str, dict | None]] = field(default_factory=dict)
    a5e_spells: dict[str, dict] = field(default_factory=dict)
    a5e_fill: dict[str, dict] = field(default_factory=dict)


def _category(kind: Kind, record: dict) -> str:
    return CLASS if kind.endpoint == "classes" and not _key_of(record.get("subclass_of")) else kind.category


def _parent_of(kind: Kind, record: dict) -> str | None:
    """The Open5e key of the record's parent that this run maps too (a book species, a book class), or None."""
    if kind.endpoint == "species":
        return _key_of(record.get("subspecies_of"))
    parent = _key_of(record.get("subclass_of")) if kind.endpoint == "classes" else None
    return None if parent is None or SRD_CLASS.fullmatch(parent) else parent


def _map_one(kind: Kind, record: dict, document: Document, context: Context) -> Outcome:
    category = _category(kind, record)
    name = (record.get("name") or "").strip()
    outcome = Outcome(category, document.key, record["key"], name)
    suffix: str | None = ""
    if reason := _dnd_offers(kind, record) or _dnd_has(category, name, context.dnd_names.get(category, {})):
        suffix = _same_name_as_dnd(record, reason, context, outcome)
        if suffix is None:
            return outcome
    if document.license is None:
        outcome.status, outcome.reason = (
            "unmappable",
            f"the document's licenses {list(document.licenses)} are not open",
        )
        return outcome
    parent = _parent_of(kind, record)
    if parent is not None and (reason := _parent_missing(category, parent, context.outcomes)):
        outcome.status, outcome.reason = "unmappable", reason
        return outcome
    v1_class, outcome.remark = _v1_spell(category, record, context.v1_spells.get(document.key))
    fill = context.a5e_fill.get(record["key"]) if category == "spell" else None
    try:
        draft, parent = _drafted(
            category, with_pdf_fill(record, fill) if fill else record, document.key, context.book, v1_class
        )
    except Unmappable as error:
        outcome.status, outcome.reason = "unmappable", str(error)
        return outcome
    srd_classes = bool(fill and not draft["data"]["classes"] and fill.get("classes"))
    if srd_classes:
        draft["data"]["classes"] = sorted(fill["classes"])  # type: ignore[index]
    if suffix:
        draft = renamed(draft, suffix)
    batch_record = {
        "source_key": record["key"],
        "kind": category,
        "draft": draft,
        "source": source_of(kind, record, document),
    }
    if parent is not None:
        batch_record["parent_key"] = parent
    parents = {key: found.record for key, found in context.outcomes.items() if found.record is not None}
    problems = check_record(batch_record, context.contract, parents)
    if problems:
        outcome.status, outcome.reason = "unmappable", "; ".join(problems)
        return outcome
    outcome.record = batch_record
    if category == "subclass" and (tables := unread_spell_tables(record)):
        outcome.remark = "a spell table not read, left in the text: " + ", ".join(f"«{name}»" for name in tables)
    outcome.facts = _facts(category, draft["data"])
    outcome.text = draft["text_uk"]
    if category == "spell":
        _note_classes(outcome, draft["data"]["classes"], v1_class, v2_classes(record))
        if srd_classes:
            outcome.classes_from, outcome.unknown_classes = FROM_A5E_SRD, ()
    return outcome


def _same_name_as_dnd(record: dict, reason: str, context: Context, outcome: Outcome) -> str | None:
    """A record dnd-sheet already has (`reason`): the suffix it is imported under (an A5E background; an A5E spell
    whose rules `A5E_SPELL_DECISIONS` says differ; "" for a `SAME_NAME_AS_DND` record), the outcome's name and note
    set; or None, the outcome skipped (`skipped-dnd`, the decisions' reason added for an A5E spell)."""
    if outcome.category == "background" and outcome.document.startswith("a5e-"):
        outcome.name += A5E_RENAMED_SUFFIX
        outcome.note = f"{reason}: A5E's is another background, imported as «{outcome.name}»"
        return A5E_RENAMED_SUFFIX
    if outcome.category == "spell" and outcome.document == A5E_SPELLS_DOCUMENT:
        listed = context.a5e_spells.get(record["key"])
        if listed is None:
            logger.warning("%s: not in %s: skipped as dnd-sheet has the name", record["key"], A5E_SPELL_DECISIONS.name)
            outcome.status, outcome.reason = "skipped-dnd", reason
            return None
        if not listed["take"]:
            outcome.status, outcome.reason = "skipped-dnd", f"{reason}; {listed['reason']}"
            return None
        outcome.name += A5E_RENAMED_SUFFIX
        outcome.note = f"{reason}, but A5E's rules differ, imported as «{outcome.name}»: {listed['reason']}"
        return A5E_RENAMED_SUFFIX
    if record["key"] in SAME_NAME_AS_DND:
        outcome.note = f"{reason}, but this is another one: {SAME_NAME_AS_DND[record['key']]}"
        return ""
    outcome.status, outcome.reason = "skipped-dnd", reason
    return None


def _note_classes(outcome: Outcome, classes: list[str] | None, v1_class: str | None, v2_listed: list[str]) -> None:
    """Where a mapped spell's classes come from, and v1's class words it did not take (the report's; only for a spell
    v2 lists no classes for: v1's other words beside Paladin are not looked at there)."""
    if v2_listed:
        added = PALADIN_FROM_V1 in (classes or []) and PALADIN_FROM_V1 not in v2_listed
        outcome.classes_from = FROM_V2_AND_V1_PALADIN if added else "v2"
        return
    outcome.classes_from = ("v1" if v1_class else "v2") if classes else ""
    outcome.unknown_classes = tuple(v1_classes(v1_class)[1]) if v1_class else ()


def _v1_spell(category: str, record: dict, v1_spells: dict[str, dict | None] | None) -> tuple[str | None, str]:
    """Open5e v1's `dnd_class` for a spell (for one v2 lists classes for, only its Paladin is taken): v1's spell of
    the same book with the same `normalise_name`, level and school (`v1_spells`: the book's, `load_v1_spells`, None
    when v1 has no list for the book), or None; and, for a spell v2 lists no classes for, a remark when v1's list has
    no spell of the name (so a change in v1's data shows), a v1 spell has the name but is not this spell (another
    level or school), or two v1 spells share the name (which one would be a guess)."""
    if category != "spell" or v1_spells is None:
        return None, ""
    listed = bool(v2_classes(record))  # v2 has classes: v1 only adds Paladin (`map_spell`), no remark either way
    name = normalise_name(_name(record))
    if name not in v1_spells:
        return None, "" if listed else "no Open5e v1 spell of the name in this book: no classes taken from v1"
    found = v1_spells[name]
    if found is None:
        return None, "" if listed else "two Open5e v1 spells of this book have the name: no classes taken from v1"
    if found.get("level_int") != record.get("level"):
        levels = f"level {found.get('level_int')}, not {record.get('level')}"
        return None, "" if listed else f"Open5e v1's spell of the name is {levels}: its classes not taken"
    school, v1_school = _key(record.get("school")), str(found.get("school") or "").strip().casefold()
    if v1_school != school:
        schools = f"{v1_school or 'of no school'}, not {school}"
        return None, "" if listed else f"Open5e v1's spell of the name is {schools}: its classes not taken"
    return (found.get("dnd_class") or "").strip() or None, ""


def check_v1_books(raw: dict[tuple[str, str], list[dict]], v1_spells: dict[str, dict[str, dict | None]]) -> None:
    """`V1BookMismatch` unless, for each document Open5e v1's spells were fetched for, at least `V1_MATCH_RATIO` of the
    v2 book's spells (by `normalise_name` and level) are among v1's: v1's classes are taken only from the same book."""
    for document, by_name in v1_spells.items():
        v2 = {(normalise_name(_name(r)), r.get("level")) for r in raw.get(("spells", document), [])}
        if not v2:
            continue
        v1 = {(name, spell.get("level_int")) for name, spell in by_name.items() if spell is not None}
        found = len(v2 & v1)
        if found < V1_MATCH_RATIO * len(v2):
            raise V1BookMismatch(
                f"{document}: {found} of {len(v2)} v2 spells are in Open5e v1's list for it (by name and level), "
                f"under {V1_MATCH_RATIO:.0%}: not the same book (`V1_DOCUMENTS`)"
            )


def _drafted(
    category: str, record: dict, document: str, book: SpellBook, v1_class: str | None = None
) -> tuple[dict, str | None]:
    """The record's draft and the Open5e key of its parent of this run (a species' or a subclass'), or `Unmappable`.
    `v1_class`: a spell's classes from Open5e v1 (`_v1_spell`)."""
    if category == "species":
        return map_species(record)
    if category == "subclass":
        return map_subclass(record, book)
    if category == CLASS:
        return map_class(record), None
    if category == "background":
        return map_background(record, document), None
    if category == "spell":
        return map_spell(record, v1_class), None
    return MAPPERS[category](record), None


def _dnd_offers(kind: Kind, record: dict) -> str | None:
    """Why dnd-sheet already offers this record under another name (an Open5e Original, the PHB's Stout Halfling, a
    people dnd-sheet has as a species, with its subspecies), or None."""
    if record["key"] in DND_HAS:
        return DND_HAS[record["key"]]
    if kind.endpoint == "classes" and (match := ORIGINAL.match(record.get("desc") or "")):
        return f"an Open5e Original re-creating a subclass dnd-sheet has («{' '.join(match[1].split())}»)"
    if kind.endpoint == "species":
        if record["key"] in DND_PEOPLE:
            return f"dnd-sheet offers this people as its species «{DND_PEOPLE[record['key']]}»"
        parent = _key_of(record.get("subspecies_of"))
        if parent in DND_PEOPLE:
            return f"a subspecies of `{parent}`: dnd-sheet offers that people as its species «{DND_PEOPLE[parent]}»"
    return None


def _parent_missing(category: str, parent: str, outcomes: dict[str, Outcome]) -> str | None:
    """Why the record's parent will not be there for the import to resolve, or None."""
    what = "class" if category == "subclass" else "parent"
    found = outcomes.get(parent)
    if found is None:
        return f"its {what} `{parent}` is in none of the taken documents"
    if found.status != "mapped":
        return f"its {what} `{parent}` is not imported: {found.reason}"
    return None


_SRD_BOOK_NAMES = {normalise_name(srd): book for srd, book in SRD_SPELL_NAMES.items()}


def _dnd_has(category: str, name: str, dnd_names: dict[str, str]) -> str | None:
    """Why dnd-sheet already has this name (as it is, written split or joined differently, or a spell under its
    handbook name), or None. `dnd_names`: by `normalise_name` and by `compact_name`."""
    if not name:
        return None
    if found := dnd_names.get(normalise_name(name)) or dnd_names.get(compact_name(name)):
        return f"dnd-sheet has a {category} named '{found}'"
    if category == CLASS and dnd_class(name.casefold()):
        return f"dnd-sheet has a class named '{name}'"
    book_name = _SRD_BOOK_NAMES.get(normalise_name(name)) if category == "spell" else None
    if book_name and (found := dnd_names.get(normalise_name(book_name))):
        return f"dnd-sheet has a spell named '{found}' (the SRD calls it '{name}')"
    return None


def _facts(category: str, data: dict) -> str:
    if category == "spell":
        return f"level {data['level']} {data['school']}"
    if category == "item":
        return f"{data['item_type']}, {data['rarity']}"
    if category == "species":
        return f"size {data['size']}, speed {data['speed']}"
    if category in ("subclass", CLASS):
        return f"class {data.get('class')}"
    if category == "background":
        return f"feature {data['feature']}"
    return f"prerequisite {data['prerequisite']}"


def _skip_duplicates(outcomes: list[Outcome]) -> None:
    """Of the mapped records with the same kind and name (`compact_name`), a reprint is imported once: a record
    whose text is at least `REPRINT_RATIO` alike to a kept one's and whose key facts agree is skipped. The kept one
    is the first document in `INCLUDED` (then the smaller key). Records that only share the name are all imported,
    each noted for the report."""
    groups: dict[tuple[str, str], list[Outcome]] = defaultdict(list)
    for outcome in outcomes:
        if outcome.status == "mapped":
            groups[outcome.category, compact_name(outcome.name)].append(outcome)
    for group in groups.values():
        if len(group) < 2:
            continue
        group.sort(key=lambda o: (INCLUDED.index(o.document), o.key))
        kept: list[Outcome] = []
        for other in group:
            original = next((o for o in kept if _reprint(o, other)), None)
            if original is None:
                kept.append(other)
                continue
            other.status, other.record = "skipped-dup", None
            other.reason = (
                f"a reprint of `{original.key}` ({original.document}), kept there: "
                f"texts {_alike(original, other)}% alike, {other.facts}"
            )
        if len(kept) > 1:
            for outcome in kept:
                outcome.note = "same name, different content: " + "; ".join(
                    f"`{o.key}` ({o.document}, {o.facts}; texts {_alike(outcome, o)}% alike)"
                    for o in kept
                    if o is not outcome
                )


def _reprint(original: Outcome, other: Outcome) -> bool:
    return other.facts == original.facts and _alike(original, other) >= round(100 * REPRINT_RATIO)


def _alike(one: Outcome, other: Outcome) -> int:
    """How alike two texts are, in whole percent (`difflib`'s ratio)."""
    return round(100 * difflib.SequenceMatcher(None, one.text, other.text, autojunk=False).ratio())


def load_raw(raw_dir: Path) -> dict[tuple[str, str], list[dict]]:
    found: dict[tuple[str, str], list[dict]] = {}
    for kind in KINDS:
        for document in INCLUDED:
            path = raw_dir / kind.endpoint / f"{document}.json"
            if path.exists():
                content = read_json(path)
                assert isinstance(content, dict)
                found[kind.endpoint, document] = content["results"]
    return found


def load_v1_spells(raw_dir: Path) -> dict[str, dict[str, dict | None]]:
    """Open5e v1's spells fetch wrote (`<V1_SPELLS>/<document>.json`), per taken (v2) document by `normalise_name`;
    None for a name two of them share. Empty when fetch wrote none."""
    found: dict[str, dict[str, dict | None]] = {}
    for document in INCLUDED:
        path = raw_dir / V1_SPELLS / f"{document}.json"
        if not path.exists():
            continue
        content = read_json(path)
        assert isinstance(content, dict)
        by_name: dict[str, dict | None] = {}
        for spell in content["results"]:
            name = normalise_name(spell.get("name") or "")
            by_name[name] = None if name in by_name else spell
        found[document] = by_name
    return found


def load_a5e_spells(path: Path = A5E_SPELL_DECISIONS) -> dict[str, dict]:
    """The decisions on the A5E spells whose name dnd-sheet has (`A5E_SPELL_DECISIONS`): Open5e key → `name`, `take`,
    `reason`. None when the file is missing (every such spell is then skipped, each with a warning)."""
    if not path.exists():
        return {}
    content = read_json(path)
    assert isinstance(content, dict)
    for key, decision in content.items():
        if not isinstance(decision, dict) or not isinstance(decision.get("take"), bool):
            raise ValueError(f"{path.name}: {key}: no `take` true or false")
        if not isinstance(decision.get("reason"), str) or not decision["reason"].strip():
            raise ValueError(f"{path.name}: {key}: no `reason`")
    return content


def load_a5e_spell_fill(path: Path = A5E_SPELL_FILL) -> dict[str, dict]:
    """What the A5E SRD gives the `a5e-ag` spells (`A5E_SPELL_FILL`): Open5e key → its fields. None when the file is
    missing (the spells are then mapped as Open5e has them)."""
    if not path.exists():
        return {}
    content = read_json(path)
    assert isinstance(content, dict)
    return content


def load_dnd_names(path: Path) -> tuple[dict[str, dict[str, str]], str]:
    """dnd-sheet's English names per kind (by `normalise_name` and by `compact_name` → as dnd-sheet spells it; the
    first in sorted order when several spellings normalise alike) and the dnd-sheet commit they were taken at:
    spells, items and feats from `path` (`tools.open5e.dnd`), species and subclasses from the pinned dnd reference."""
    content = read_json(path)
    assert isinstance(content, dict)
    found = {category: content.get(category, []) for category in PINNED_NAME_KINDS}
    found |= {category: [en for _, en in dnd_names(category)] for category in ("species", "subclass")}
    names: dict[str, dict[str, str]] = {}
    for category, listed in found.items():
        names[category] = {}
        for name in sorted(listed):
            names[category].setdefault(normalise_name(name), name)
            names[category].setdefault(compact_name(name), name)
    return names, str(content.get("dnd_sheet_commit", "?"))


def write_batches(
    out_dir: Path, outcomes: Iterable[Outcome], owned: Collection[tuple[str, str]] | None = None
) -> list[Path]:
    """The mapped records as batch files; English batches no longer written are removed. The files written.

    `owned`: the (kind, document) pairs whose batches this run writes, so whose stale batches it removes; by default
    every pair but `PARSED_BATCHES`, whose batches another tool writes (`tools.a5esrd` passes its own). A record of a
    pair the run does not own is refused (`ValueError`): two tools never write one batch.

    A batch's records stay in it (a batch may be translated, its `.uk.json` matched to it by `source_key`): a record
    already in a `<document>-NNN.en.json` of its kind is written to that file again, one no longer mapped leaves it,
    and a file left empty is removed. A record in none of them (a new one) goes to new files after the document's
    last one, at most `BATCH_SIZE` (`BATCH_SIZES`) a file, even where it sorts before them or a batch has room. With
    no batches yet this is the plain split: sorted by `source_key`, so the same input gives the same bytes; a re-run
    over its own output too. Within a file the records are sorted by `source_key`."""

    def owns(category: str, document: str | None) -> bool:
        pair = (category, document or "")
        return pair not in PARSED_BATCHES if owned is None else pair in owned

    by_kind: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for outcome in outcomes:
        if outcome.status == "mapped" and outcome.record is not None:
            if not owns(outcome.category, outcome.document):
                raise ValueError(f"{outcome.key}: {outcome.category} batches of {outcome.document} are another tool's")
            by_kind[outcome.category, outcome.document].append(outcome.record)
    placed, last = _batch_membership(out_dir)
    files: dict[Path, list[dict]] = defaultdict(list)
    for (category, document), records in sorted(by_kind.items()):
        records.sort(key=lambda r: r["source_key"])
        new = []
        for record in records:
            path = placed.get((category, document, record["source_key"]))
            if path is None:
                new.append(record)
            else:
                files[path].append(record)
        size = BATCH_SIZES.get(category, BATCH_SIZE)
        after = last.get((category, document), 0)
        for start in range(0, len(new), size):
            path = out_dir / category / f"{document}-{after + start // size + 1:03d}.en.json"
            files[path] = new[start : start + size]
    written: list[Path] = []
    for path in sorted(files):
        write_json(path, {"records": files[path]})
        written.append(path)
    for category in CATEGORIES:
        for stale in sorted((out_dir / category).glob("*.en.json")):
            match = _BATCH_NAME.fullmatch(stale.name)
            document = match["document"] if match else None
            if stale not in files and owns(category, document):
                stale.unlink()
    return written


_BATCH_NAME = re.compile(r"(?P<document>.+)-(?P<number>\d{3})\.en\.json")


def _batch_membership(out_dir: Path) -> tuple[dict[tuple[str, str, str], Path], dict[tuple[str, str], int]]:
    """What the English batches under `out_dir` hold: the file of each (kind, document, source key), and each (kind,
    document)'s last batch number (an emptied file's too, so a new file never takes the name of a removed one whose
    translation may still lie beside it)."""
    placed: dict[tuple[str, str, str], Path] = {}
    last: dict[tuple[str, str], int] = {}
    for category in CATEGORIES:
        for path in sorted((out_dir / category).glob("*.en.json")):
            match = _BATCH_NAME.fullmatch(path.name)
            if match is None:
                continue
            document = match["document"]
            last[category, document] = max(last.get((category, document), 0), int(match["number"]))
            content = read_json(path)
            records = content.get("records", []) if isinstance(content, dict) else []
            for record in records:
                if isinstance(record, dict) and isinstance(record.get("source_key"), str):
                    placed.setdefault((category, document, record["source_key"]), path)
    return placed, last


def report(
    outcomes: Sequence[Outcome],
    dnd_commit: str,
    batches: Sequence[Path],
    documents: dict[str, Document] | None = None,
) -> str:
    counts: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for outcome in outcomes:
        counts[outcome.document, outcome.category][outcome.status] += 1
    head = "| Document | Kind | Fetched | Mapped | Skipped (dnd-sheet) | Skipped (duplicate) | Unmappable | Held out |"
    lines = [
        "# Open5e import: mapping report",
        "",
        "Written by `uv run python -m tools.open5e.map` from the records `tools.open5e.fetch` took from",
        f"https://api.open5e.com/v2/; dnd-sheet names at dnd-sheet `{dnd_commit}` (`tools/open5e/dnd_names/`).",
        "Do not edit: run the mapper again.",
        "",
        "## Counts",
        "",
        head,
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for category in CATEGORIES:
        for document in INCLUDED:
            row = counts.get((document, category))
            if row:
                lines.append(_count_row(document, category, row))
    for category in CATEGORIES:
        total = sum((row for (_, found), row in counts.items() if found == category), Counter())
        lines.append(_count_row("**all**", f"**{category}**", total, bold=True))
    lines += ["", f"## Batches ({len(batches)} files)", ""]
    per_dir = Counter(path.parent.name for path in batches)
    lines += [f"- `content/open5e/{category}/`: {per_dir.get(category, 0)}" for category in CATEGORIES]
    sections = (
        ("skipped-dnd", "Skipped: dnd-sheet already has it"),
        ("skipped-dup", "Skipped: the same name in another taken document"),
        ("unmappable", "Unmappable"),
        ("held", "Held out until the owner decides"),
    )
    for status, title in sections:
        found = [outcome for outcome in outcomes if outcome.status == status]
        _list_section(lines, title, found, lambda o: o.reason)
    noted = [outcome for outcome in outcomes if outcome.status == "mapped" and outcome.note]
    _list_section(lines, "Imported although the name is shared (each keeps its own name)", noted, lambda o: o.note)
    remarked = [outcome for outcome in outcomes if outcome.status == "mapped" and outcome.remark]
    _list_section(lines, "Imported with a remark", remarked, lambda o: o.remark)
    _spell_classes_section(lines, outcomes)
    _authors_section(lines, outcomes, documents or {})
    return "\n".join(lines) + "\n"


def _spell_classes_section(lines: list[str], outcomes: Sequence[Outcome]) -> None:
    """Where the imported spells' classes come from, per document, and v1's class words not taken."""
    spells = [o for o in outcomes if o.category == "spell" and o.status == "mapped"]
    lines += [
        "",
        "## Spell classes from Open5e v1",
        "",
        "A spell's classes are Open5e v2's `classes`; where v2 lists none, Open5e v1's `dnd_class`",
        "(https://api.open5e.com/v1/spells/) of the same spell (the same name and level) of the same book",
        "(`V1_DOCUMENTS`, `common.py`) gives them. Where v2 lists classes but not Paladin and v1's `dnd_class` names",
        "it, Paladin is added to v2's (v2's lists come from a v1 field with no paladin list); no other v1 class is",
        "taken there. A5E's Herald is the Paladin (`CLASS_COUNTERPARTS`). Where neither gives classes, an `a5e-ag`",
        "spell takes them from the A5E SRD's own class line (`A5E_SPELL_FILL`). Nothing else gives classes: none",
        "either way, none on the card.",
        "",
        "| Document | Spells | Classes from v2 | v2 and Paladin from v1 | Classes from v1 | Classes from the A5E SRD "
        "| No classes |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for document in INCLUDED:
        found = Counter(o.classes_from for o in spells if o.document == document)
        if found:
            counts = (
                *(sum(found.values()), found["v2"], found[FROM_V2_AND_V1_PALADIN], found["v1"]),
                *(found[FROM_A5E_SRD], found[""]),
            )
            lines.append(f"| {document} | " + " | ".join(str(count) for count in counts) + " |")
    unknown: dict[str, list[str]] = defaultdict(list)
    for outcome in sorted(spells, key=lambda o: o.key):
        for word in outcome.unknown_classes:
            unknown[word].append(outcome.key)
    lines += ["", f"### Class words v1 names that are no dnd-sheet class (not taken: {len(unknown)})", ""]
    lines += [f"- {word}: " + ", ".join(f"`{key}`" for key in keys) for word, keys in sorted(unknown.items())]
    if not unknown:
        lines.append("None.")


def _authors_section(lines: list[str], outcomes: Sequence[Outcome], documents: dict[str, Document]) -> None:
    """The authors the cards show per document in the batches, and how the source text is kept."""
    used = sorted({o.document for o in outcomes if o.status == "mapped"}, key=INCLUDED.index)
    lines += [
        "",
        "## Authors and source text",
        "",
        "Authors as the cards show them: Open5e's, or `AUTHORS` (`common.py`) where the document's own notice",
        "(`translation/licenses/<document>.md`) says otherwise:",
        "",
    ]
    for key in used:
        if (document := documents.get(key)) is not None:
            fixed = " (`AUTHORS`)" if key in AUTHORS else ""
            lines.append(f"- {key}: {document.authors or '(none)'}{fixed}")
    lines += [
        "",
        "Source text is kept verbatim, its typos and stray characters included (e.g. «modifications:g» in",
        "`spells-that-dont-suck_reanimation`): the translation leaves such slips out rather than translating them.",
    ]


def _list_section(lines: list[str], title: str, found: list[Outcome], why: Callable[[Outcome], str]) -> None:
    lines += ["", f"## {title} ({len(found)})", ""]
    if not found:
        lines.append("None.")
    for category in CATEGORIES:
        of_kind = [outcome for outcome in found if outcome.category == category]
        if of_kind:
            lines += [f"### {category} ({len(of_kind)})", ""]
            lines += [f"- `{o.key}` {o.name}: {why(o)}" for o in sorted(of_kind, key=lambda o: o.key)]
            lines.append("")
    if lines[-1] == "":
        lines.pop()


def _count_row(document: str, kind: str, row: Counter, *, bold: bool = False) -> str:
    values = [sum(row.values()), *(row.get(status, 0) for status in STATUSES)]
    cells = [f"**{value}**" if bold else str(value) for value in values]
    return f"| {document} | {kind} | " + " | ".join(cells) + " |"


def run_map(
    raw_dir: Path,
    out_dir: Path,
    dnd_names_path: Path = DND_NAMES,
    a5e_spells_path: Path = A5E_SPELL_DECISIONS,
    a5e_fill_path: Path = A5E_SPELL_FILL,
) -> list[Outcome]:
    """Maps everything fetched under `raw_dir`, writes the batches and `report.md` under `out_dir`."""
    contract = JsonFormatContract.load(repo_contract_dir())
    dnd_names, dnd_commit = load_dnd_names(dnd_names_path)
    documents = load_documents(raw_dir)
    a5e_spells = load_a5e_spells(a5e_spells_path)
    outcomes = map_records(
        load_raw(raw_dir),
        documents,
        dnd_names,
        contract,
        load_v1_spells(raw_dir),
        a5e_spells=a5e_spells,
        a5e_fill=load_a5e_spell_fill(a5e_fill_path),
    )
    batches = write_batches(out_dir, outcomes)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.md").write_bytes(report(outcomes, dnd_commit, batches, documents).encode("utf-8"))
    return outcomes


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.open5e.map", description=__doc__.split("\n")[0])
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR, help="what fetch wrote (default: var/open5e/raw)")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR, help="where to write (default: content/open5e)")
    parser.add_argument("--dnd-names", type=Path, default=DND_NAMES, help="dnd-sheet's names (tools/open5e/dnd_names)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if not (args.raw_dir / "documents.json").exists():
        logger.error("%s has no documents.json: run `python -m tools.open5e.fetch` first", args.raw_dir)
        return 1
    try:
        outcomes = run_map(args.raw_dir, args.out_dir, args.dnd_names)
    except V1BookMismatch as error:
        logger.error("map failed: %s", error)
        return 1
    tally = Counter((o.category, o.status) for o in outcomes)
    for category in CATEGORIES:
        logger.info("%s: %s", category, ", ".join(f"{s} {tally.get((category, s), 0)}" for s in STATUSES))
    logger.info("written to %s (report.md)", args.out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
