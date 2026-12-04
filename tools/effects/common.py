"""What the effects tools share: the overlay's paths, dnd's keys as the pinned contract lists them, the spells an
effect may name, how numbers and dice are written, and how a background's benefit lines are read back from its text."""

import functools
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from homebrew.authoring.domain.dnd_reference import dnd_spells
from tools.open5e.backgrounds import BackgroundReading, apply_fixes, read_benefits
from tools.open5e.common import OUT_DIR, REPO, SRD_SPELL_NAMES, normalise_name, read_json

#: The pinned contract: shapes, enums and bounds of `effects`, `item_base` and `magic_bonus`.
SCHEMA = REPO / "contract" / "effects.schema.json"
#: The English batches the parser reads, and the overlay it writes next to each.
EN_SUFFIX = ".en.json"
OVERLAY_SUFFIX = ".effects.json"
#: The kinds whose batches carry effects and have a parser fixture (`tests/tools/fixtures/effects/`); spells have none
#: (owner's decision 2). Backgrounds carry them too: their tests map synthetic batches from Open5e's records.
KINDS = ("item", "feat", "subclass", "species")
#: Wave-1 homebrew spells an effect may name by their Open5e key (`{"open5e": key}`, the import resolves it).
SPELL_DIR = OUT_DIR / "spell"

ABILITIES = {
    "strength": "str",
    "dexterity": "dex",
    "constitution": "con",
    "intelligence": "int",
    "wisdom": "wis",
    "charisma": "cha",
}
NUMBER_WORDS = {
    "a": 1,
    "an": 1,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}
#: A background's benefit heading, as the mapper writes it (`**<Open5e benefit name>:** <desc>`), → the benefit's
#: Open5e type (ruling R1). Other headings (features, Adventures and Advancement, Connection and Memento, Suggested
#: Characteristics, Choice by the book) are no benefit the reader reads.
BENEFIT_HEADINGS = {
    "Ability Score Increases": "ability_score",
    "Ability Score Increase": "ability_score",
    "Ability Scores": "ability_score",
    "Skill Proficiencies": "skill_proficiency",
    "Tool Proficiencies": "tool_proficiency",
    "Tool Proficiency": "tool_proficiency",
    "Languages": "language",
    "Equipment": "equipment",
    "Suggested Equipment": "equipment",
}
#: The benefit types an effect comes of: narrowed choices and A5E's ability increase (equipment is dnd's field).
GRANTING_BENEFITS = ("skill_proficiency", "tool_proficiency", "language", "ability_score")
#: Where a paragraph with a bold heading starts: the text's start or a blank line; the heading ends at a space, a line
#: break or the text's end.
_HEADING = re.compile(r"(?:^|\n\n)\*\*(?P<name>[^*\n]+?):\*\*(?=\s|$)")
_DICE = re.compile(r"(\d+)\s*d\s*(\d+)(?:\s*([+-])\s*(\d+))?")


def overlay_path(batch: Path) -> Path:
    """`<doc>-NNN.effects.json` next to `<doc>-NNN.en.json`."""
    if not batch.name.endswith(EN_SUFFIX):
        raise ValueError(f"{batch}: not an English batch (*{EN_SUFFIX})")
    return batch.with_name(batch.name[: -len(EN_SUFFIX)] + OVERLAY_SUFFIX)


@functools.cache
def schema() -> dict:
    return json.loads(SCHEMA.read_text(encoding="utf-8"))


def _defs() -> dict:
    return schema()["$defs"]


@functools.cache
def enum(name: str) -> tuple[str, ...]:
    """A plain enum of the schema's `$defs` (`damage`, `condition`, `ability`)."""
    return tuple(_defs()[name]["enum"])


@functools.cache
def proficiency_keys(category: str) -> tuple[str, ...]:
    """The keys a `proficiency` grant of `category` (`skill`, `save`, `armor`, `weapon`, `tool`, `language`) takes:
    dnd's keys only (a language may also be an own one, `{"custom": …}`, since dnd 528a87b: `items.oneOf`)."""
    for rule in _defs()["grant_proficiency"]["allOf"]:
        if rule["if"]["properties"]["category"]["const"] == category:
            return tuple(_enum_of(rule["then"]["properties"]["keys"]["items"]))
    raise ValueError(f"unknown proficiency category {category!r}")


def _enum_of(schema: dict) -> list:
    """The `enum` of a schema, or of the first `oneOf` branch that has one."""
    if "enum" in schema:
        return list(schema["enum"])
    return next(list(branch["enum"]) for branch in schema.get("oneOf", ()) if "enum" in branch)


@functools.cache
def item_base_keys(kind: str) -> tuple[str, ...]:
    """The keys an `item_base` of `kind` (`armor`, `weapon`, `ammunition`) takes."""
    for rule in _defs()["item_base"]["allOf"]:
        if rule["if"]["properties"]["kind"]["const"] == kind:
            key = rule["then"]["properties"]["key"]
            return tuple(key.get("enum") or [key["const"]])
    raise ValueError(f"unknown item_base kind {kind!r}")


@functools.cache
def bonus_targets() -> frozenset[str]:
    return frozenset(_defs()["grant_bonus"]["properties"]["target"]["enum"])


@functools.cache
def skill_names() -> dict[str, str]:
    """A skill's English name, lowercase (`sleight of hand`) → its key (`sleight_of_hand`)."""
    return {key.replace("_", " "): key for key in proficiency_keys("skill")}


def dice(text: str) -> str | None:
    """Dice as the contract writes them (`1d6 + 1` → `1d6+1`), or None when the text is no valid dice."""
    match = _DICE.fullmatch(text.strip())
    if match is None:
        return None
    count, sides, sign, add = match.groups()
    value = f"{int(count)}d{int(sides)}" + (f"{sign}{int(add)}" if sign else "")
    return value if re.fullmatch(_defs()["dice"]["pattern"], value) else None


def number(word: str) -> int | None:
    """A count written in digits or in words (`3`, `three`, `a`), or None."""
    word = word.strip().lower()
    if word.isdecimal():
        return int(word)
    return NUMBER_WORDS.get(word)


@dataclass(frozen=True)
class SpellIndex:
    """The spells an effect may name, by normalised English name: dnd's (`{"name_en": …}`, its own spelling) and the
    wave-1 homebrew spells with a Ukrainian record (`{"open5e": <source_key>}`, which the import resolves to the
    entry's id; an English-only spell is never imported, so `check` refuses a ref to it). dnd's spell wins when both
    have the name; the SRD's names of dnd's spells (`Acid Arrow`) are dnd's too."""

    dnd: dict[str, str] = field(default_factory=dict)
    open5e: dict[str, str] = field(default_factory=dict)

    def ref(self, name: str, *, starred: bool = False) -> dict | None:
        """The ref of a spell by name; a starred name («frostbite*», the books' mark of a Deep Magic spell) is only a
        wave-1 spell, never dnd's spell of the same name."""
        key = normalise_name(name)
        if starred:
            return {"open5e": self.open5e[key]} if key in self.open5e else None
        if key in self.dnd:
            return {"name_en": self.dnd[key]}
        if key in self.open5e:
            return {"open5e": self.open5e[key]}
        return None

    @property
    def longest(self) -> int:
        """The most words a known spell name has."""
        names = [*self.dnd, *self.open5e]
        return max((len(name.split()) for name in names), default=1)


@functools.cache
def spell_index(spell_dir: Path = SPELL_DIR) -> SpellIndex:
    dnd: dict[str, str] = {}
    for _, name_en in dnd_spells():
        dnd.setdefault(normalise_name(name_en), name_en)
    for srd, name_en in SRD_SPELL_NAMES.items():
        if normalise_name(name_en) in dnd:
            dnd.setdefault(normalise_name(srd), dnd[normalise_name(name_en)])
    open5e: dict[str, str] = {}
    translated = translated_spell_keys(spell_dir)
    for path in sorted(spell_dir.glob(f"*{EN_SUFFIX}")):
        for record in read_json(path)["records"]:
            if record["source_key"] in translated:  # not yet translated (deepmx, wz, kp in 2026-12): no ref, a note
                open5e.setdefault(normalise_name(record["draft"]["name_en"]), record["source_key"])
    return SpellIndex(dnd, open5e)


@functools.cache
def wave1_spell_keys(spell_dir: Path = SPELL_DIR) -> frozenset[str]:
    """The source keys of the wave-1 homebrew spells (`content/open5e/spell`): what `{"open5e": key}` may name."""
    paths = sorted(spell_dir.glob(f"*{EN_SUFFIX}"))
    return frozenset(record["source_key"] for path in paths for record in read_json(path)["records"])


@functools.cache
def translated_spell_keys(spell_dir: Path = SPELL_DIR) -> frozenset[str]:
    """The source keys of the wave-1 spells with a Ukrainian record (`content/open5e/spell/*.uk.json`): the ones the
    import takes, so the only ones an `{"open5e": key}` the import resolves can name."""
    paths = sorted(spell_dir.glob("*.uk.json"))
    return frozenset(record["source_key"] for path in paths for record in read_json(path)["records"])


@functools.cache
def dnd_spell_names() -> frozenset[str]:
    """dnd's spells by their English name, as dnd spells it: what `{"name_en": …}` may name."""
    return frozenset(name_en for _, name_en in dnd_spells())


def background_benefits(text: str) -> list[dict]:
    """The benefits of a background's English text (`map_background` writes each as its own paragraph,
    `**<Open5e benefit name>:** <desc>`): `{"type", "name", "desc"}` of every heading `BENEFIT_HEADINGS` knows, in
    text order. A benefit's desc runs to the next heading paragraph (a known one or not)."""
    headings = list(_HEADING.finditer(text))
    found = []
    for index, heading in enumerate(headings):
        kind = BENEFIT_HEADINGS.get(heading["name"])
        if kind is None:
            continue
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        found.append({"type": kind, "name": heading["name"], "desc": text[heading.end() : end].strip()})
    return found


def background_reading(record: dict) -> BackgroundReading:
    """What a background batch record's benefit lines grant, read as the mapper read them: `read_benefits` over the
    lines of its English text (equipment left out: it grants no effect), A5E's reading when its document is A5E's,
    then the record's `BACKGROUND_FIXES`."""
    draft = record.get("draft") or {}
    source = record.get("source") or {}
    a5e = str(source.get("document_key") or "").startswith("a5e")
    lines = background_benefits(draft.get("text_uk") or "")
    benefits = [benefit for benefit in lines if benefit["type"] in GRANTING_BENEFITS]
    return apply_fixes(record.get("source_key") or "", read_benefits(benefits, a5e=a5e))
