"""`uv run python -m tools.a5esrd.spell_dedupe --dnd-sheet ../dnd-sheet`: the A5E Adventurer's Guide spells (Open5e
`a5e-ag`) whose English name dnd-sheet has, compared with dnd-sheet's spell by mechanics.

The owner's rule (2026-12-04, items; 2026-12-05, spells): «дуплікати з незначними правками — не додаємо». An `a5e-ag`
spell whose name dnd-sheet has (as the Open5e mapper finds it: `tools.open5e.map._dnd_has`, the SRD's renamed spells
included) is the same spell when its mechanics are dnd-sheet's: level, school, casting time, range, components (a
letters V, S, M), duration, concentration, ritual, and what the text names
(`tools.a5esrd.dedupe.mechanics` with `SPELL_EFFECTS`: saving throws, spell attacks, dice, damage types, conditions,
effects, numbers) with the higher-levels text. Same → not taken; really different rules → taken by the Open5e mapper
as «<Name> (A5E)». Wording, flavour, A5E's «rare spell» flag and its class lists do not count; A5E's names for
exhaustion (fatigue, strife) and its expertise die where the effect is otherwise the same are minor edits.

The token comparison is triage: every spell it calls different was read by hand against dnd-sheet's text, and the
ruling is in `REVIEWED` (Open5e key → kind and a one-line reason in our own words). Open5e's A5E records leave out the
stat block's header lines (the area, the target, often the saving throw) and the material's text, cost and
consumption: they are completed from the A5E SRD's spell chapter (`A5E_SPELL_FILL`, `tools.a5esrd.spell_fill`) as the
mapper completes them, so the save, the area and the material's cost and consumption count (2026-12-05). A spell
whose rules are the same but whose range differs (A5E puts most ranges on its 30/60/120-foot bands) is a
near-duplicate (`RANGE_IS_MINOR`, owner-side ruling 2026-12-05).

Writes `tools/open5e/a5e_spells.json` (`A5E_SPELL_DECISIONS`: Open5e key → name, take, reason), which the Open5e
mapper reads (it needs no dnd-sheet checkout), and `content/open5e/spell/a5e-ag-dedupe.md` (names and reasons only).
dnd-sheet's texts are read from `../dnd-sheet/content/compendium/*/spell.jsonl`, read-only and in memory only: nothing
of them is written anywhere.

The Dungeon Delver's Guide's spells (`run_ddg`; not in Open5e) are parsed from its PDF (`tools.a5esrd.spells`) and
checked by name against dnd-sheet's spells, the Adventurer's Guide's (taken or not) and the open batches (a rare
spell by its spell's name too); one that shares a name is read by hand (`DDG_REVIEWED`). The taken ones are written
to `content/open5e/spell/a5e-ddg-NNN.en.json` (this tool owns those batches: `PARSED_BATCHES`); the decisions are a
section of the report. Run order: `tools.a5esrd.spell_fill`, this, then `tools.open5e.map`.
"""

import argparse
import json
import logging
import re
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.imports.open5e import SOURCE_FIELDS
from tools.a5esrd.dedupe import SPELL_EFFECTS, Compared, decide
from tools.a5esrd.spells import PDF as DDG_PDF
from tools.a5esrd.spells import RAW_PDF, RawSpell, read_spells
from tools.open5e.common import (
    A5E_RENAMED_SUFFIX,
    A5E_SPELL_DECISIONS,
    A5E_SPELL_FILL,
    DND_NAMES,
    OUT_DIR,
    RAW_DIR,
    REPO,
    SRD_SPELL_NAMES,
    compact_name,
    normalise_name,
    read_json,
    write_json,
)
from tools.open5e.map import Outcome, Unmappable, check_record, map_spell, with_pdf_fill, write_batches

logger = logging.getLogger("tools.a5esrd.spell_dedupe")

DOCUMENT = "a5e-ag"
RAW = RAW_DIR / "spells" / f"{DOCUMENT}.json"
DND_SHEET = REPO.parent / "dnd-sheet"
REPORT_NAME = f"{DOCUMENT}-dedupe.md"
#: Whether a spell whose only difference is its range is a near-duplicate (a minor edit). Owner-side ruling
#: (2026-12-05, after Task A took the 23 range-only ones): yes — A5E's 30/60/120-foot range bands re-describe the same
#: spell, so a spell whose rules are dnd-sheet's but for its range is not taken.
RANGE_IS_MINOR = True
#: Whether a spell whose only difference is a material's price (its gp value) is a near-duplicate. Controller's ruling
#: (2026-12-05), as the items' rule that prices do not count: yes. A material consumed or not, or one only one side
#: needs, still counts.
MATERIAL_PRICE_IS_MINOR = True

#: A ruling's kinds: the same spell; the same rules cast from another range (`RANGE_IS_MINOR`); other rules.
NEAR = "near-duplicate"
RANGE = "range"
PRICE = "price"
A5E = "a5e"


@dataclass(frozen=True)
class Spell:
    """A spell's mechanics as compared: its fields, normalised, and its rules text with the higher-levels text."""

    level: int
    school: str
    casting: str
    range: str
    duration: str
    concentration: bool
    ritual: bool
    components: str  # "VSM"
    text: str
    material_cost: int | None = None  # gp, the first price the material names
    material_consumed: bool = False

    def facts(self) -> frozenset[str]:
        """The fields as tokens, a material's cost and consumption too (the A5E spells' from the A5E SRD:
        `A5E_SPELL_FILL`). Not the range (compared apart: `RANGE_IS_MINOR`)."""
        found = {
            f"level {self.level}",
            f"school {self.school}",
            f"casting {self.casting}",
            f"duration {self.duration}",
            "concentration spell" if self.concentration else "no concentration",
            "ritual" if self.ritual else "no ritual",
            f"components {self.components}",
        }
        if self.material_cost is not None and not MATERIAL_PRICE_IS_MINOR:
            found.add(f"material worth {self.material_cost} gp")
        if self.material_consumed:
            found.add("material consumed")
        return frozenset(found)

    def compared(self) -> Compared:
        return Compared(self.text, facts=self.facts(), extra=SPELL_EFFECTS)


@dataclass(frozen=True)
class SpellDecision:
    key: str
    name: str
    take: bool
    reason: str
    by_hand: bool = False


# --- the fields, normalised -----------------------------------------------------------------------------------------

_OPEN5E_CASTING = {"action": "1 action", "bonus-action": "1 bonus action", "reaction": "1 reaction"}
_TIMED = re.compile(r"(\d+)\s*(minute|hour|day|week)s?")
_NUMBER_WORDS = {"one": "1", "two": "2", "three": "3", "six": "6", "ten": "10", "eight": "8", "seven": "7"}


def casting(raw: str) -> str:
    """`action` / `1 action, which you take when …` → `1 action`; `10minutes` / `10 minutes` → `10 minutes`."""
    text = raw.split(",", maxsplit=1)[0].strip().casefold()
    if text in _OPEN5E_CASTING:
        return _OPEN5E_CASTING[text]
    if match := _TIMED.fullmatch(text):
        count = int(match[1])
        return f"{count} {match[2]}{'' if count == 1 else 's'}"
    return text


def spell_range(raw: str | None) -> str:
    """`Self (15-foot cone)` → `self` (the area is no range); `1,000 feet` → `1000 feet`; `Touch` → `touch`."""
    text = (raw or "").casefold().strip()
    text = re.sub(r"\s*\(.*\)$", "", text).replace(",", "")
    return {"anys": "unlimited"}.get(text, text)


def duration(raw: str | None) -> str:
    """`Concentration, up to 1 minute` / `1 minute` → `1 minute`; «permanent» and «until dispelled» are one."""
    text = (raw or "").casefold().strip()
    text = re.sub(r"^concentration,?\s*", "", text)
    text = re.sub(r"^up to\s+", "", text)
    text = re.sub(r"\b(" + "|".join(_NUMBER_WORDS) + r")\b", lambda m: _NUMBER_WORDS[m[1]], text)
    if text in ("permanent", "until dispelled", "until dispelled or triggered"):
        return "until dispelled"
    return text


# --- the two sides --------------------------------------------------------------------------------------------------

_HIGHER_PREFIX = re.compile(
    r"^(?:\*\*)?at higher levels\.?(?:\*\*)?\s*|when you cast this spell using a spell slot of \d+(?:st|nd|rd|th) "
    r"level or higher,\s*",
    re.IGNORECASE,
)


def _higher(text: str | None) -> str:
    """A higher-levels text without its «At Higher Levels. When you cast this spell using a spell slot of 4th level or
    higher,» (A5E's texts start at what changes: the slot level is no mechanic of its own)."""
    return _HIGHER_PREFIX.sub("", (text or "").strip()).strip()


_PRICE = re.compile(r"(\d[\d,]*)\s*(?:gp|gold)\b", re.IGNORECASE)
_CONSUMES = re.compile(r"consum", re.IGNORECASE)


def material_cost(text: str | None) -> int | None:
    """The first price a material's text names, in gp («worth at least 1,000 gp» → 1000), or None."""
    found = _PRICE.search(text or "")
    return int(found[1].replace(",", "")) if found else None


def a5e_spell(record: dict, fill: dict | None = None) -> Spell:
    """An Open5e v2 `a5e-ag` spell record as compared, completed from the A5E SRD (`fill`, `A5E_SPELL_FILL`'s entry:
    the Target, Area and Saving Throw lines open the text, as the mapper's `with_pdf_fill` puts them; the material's
    cost and consumption)."""
    if fill:
        record = with_pdf_fill(record, fill)
    flags = zip("VSM", ("verbal", "somatic", "material"), strict=True)
    components = "".join(letter for letter, flag in flags if record.get(flag))
    material = record.get("material_specified") if record.get("material") else None
    return Spell(
        level=int(record["level"]),
        school=str((record.get("school") or {}).get("key", "")),
        casting=casting(record.get("casting_time") or ""),
        range=spell_range(record.get("range_text")),
        duration=duration(record.get("duration")),
        concentration=bool(record.get("concentration")),
        ritual=bool(record.get("ritual")),
        components=components,
        text="\n\n".join(
            part for part in ((record.get("desc") or "").strip(), _higher(record.get("higher_level"))) if part
        ),
        material_cost=material_cost(material),
        material_consumed=bool(material and _CONSUMES.search(material)) or bool(record.get("material_consumed")),
    )


_COMPONENTS = re.compile(r"^\s*([VSM](?:\s*,\s*[VSM])*)")


def dnd_spell(entry: dict) -> Spell:
    """A dnd-sheet compendium spell (`spell.jsonl`'s line) as compared; its text without the first line («3rd-level
    evocation», what `level` and `school` say)."""
    data = entry.get("data") or {}
    raw_components = str(data.get("components") or "")
    letters = _COMPONENTS.match(raw_components)
    components = "".join(sorted(set(re.findall(r"[VSM]", letters[1])), key="VSM".index)) if letters else ""
    body = str(entry.get("text_en") or "").strip().split("\n", 1)
    text = body[1].strip() if len(body) > 1 else ""
    material = raw_components.split("(", 1)[1] if "M" in components and "(" in raw_components else None
    return Spell(
        level=int(data.get("level") or 0),
        school=str(data.get("school") or "").casefold(),
        casting=casting(str(data.get("casting_time") or "")),
        range=spell_range(data.get("range")),
        duration=duration(data.get("duration")),
        concentration=bool(data.get("concentration")),
        ritual=bool(data.get("ritual")),
        components=components,
        text="\n\n".join(part for part in (text, _higher(data.get("at_higher_levels"))) if part),
        material_cost=material_cost(material),
        material_consumed=bool(material and _CONSUMES.search(material)),
    )


def dnd_spells(dnd_sheet: Path) -> dict[str, list[Spell]]:
    """dnd-sheet's spells by `normalise_name` and `compact_name` of the English name (one per different record:
    the basic rules' and the handbook's copies of a spell are one), from its compendium (read-only; in memory)."""
    found: dict[str, list[Spell]] = {}
    for path in sorted((dnd_sheet / "content" / "compendium").glob("*/spell.jsonl")):
        for raw in path.read_text(encoding="utf-8").splitlines():
            if not raw.strip():
                continue
            entry = json.loads(raw)
            name = entry.get("name_en")
            if not isinstance(name, str):
                continue
            spell = dnd_spell(entry)
            for key in {normalise_name(name), compact_name(name)}:
                listed = found.setdefault(key, [])
                if spell not in listed:
                    listed.append(spell)
    return found


def dnd_spell_names(path: Path = DND_NAMES) -> dict[str, str]:
    """dnd-sheet's spell names as pinned (`tools.open5e.dnd`), by `normalise_name` and `compact_name`."""
    content = read_json(path)
    assert isinstance(content, dict)
    names: dict[str, str] = {}
    for name in sorted(content.get("spell", [])):
        names.setdefault(normalise_name(name), name)
        names.setdefault(compact_name(name), name)
    return names


def dnd_name(name: str, names: dict[str, str]) -> str | None:
    """dnd-sheet's name for an Open5e spell name (as the mapper finds it: the name, split or joined differently,
    or the handbook's name of a spell the SRD renamed), or None."""
    if found := names.get(normalise_name(name)) or names.get(compact_name(name)):
        return found
    book = {normalise_name(srd): book for srd, book in SRD_SPELL_NAMES.items()}.get(normalise_name(name))
    return names.get(normalise_name(book)) if book else None


# --- deciding -------------------------------------------------------------------------------------------------------


def decision(key: str, name: str, ours: Spell, theirs: Sequence[Spell]) -> SpellDecision:
    """One same-name spell's decision: `REVIEWED`'s ruling where it was read by hand, else the token comparison's
    (the same tokens but another range: `RANGE`). A `RANGE` one is taken unless `RANGE_IS_MINOR`, a `PRICE` one (the
    same rules but a material's price) unless `MATERIAL_PRICE_IS_MINOR`."""
    if not theirs:
        return SpellDecision(key, name, True, "dnd-sheet has the name but its compendium no English text of it")
    same_range = ours.range in {spell.range for spell in theirs}
    ranges = " / ".join(sorted({spell.range for spell in theirs}))
    if key in REVIEWED:
        kind, why = REVIEWED[key]
        reason, by_hand = f"{why} (checked by hand)", True
    else:
        found = decide(ours.compared(), [spell.compared() for spell in theirs], name=name)
        kind, reason, by_hand = (NEAR if not found.taken else A5E), found.reason, False
        if kind == NEAR and not same_range:
            kind = RANGE
    if kind == RANGE and not same_range:
        other = f"only the range differs (A5E {ours.range}, dnd-sheet {ranges})"
        if RANGE_IS_MINOR:
            return SpellDecision(key, name, False, f"{other}, a minor edit: {reason}", by_hand)
        return SpellDecision(key, name, True, f"{other}: {reason}", by_hand)
    if kind == PRICE:
        other = "only a material's price differs"
        if MATERIAL_PRICE_IS_MINOR:
            return SpellDecision(key, name, False, f"{other}, a minor edit: {reason}", by_hand)
        return SpellDecision(key, name, True, f"{other}: {reason}", by_hand)
    return SpellDecision(key, name, kind == A5E, reason, by_hand)


def decide_all(
    records: Iterable[dict], names: dict[str, str], dnd: dict[str, list[Spell]], fill: dict[str, dict] | None = None
) -> list[SpellDecision]:
    """Every `a5e-ag` spell whose name dnd-sheet has: its decision (the record completed from the A5E SRD, `fill`),
    sorted by key."""
    found: list[SpellDecision] = []
    for record in sorted(records, key=lambda r: r["key"]):
        name = (record.get("name") or "").strip()
        listed = dnd_name(name, names)
        if listed is None:
            continue
        theirs = dnd.get(normalise_name(listed)) or dnd.get(compact_name(listed)) or []
        ours = a5e_spell(record, (fill or {}).get(record["key"]))
        found.append(decision(record["key"], name, ours, theirs))
    return found


def decisions_json(decisions: Iterable[SpellDecision]) -> dict[str, dict]:
    """`a5e_spells.json`'s content: Open5e key → name, take, reason."""
    return {
        d.key: {"name": d.name, "take": d.take, "reason": d.reason} for d in sorted(decisions, key=lambda d: d.key)
    }


def read_decisions(path: Path = A5E_SPELL_DECISIONS) -> dict[str, dict]:
    """The decisions as written (`decisions_json`); none when the file is missing."""
    if not path.exists():
        return {}
    content = read_json(path)
    assert isinstance(content, dict)
    return content


# --- the Dungeon Delver's Guide's spells (`a5e-ddg`, parsed from the PDF) -------------------------------------------

DDG_DOCUMENT = "a5e-ddg"
DDG_SOURCE = {
    "document_key": DDG_DOCUMENT,
    "document_title": "Dungeon Delver’s Guide",
    "publisher": "EN Publishing",
    "authors": "EN Publishing",
    "game_system": "a5e",
    "license": "CC-BY-4.0",
    "url": DDG_PDF,
}
assert tuple(DDG_SOURCE) == SOURCE_FIELDS
#: The DDG's spells whose name (or, for a rare spell, its spell's name) dnd-sheet, the A5E Adventurer's Guide or an
#: open batch has, read by hand: Open5e-style key → (kind, one-line reason in our own words). One with no ruling here
#: is not taken until it is read.
DDG_REVIEWED: dict[str, tuple[str, str]] = {
    "a5e-ddg_amber-princes-shocking-grasp": (
        NEAR,
        "a rare version of Shocking Grasp with its rules (1d8 lightning, no reactions, advantage against metal armor, "
        "the same cantrip scaling), cast as a ranged attack from 30 feet: a range difference, minor (owner-side "
        "ruling 2026-12-05)",
    ),
}


@dataclass(frozen=True)
class DdgRun:
    """The DDG's spells: each one's decision, what could not be mapped (name, why) and the parser's remarks."""

    decisions: list[SpellDecision]
    unmapped: list[tuple[str, str]]
    remarks: list[str]


def ddg_decision(
    spell: RawSpell, names: dict[str, str], a5e: dict[str, dict], opened: dict[str, str]
) -> SpellDecision:
    """A DDG spell's same-name decision: against dnd-sheet's spell names (`names`), the A5E Adventurer's Guide's
    (`a5e`: Open5e's `a5e-ag` records by `normalise_name`, taken or not) and the open batches' (`opened`); a rare
    spell against its spell's name too. No such name: taken as new. Else `DDG_REVIEWED`'s ruling, or not taken until
    read by hand."""
    key = spell.open5e_record()["key"]
    hits: list[str] = []
    for name in [spell.name, *([spell.rare_of] if spell.rare_of else [])]:
        if found := dnd_name(name, names):
            hits.append(f"dnd-sheet has «{found}»")
        if record := a5e.get(normalise_name(name)):
            hits.append(f"the A5E Adventurer's Guide has «{record['name']}» (`{record['key']}`)")
        if other := opened.get(normalise_name(name)):
            hits.append(f"an open batch has «{name}» (`{other}`)")
    if not hits:
        return SpellDecision(key, spell.name, True, "new: no spell of the name in dnd-sheet, A5E's or the batches")
    if key in DDG_REVIEWED:
        kind, why = DDG_REVIEWED[key]
        return SpellDecision(key, spell.name, kind != NEAR, f"{'; '.join(hits)}: {why} (checked by hand)", True)
    logger.warning("%s: %s; not read by hand (`DDG_REVIEWED`): not taken", key, "; ".join(hits))
    return SpellDecision(key, spell.name, False, f"{'; '.join(hits)}: not read by hand yet, not taken until it is")


def open_spell_names(out_dir: Path) -> dict[str, str]:
    """The open spell batches' English names (not the DDG's own) by `normalise_name` → source key."""
    found: dict[str, str] = {}
    for path in sorted((out_dir / "spell").glob("*.en.json")):
        if path.name.startswith(f"{DDG_DOCUMENT}-"):
            continue
        for record in read_json(path)["records"]:
            found.setdefault(normalise_name(record["draft"]["name_en"]), record["source_key"])
    return found


def run_ddg(pdf: Path, a5e_records: Iterable[dict], out_dir: Path, names: dict[str, str] | None = None) -> DdgRun:
    """Parses the DDG's spells, decides each, writes `spell/a5e-ddg-NNN.en.json` under `out_dir` (the batches of
    `("spell", "a5e-ddg")` only: `PARSED_BATCHES`)."""
    parsed = read_spells(pdf)
    a5e = {normalise_name(record["name"]): record for record in a5e_records}
    names = dnd_spell_names() if names is None else names
    opened = open_spell_names(out_dir)
    contract = JsonFormatContract.load(repo_contract_dir())
    decisions, unmapped, outcomes = [], [], []
    for spell in parsed.spells:
        found = ddg_decision(spell, names, a5e, opened)
        decisions.append(found)
        if not found.take:
            continue
        try:
            draft = map_spell(spell.open5e_record())
        except Unmappable as error:
            unmapped.append((spell.name, f"(p. {spell.page}): {error}"))
            continue
        record = {"source_key": found.key, "kind": "spell", "draft": draft, "source": dict(DDG_SOURCE)}
        if problems := check_record(record, contract):
            unmapped.append((spell.name, f"(p. {spell.page}): {'; '.join(problems)}"))
            continue
        outcomes.append(Outcome("spell", DDG_DOCUMENT, found.key, spell.name, record=record))
    write_batches(out_dir, outcomes, owned={("spell", DDG_DOCUMENT)})
    remarks = [f"{r.name or '(outside a spell)'} (p. {r.page}): {r.what}" for r in parsed.remarks]
    return DdgRun(sorted(decisions, key=lambda d: d.key), unmapped, remarks)


def _ddg_section(ddg: DdgRun) -> list[str]:
    left_out = {name for name, _ in ddg.unmapped}
    taken = [d for d in ddg.decisions if d.take and d.name not in left_out]
    skipped = [d for d in ddg.decisions if not d.take]
    lines = [
        "",
        "## The Dungeon Delver's Guide's spells (`a5e-ddg`)",
        "",
        f"Parsed from the A5E SRD's «Exploring the Dungeon» ({DDG_PDF}) by `tools.a5esrd.spells` and written to",
        "`content/open5e/spell/a5e-ddg-NNN.en.json` by this command. A spell whose name (a rare spell: its spell's",
        "name too) dnd-sheet, the Adventurer's Guide (taken or not) or an open batch has is read by hand",
        "(`DDG_REVIEWED`); the others are new.",
        "",
        f"Spells read: {len(ddg.decisions)}; taken: {len(taken)}; skipped: {len(skipped)}; "
        f"could not be mapped: {len(ddg.unmapped)}.",
        "",
        f"### Taken ({len(taken)})",
        "",
        *[f"- {d.name}: {d.reason}" for d in taken],
        "",
        f"### Skipped ({len(skipped)})",
        "",
        *([f"- {d.name}: {d.reason}" for d in skipped] or ["None."]),
        "",
        f"### Could not be mapped ({len(ddg.unmapped)})",
        "",
        *([f"- {name} {why}" for name, why in ddg.unmapped] or ["None."]),
        "",
        f"### Read with a remark ({len(ddg.remarks)})",
        "",
        *([f"- {remark}" for remark in ddg.remarks] or ["None."]),
    ]
    return lines


def dedupe_report(decisions: Sequence[SpellDecision], ddg: DdgRun | None = None) -> str:
    """`a5e-ag-dedupe.md`: every decision, names and reasons only (no text of dnd-sheet's); the DDG's spells'
    (`run_ddg`) at the end."""
    found = sorted(decisions, key=lambda d: d.name.casefold())
    taken = [d for d in found if d.take]
    skipped = [d for d in found if not d.take]
    by_hand = sum(d.by_hand for d in found)
    lines = [
        "# A5E spells (Adventurer's Guide): same-name decisions",
        "",
        "Written by `uv run python -m tools.a5esrd.spell_dedupe --dnd-sheet ../dnd-sheet` from Open5e's `a5e-ag`",
        "spells (`var/open5e/raw/spells/a5e-ag.json`). Do not edit: run it again. The owner's rule: a spell whose",
        "English name dnd-sheet has is compared with dnd-sheet's spell by its mechanics (level, school, casting",
        "time, range, components V/S/M, duration, concentration, ritual, saving throws, attacks, dice, damage types,",
        "conditions, effects, the higher-levels scaling; not wording, flavour, A5E's rare flag or class lists): the",
        "same → not taken (a near-duplicate); different → taken by the Open5e mapper as «<Name> (A5E)». A5E's",
        "fatigue/strife for exhaustion and its expertise die for the same bonus are minor edits. Open5e's A5E records",
        "are completed and corrected from the A5E SRD's spell chapter (Target, Area and Saving Throw lines, the",
        "material's text, cost and consumption; the book's casting time, range, duration, rules text, tables and stat",
        "blocks where they disagree: `content/open5e/spell/a5e-ag-pdf.md`), so these count. «checked by hand» marks a",
        "ruling made reading both texts (`REVIEWED`, `tools/a5esrd/spell_dedupe.py`); the others are the token",
        "comparison's (`tools/a5esrd/dedupe.py`). A spell whose rules are the same but whose range differs (A5E's",
        f"30/60/120-foot bands) is {'a near-duplicate (a minor edit)' if RANGE_IS_MINOR else 'taken'}",
        "(`RANGE_IS_MINOR`); so is one that differs only in a material's price",
        f"({'a near-duplicate' if MATERIAL_PRICE_IS_MINOR else 'taken'}, `MATERIAL_PRICE_IS_MINOR`); a material",
        "consumed on one side only, or needed on one side only, still counts.",
        "",
        f"Spells compared: {len(found)}; taken as «(A5E)»: {len(taken)}; skipped as near-duplicates: {len(skipped)};",
        f"checked by hand: {by_hand}.",
        "",
        f"## Taken as «(A5E)» ({len(taken)})",
        "",
        *[f"- {d.name}{A5E_RENAMED_SUFFIX}: {d.reason}" for d in taken],
        "",
        f"## Skipped as near-duplicates ({len(skipped)})",
        "",
        *[f"- {d.name}: {d.reason}" for d in skipped],
    ]
    if ddg is not None:
        lines += _ddg_section(ddg)
    return "\n".join(lines) + "\n"


def run(  # noqa: PLR0913 (the run's inputs; the last three optional)
    raw: Path,
    dnd_sheet: Path,
    decisions_path: Path,
    report_path: Path,
    *,
    fill_path: Path = A5E_SPELL_FILL,
    ddg_pdf: Path | None = None,
    out_dir: Path = OUT_DIR,
) -> tuple[list[SpellDecision], DdgRun | None]:
    """Decides the `a5e-ag` spells (completed from the A5E SRD: `fill_path`) and, with `ddg_pdf`, the DDG's spells
    (writing their batches under `out_dir`); writes the decisions and the report."""
    content = read_json(raw)
    assert isinstance(content, dict)
    fill = read_json(fill_path) if fill_path.exists() else {}
    assert isinstance(fill, dict)
    names = dnd_spell_names()
    found = decide_all(content["results"], names, dnd_spells(dnd_sheet), fill)
    ddg = run_ddg(ddg_pdf, content["results"], out_dir, names) if ddg_pdf is not None else None
    write_json(decisions_path, decisions_json(found))
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_bytes(dedupe_report(found, ddg).encode("utf-8"))
    return found, ddg


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.a5esrd.spell_dedupe", description=__doc__.split("\n")[0])
    parser.add_argument("--raw", type=Path, default=RAW, help="Open5e's a5e-ag spells (default: var/open5e/raw)")
    parser.add_argument("--dnd-sheet", type=Path, default=DND_SHEET, help="a dnd-sheet checkout (read-only)")
    parser.add_argument("--out", type=Path, default=A5E_SPELL_DECISIONS, help="the decisions file")
    parser.add_argument("--report", type=Path, default=OUT_DIR / "spell" / REPORT_NAME, help="the report")
    parser.add_argument(
        "--fill", type=Path, default=A5E_SPELL_FILL, help="the A5E SRD's fill (tools.a5esrd.spell_fill)"
    )
    parser.add_argument("--ddg", type=Path, default=RAW_PDF, help="the Dungeon Delver's Guide PDF (var/a5esrd/raw)")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR, help="where the DDG's batches go (content/open5e)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    for path, how in (
        (args.raw, "run `python -m tools.open5e.fetch` first"),
        (args.fill, "run `python -m tools.a5esrd.spell_fill` first"),
        (args.ddg, f"download {DDG_PDF} there first"),
    ):
        if not path.exists():
            logger.error("%s is missing: %s", path, how)
            return 1
    if not (args.dnd_sheet / "content" / "compendium").is_dir():
        logger.error("%s has no content/compendium: the comparison needs dnd-sheet's English texts", args.dnd_sheet)
        return 1
    found, ddg = run(
        args.raw, args.dnd_sheet, args.out, args.report, fill_path=args.fill, ddg_pdf=args.ddg, out_dir=args.out_dir
    )
    taken = sum(d.take for d in found)
    logger.info(
        "spells %d: taken %d, skipped %d, by hand %d",
        *(len(found), taken, len(found) - taken, sum(d.by_hand for d in found)),
    )
    if ddg is not None:
        ddg_taken = sum(d.take for d in ddg.decisions) - len(ddg.unmapped)
        logger.info(
            "DDG spells %d: taken %d, skipped %d, unmapped %d",
            *(len(ddg.decisions), ddg_taken, sum(not d.take for d in ddg.decisions), len(ddg.unmapped)),
        )
    return 0


#: Same-name spells read by hand, both English texts side by side (2026-12-05): Open5e key → (kind, one-line reason
#: in our own words; no text of dnd-sheet's). All 316 are here, the token comparison's «same» ones too (it misses a
#: scaling or a save written in words). `NEAR`: the same rules (A5E's range bands where dnd-sheet's range is the same
#: distance, e.g. «5 miles» for «Self» within 5 miles, count as the same); `RANGE`: the same rules cast from another
#: range (taken unless `RANGE_IS_MINOR`); `A5E`: other rules a player would play differently (other numbers, effects,
#: scaling, casting time, duration, concentration, ritual, components or save).
REVIEWED: dict[str, tuple[str, str]] = {
    "a5e-ag_acid-arrow": (RANGE, "same attack, 4d4 acid and 2d4 a round later, half on a miss, same scaling"),
    "a5e-ag_acid-splash": (NEAR, "same 1d6 acid on one or two targets and the same cantrip scaling"),
    "a5e-ag_aid": (RANGE, "same 5 more hit points (maximum and current) per target, same scaling"),
    "a5e-ag_alarm": (A5E, "higher slots add alarms or options (600-foot range, 24 hours, louder or planar alarm)"),
    "a5e-ag_alter-self": (A5E, "a 5th-level slot adds forms (stronger natural weapons, undead mask, wings)"),
    "a5e-ag_animal-friendship": (NEAR, "the same charm of a beast and one more beast per slot level"),
    "a5e-ag_animal-messenger": (NEAR, "same 25-word message, 50 or 25 miles a day, 48 more hours per slot"),
    "a5e-ag_animal-shapes": (NEAR, "the same beast forms up to CR 4, hit points and reverting"),
    "a5e-ag_animate-dead": (RANGE, "same skeleton or zombie, 24-hour control, 4 reasserted, 2 more per slot"),
    "a5e-ag_animate-objects": (A5E, "up to 6 objects (sizes count 2/3/6), A5E's own size table, swarms of 4 or more"),
    "a5e-ag_antilife-shell": (NEAR, "the same barrier against all but undead and constructs, ended the same way"),
    "a5e-ag_antimagic-field": (NEAR, "the same suppression of spells, items, summons and travel in the sphere"),
    "a5e-ag_antipathysympathy": (NEAR, "the same Wisdom saves, fear or attraction within 60 feet, 1-minute immunity"),
    "a5e-ag_arcane-eye": (RANGE, "the same invisible eye with darkvision 30 feet, moved 30 feet an action"),
    "a5e-ag_arcane-hand": (
        A5E,
        "shove and grab are saves against a maneuver DC 18, not contests; the stop gives 3/4 cover",
    ),
    "a5e-ag_arcane-lock": (
        A5E,
        "the lock's DC rises by 2 per slot level and is at least 20; dnd-sheet's has no scaling",
    ),
    "a5e-ag_arcane-sword": (NEAR, "the same 3d10 force sword moved 20 feet a bonus action"),
    "a5e-ag_arcanists-magic-aura": (A5E, "cast with a 6th-level slot it lasts until dispelled at once"),
    "a5e-ag_astral-projection": (RANGE, "the same astral travel, tether and ending rules"),
    "a5e-ag_augury": (
        A5E,
        "no ritual in A5E's record (dnd-sheet's is a ritual); the omens and the 25% per recast match",
    ),
    "a5e-ag_awaken": (A5E, "one more target per slot level above 5th"),
    "a5e-ag_bane": (NEAR, "the same d4 off attacks and saves for three targets, one more per slot level"),
    "a5e-ag_banishment": (
        A5E,
        "lasts 1d4+2 rounds with a save each turn at a growing penalty; a slot adds a round, not a target",
    ),
    "a5e-ag_barkskin": (A5E, "no concentration, and the AC grows by 1 for every two slot levels above 2nd"),
    "a5e-ag_beacon-of-hope": (NEAR, "the same advantage on Wisdom and death saves and maximum healing"),
    "a5e-ag_bestow-curse": (
        A5E,
        "no until-dispelled curse at 9th level; remove curse must use a slot as high as the curse",
    ),
    "a5e-ag_black-tentacles": (A5E, "the damage grows by 1d6 every two slot levels above 4th; range 60 feet, not 90"),
    "a5e-ag_blade-barrier": (A5E, "the damage grows by 1d10 per slot level above 6th; range 120 feet, not 90"),
    "a5e-ag_bless": (NEAR, "the same d4 on attacks and saves and one more target per slot level"),
    "a5e-ag_blight": (NEAR, "the same 8d8 necrotic, plants worst hit, undead and constructs unaffected, same scaling"),
    "a5e-ag_blindnessdeafness": (NEAR, "the same blinding or deafening, resaves and scaling"),
    "a5e-ag_blink": (NEAR, "the same d20 roll of 11 or higher into the Ethereal Plane"),
    "a5e-ag_blur": (A5E, "higher slots blur one more willing creature each, within 30 feet"),
    "a5e-ag_burning-hands": (NEAR, "the same 3d6 fire and the same scaling"),
    "a5e-ag_call-lightning": (RANGE, "the same storm cloud, 3d10 bolts, storm bonus and scaling"),
    "a5e-ag_calm-emotions": (A5E, "the area grows by 10 feet per slot level above 2nd"),
    "a5e-ag_ceremony": (
        A5E,
        "evocation, range 30 feet and other rites (offering with an expertise die, purification, passage)",
    ),
    "a5e-ag_chain-lightning": (RANGE, "the same 10d8, three more arcs and one more per slot level"),
    "a5e-ag_charm-monster": (RANGE, "the same charm with advantage in a fight and one more target per slot level"),
    "a5e-ag_charm-person": (NEAR, "the same charm with advantage in a fight and one more target per slot level"),
    "a5e-ag_chill-touch": (NEAR, "the same 1d8 necrotic, no healing, undead hindered, same cantrip scaling"),
    "a5e-ag_circle-of-death": (A5E, "9d6 necrotic, not 8d6; range 120 feet, not 150"),
    "a5e-ag_clairvoyance": (NEAR, "the same invisible sensor for sight or hearing"),
    "a5e-ag_clone": (NEAR, "the same clone maturing in 120 days"),
    "a5e-ag_cloudkill": (NEAR, "the same 5d8 poison fog moving 10 feet a turn, same scaling"),
    "a5e-ag_color-spray": (A5E, "blinds until the start of your next turn, not its end"),
    "a5e-ag_command": (NEAR, "the same one-word commands and one more target per slot level"),
    "a5e-ag_commune": (NEAR, "the same three questions and the same 25% per recast"),
    "a5e-ag_commune-with-nature": (NEAR, "the same 3 miles (300 feet underground) and three facts"),
    "a5e-ag_comprehend-languages": (
        A5E,
        "a +10 Insight bonus against DCs (+5 per slot level), not plain understanding",
    ),
    "a5e-ag_cone-of-cold": (NEAR, "the same 8d8 cold and scaling, frozen statues alike"),
    "a5e-ag_confusion": (
        A5E,
        "A5E's confused condition (no d10 table) and rattled on a success; range 120 feet, not 90",
    ),
    "a5e-ag_conjure-animals": (
        A5E,
        "summons up to three beasts and raises their CR a step per slot level, not more beasts",
    ),
    "a5e-ag_conjure-celestial": (
        A5E,
        "A5E's own celestial stat block (three angels) growing per slot level, not CR 4",
    ),
    "a5e-ag_conjure-elemental": (
        A5E,
        "A5E's own elemental stat block growing per slot level, not CR 5 plus 1 per slot",
    ),
    "a5e-ag_conjure-fey": (A5E, "A5E's own fey stat block (hag, hound, redcap) growing per slot level, not CR 6"),
    "a5e-ag_conjure-minor-elementals": (A5E, "up to three minor elementals of A5E's own stat block, not 1 to 8 by CR"),
    "a5e-ag_conjure-woodland-beings": (
        A5E,
        "up to three woodland beings of A5E's own stat block, not 1 to 8 fey by CR",
    ),
    "a5e-ag_contact-other-plane": (A5E, "a failed save gives four levels of strife, not insanity"),
    "a5e-ag_contagion": (
        A5E,
        "the disease takes hold on a hit (no poisoned stage first); rattled and confused diseases",
    ),
    "a5e-ag_contingency": (NEAR, "the same stored spell of 5th level or lower and trigger"),
    "a5e-ag_continual-flame": (NEAR, "the same heatless flame that cannot be put out"),
    "a5e-ag_control-water": (
        A5E,
        "the whirlpool pulls only on a failed check and holds no one; range 120 feet, not 300",
    ),
    "a5e-ag_control-weather": (NEAR, "the same weather stages and timing"),
    "a5e-ag_counterspell": (
        A5E,
        "stops spells of 2nd level or lower outright, the caster may recast, other upcast rule",
    ),
    "a5e-ag_create-food-and-water": (
        A5E,
        "turns a serving into 3 Supply (2 more per slot level), not 45 pounds of food",
    ),
    "a5e-ag_create-or-destroy-water": (
        NEAR,
        "the same 10 gallons, rain or fog and scaling; A5E's Supply is bookkeeping",
    ),
    "a5e-ag_create-undead": (A5E, "castable anywhere out of sunlight, not only at night; range 30 feet, not 10"),
    "a5e-ag_creation": (NEAR, "the same object, durations by material and scaling"),
    "a5e-ag_cure-wounds": (NEAR, "the same 1d8 + modifier healing and scaling"),
    "a5e-ag_dancing-lights": (NEAR, "the same four lights moved 60 feet a bonus action"),
    "a5e-ag_darkness": (NEAR, "the same magical darkness and its dispelling of low-level light"),
    "a5e-ag_darkvision": (A5E, "higher slots give 120-foot darkvision and one more target per slot level"),
    "a5e-ag_daylight": (NEAR, "the same 60-foot light dispelling darkness of 3rd level or lower"),
    "a5e-ag_death-ward": (NEAR, "the same drop to 1 hit point or negated instant death"),
    "a5e-ag_delayed-blast-fireball": (RANGE, "the same 12d6 growing bead and scaling"),
    "a5e-ag_demiplane": (NEAR, "the same door to a 30-foot room"),
    "a5e-ag_detect-evil-and-good": (A5E, "a Religion check against passive Deception to sense each creature"),
    "a5e-ag_detect-magic": (A5E, "higher slots drop concentration and lengthen it to 1 or 8 hours"),
    "a5e-ag_detect-poison-and-disease": (A5E, "a Perception check against DCs per affliction, not automatic"),
    "a5e-ag_detect-thoughts": (A5E, "a save even for surface thoughts; higher slots reach 1, 10 or 1,000 miles"),
    "a5e-ag_dimension-door": (NEAR, "the same 500 feet, one passenger and 4d6 force on a failure"),
    "a5e-ag_disguise-self": (A5E, "with a 3rd-level slot it works as seeming for 10 minutes"),
    "a5e-ag_disintegrate": (NEAR, "the same 10d6 + 40 force, dust and scaling"),
    "a5e-ag_dispel-evil-and-good": (
        A5E,
        "ending it deals 7d8 and stuns or lets three allies resave, scaling; no banishing",
    ),
    "a5e-ag_dispel-magic": (NEAR, "the same automatic end up to 3rd level, checks above and scaling"),
    "a5e-ag_divination": (NEAR, "the same single question about the next 7 days and the same 25% per recast"),
    "a5e-ag_divine-favor": (NEAR, "the same extra 1d4 radiant on weapon attacks"),
    "a5e-ag_divine-word": (NEAR, "the same hit point thresholds and banishing of outsiders"),
    "a5e-ag_dominate-beast": (NEAR, "the same charm, commands and durations by slot level"),
    "a5e-ag_dominate-monster": (
        NEAR,
        "the same charm, commands, direct control and resave on damage; 8 hours as at 9th",
    ),
    "a5e-ag_dominate-person": (NEAR, "the same charm, commands and durations by slot level"),
    "a5e-ag_dream": (A5E, "a nightmare gives a level of fatigue or strife, not 3d6 psychic damage"),
    "a5e-ag_druidcraft": (NEAR, "the same four small nature effects"),
    "a5e-ag_earthquake": (NEAR, "the same tremor, fissures and 50 damage to structures"),
    "a5e-ag_enhance-ability": (A5E, "each option adds a rider (falls, cleaning, gaming sets, 30-foot darkvision)"),
    "a5e-ag_enlargereduce": (A5E, "a 4th-level slot grows the target two sizes with 2d4 extra damage"),
    "a5e-ag_entangle": (RANGE, "the same restraining plants and Strength check"),
    "a5e-ag_enthrall": (NEAR, "the same disadvantage on Perception for others"),
    "a5e-ag_etherealness": (NEAR, "the same ethereal step and three more creatures per slot level"),
    "a5e-ag_expeditious-retreat": (A5E, "your speed grows by 10 feet per slot level above 1st"),
    "a5e-ag_eyebite": (NEAR, "the same asleep, panicked or sickened effects each turn"),
    "a5e-ag_fabricate": (NEAR, "the same object sizes and craft limits"),
    "a5e-ag_faerie-fire": (NEAR, "the same outline, dim light and advantage"),
    "a5e-ag_faithful-hound": (A5E, "the hound bites any hostile creature in the warded area, not one next to it"),
    "a5e-ag_false-life": (NEAR, "the same 1d4 + 4 temporary hit points and 5 more per slot level"),
    "a5e-ag_fear": (NEAR, "the same fear, dropped items, dashing away and resave out of sight"),
    "a5e-ag_feather-fall": (A5E, "a 2nd-level slot lets the targets glide"),
    "a5e-ag_feeblemind": (RANGE, "the same 4d6 psychic, Intelligence and Charisma 1, 30-day resaves"),
    "a5e-ag_find-familiar": (RANGE, "the same familiar, senses, pocket dimension and touch delivery"),
    "a5e-ag_find-steed": (A5E, "20 more hit points per slot level and a swim or fly speed from 4th level"),
    "a5e-ag_find-the-path": (A5E, "advantage on checks to find the way, not knowing the shortest path outright"),
    "a5e-ag_find-traps": (A5E, "a 1-minute cast that tells only that a trap is there, not its nature"),
    "a5e-ag_finger-of-death": (A5E, "the damage grows by 2d8 per slot level above 7th"),
    "a5e-ag_fire-bolt": (NEAR, "the same 1d10 fire and cantrip scaling"),
    "a5e-ag_fire-shield": (A5E, "lasts 1 hour with a 6th-level slot or 8 hours with an 8th"),
    "a5e-ag_fire-storm": (RANGE, "the same 7d10 fire in ten cubes, plus 1d10 per slot level"),
    "a5e-ag_fireball": (A5E, "6d6 fire, not 8d6; range 120 feet, not 150"),
    "a5e-ag_flame-blade": (NEAR, "the same 3d6 fire blade and 1d6 per two slot levels"),
    "a5e-ag_flame-strike": (NEAR, "the same 4d6 fire and 4d6 radiant and scaling"),
    "a5e-ag_flaming-sphere": (NEAR, "the same 2d6 fire sphere moved 30 feet and scaling"),
    "a5e-ag_flesh-to-stone": (
        A5E,
        "no verbal component; petrified on the second failed save, slowed on a success, more targets at 8th",
    ),
    "a5e-ag_floating-disk": (
        A5E,
        "teleports as a bonus action, can be ridden, and grows with 3rd and 6th-level slots",
    ),
    "a5e-ag_fly": (NEAR, "the same 60-foot fly speed and one more target per slot level"),
    "a5e-ag_fog-cloud": (NEAR, "the same fog growing 20 feet per slot level"),
    "a5e-ag_forbiddance": (NEAR, "the same ward against travel, 5d10 damage, password and 30 days"),
    "a5e-ag_forcecage": (A5E, "one opaque box, a Dexterity save to escape, broken by 25 force damage or high dispel"),
    "a5e-ag_foresight": (NEAR, "the same no surprise, advantage and disadvantage to be hit"),
    "a5e-ag_freedom-of-movement": (A5E, "lasts 8 hours with a 6th-level slot or 24 with an 8th"),
    "a5e-ag_freezing-sphere": (A5E, "the held globe is thrown 60 feet, not 40; range 120 feet, not 300"),
    "a5e-ag_friends": (
        A5E,
        "a bonus action, an expertise die on one check, no concentration, not a minute of advantage",
    ),
    "a5e-ag_gaseous-form": (A5E, "the fly speed grows by 10 feet per slot level above 3rd"),
    "a5e-ag_gate": (NEAR, "the same portal and calling by true name; a portal up to 25 feet across, not 20"),
    "a5e-ag_geas": (A5E, "somatic too, and the spells that end it must use a slot as high as its own"),
    "a5e-ag_gentle-repose": (A5E, "lasts a year with a 3rd-level slot and until dispelled with a 4th"),
    "a5e-ag_giant-insect": (A5E, "other insects (ants, ankhegs, a centipede) and longer durations with higher slots"),
    "a5e-ag_glibness": (NEAR, "the same 15 on Charisma checks and protection from lie detection"),
    "a5e-ag_globe-of-invulnerability": (NEAR, "the same barrier against 5th-level spells and the same scaling"),
    "a5e-ag_glyph-of-warding": (
        A5E,
        "only harmful stored spells, glyphs 20 feet apart, the material cost grows per slot level",
    ),
    "a5e-ag_goodberry": (A5E, "2d4 berries (1d4 more every two slot levels) that do not nourish, not ten"),
    "a5e-ag_grease": (NEAR, "the same slick difficult terrain and Dexterity saves"),
    "a5e-ag_greater-invisibility": (NEAR, "the same invisibility that does not end on attacks"),
    "a5e-ag_greater-restoration": (NEAR, "the same cures; fatigue and strife stand for exhaustion (a minor edit)"),
    "a5e-ag_guardian-of-faith": (NEAR, "the same guardian dealing 20 radiant up to 60 in all"),
    "a5e-ag_guards-and-wards": (NEAR, "the same corridor, door and stair wards and extra effects"),
    "a5e-ag_guidance": (NEAR, "an expertise die for dnd-sheet's d4 on one check (a minor edit)"),
    "a5e-ag_guiding-bolt": (NEAR, "the same 4d6 radiant, advantage on the next attack, scaling"),
    "a5e-ag_gust-of-wind": (NEAR, "the same 15-foot push, doubled cost to approach and bonus-action turn"),
    "a5e-ag_hallow": (NEAR, "the same barred creature types and the same list of extra effects"),
    "a5e-ag_hallucinatory-terrain": (A5E, "one more 50-foot cube per slot level above 4th"),
    "a5e-ag_harm": (A5E, "the damage grows by 2d6 per slot level above 6th"),
    "a5e-ag_haste": (A5E, "one more target per slot level above 3rd"),
    "a5e-ag_heal": (NEAR, "the same 70 hit points, cures and 10 more per slot level"),
    "a5e-ag_healing-word": (NEAR, "the same 1d4 + modifier healing and scaling"),
    "a5e-ag_heat-metal": (NEAR, "the same 2d8 fire each bonus action, dropping or disadvantage, scaling"),
    "a5e-ag_heroes-feast": (
        A5E,
        "feeds twice your proficiency bonus, resistance (not immunity) to poison, advantage on saves",
    ),
    "a5e-ag_heroism": (NEAR, "the same fearlessness, temporary hit points each turn and one more target per slot"),
    "a5e-ag_hideous-laughter": (A5E, "one more target per slot level above 1st"),
    "a5e-ag_hold-monster": (RANGE, "the same paralysis, resave each turn and one more target per slot level"),
    "a5e-ag_hold-person": (NEAR, "the same paralysis, resave each turn and one more target per slot level"),
    "a5e-ag_holy-aura": (
        NEAR,
        "the same light, advantage on saves, disadvantage to hit and blinding of fiends and undead",
    ),
    "a5e-ag_hypnotic-pattern": (A5E, "a 20-foot cube (the A5E SRD's Area line), not 30; the same charm otherwise"),
    "a5e-ag_ice-storm": (NEAR, "the same 2d8 bludgeoning and 4d6 cold and scaling"),
    "a5e-ag_identify": (NEAR, "the same properties, attunement, charges and spells learned"),
    "a5e-ag_illusory-script": (A5E, "no ritual in A5E's record (dnd-sheet's is a ritual); the same script otherwise"),
    "a5e-ag_imprisonment": (NEAR, "the same five prisons, components and ending conditions"),
    "a5e-ag_incendiary-cloud": (RANGE, "the same 10d8 fire cloud moving 10 feet a turn"),
    "a5e-ag_inflict-wounds": (NEAR, "the same melee spell attack for 3d10 necrotic and scaling"),
    "a5e-ag_insect-plague": (NEAR, "the same 4d10 piercing swarm and scaling"),
    "a5e-ag_instant-summons": (NEAR, "the same bond, summoning and knowing who holds the item"),
    "a5e-ag_invisibility": (NEAR, "the same invisibility ending on attacks or spells and scaling"),
    "a5e-ag_irresistible-dance": (
        A5E,
        "disadvantage on all saves, not only Dexterity, and one more target per slot level",
    ),
    "a5e-ag_jump": (A5E, "a bonus action adding 15 feet up and 30 across (5 more per slot level), not tripling"),
    "a5e-ag_knock": (A5E, "a check with your spell attack bonus, triggers traps, upcast against higher arcane locks"),
    "a5e-ag_legend-lore": (A5E, "advantage on an Investigation check per slot level above 6th"),
    "a5e-ag_lesser-restoration": (NEAR, "the same cure of one disease or condition"),
    "a5e-ag_levitate": (
        A5E,
        "a 5th-level slot lets the target float at will, a 7th lasts an hour without concentration",
    ),
    "a5e-ag_light": (NEAR, "the same 20-foot bright and 20-foot dim light"),
    "a5e-ag_lightning-bolt": (NEAR, "the same 8d6 lightning line and scaling"),
    "a5e-ag_locate-animals-or-plants": (NEAR, "the same 5-mile search (its range is dnd-sheet's distance)"),
    "a5e-ag_locate-creature": (NEAR, "the same 1,000-foot search and running-water limit"),
    "a5e-ag_locate-object": (NEAR, "the same 1,000-foot search and lead limit"),
    "a5e-ag_longstrider": (NEAR, "the same 10 feet of speed and one more target per slot level"),
    "a5e-ag_mage-armor": (A5E, "5 temporary hit points per slot level above 1st"),
    "a5e-ag_mage-hand": (NEAR, "the same hand within 30 feet carrying 10 pounds"),
    "a5e-ag_magic-circle": (RANGE, "the same barred types, disadvantage, charisma save and 1 more hour per slot"),
    "a5e-ag_magic-jar": (RANGE, "the same possession rules; the soul reaches 120 feet, not 100"),
    "a5e-ag_magic-missile": (NEAR, "the same three 1d4 + 1 force darts and one more per slot level"),
    "a5e-ag_magic-mouth": (A5E, "its material is not consumed and costs nothing; dnd-sheet's 10 gp one is consumed"),
    "a5e-ag_magic-weapon": (NEAR, "the same +1, +2 at 4th and +3 at 6th level"),
    "a5e-ag_magnificent-mansion": (PRICE, "its material is worth 300 gp, not three items of 5 gp; the same mansion"),
    "a5e-ag_major-image": (NEAR, "the same illusion and the same until-dispelled 6th-level casting"),
    "a5e-ag_mass-cure-wounds": (NEAR, "the same 3d8 + modifier healing and scaling"),
    "a5e-ag_mass-heal": (A5E, "unused healing can be handed out with a bonus action over the next minute"),
    "a5e-ag_mass-healing-word": (NEAR, "the same 1d4 + modifier healing and scaling"),
    "a5e-ag_mass-suggestion": (NEAR, "the same suggestion and the same durations by slot level"),
    "a5e-ag_maze": (A5E, "escape is an Intelligence saving throw, not a DC 20 Intelligence check"),
    "a5e-ag_meld-into-stone": (A5E, "no ritual in A5E's record; a 5th-level slot allows attacks from inside"),
    "a5e-ag_mending": (NEAR, "the same mending; A5E adds only an expertise die on upkeep checks"),
    "a5e-ag_message": (NEAR, "the same whispered message and what blocks it"),
    "a5e-ag_meteor-swarm": (A5E, "14d6 fire and 14d6 bludgeoning, not 20d6 each"),
    "a5e-ag_mind-blank": (NEAR, "the same immunities against the mind and divination"),
    "a5e-ag_minor-illusion": (NEAR, "the same sound or image"),
    "a5e-ag_mirage-arcane": (NEAR, "the same tangible terrain illusion"),
    "a5e-ag_mirror-image": (A5E, "a 5th-level slot makes it a concentration spell of up to 1 hour"),
    "a5e-ag_mislead": (A5E, "the invisibility ends only when you cast a spell, not when you attack"),
    "a5e-ag_misty-step": (NEAR, "the same 30-foot teleport"),
    "a5e-ag_modify-memory": (NEAR, "the same memory changes and scaling; A5E adds only a Persuasion note"),
    "a5e-ag_moonbeam": (NEAR, "the same 2d10 radiant beam, shapechangers and scaling"),
    "a5e-ag_move-earth": (NEAR, "the same reshaping of earth every 10 minutes"),
    "a5e-ag_nondetection": (NEAR, "the same hiding from divination"),
    "a5e-ag_pass-without-trace": (A5E, "advantage and an expertise die on Stealth, not a +10 bonus"),
    "a5e-ag_passwall": (NEAR, "the same 5 by 8 by 20-foot passage"),
    "a5e-ag_phantasmal-killer": (A5E, "the first failed save already deals 4d10 psychic (half on a success)"),
    "a5e-ag_phantom-steed": (NEAR, "the same steed with 100-foot speed"),
    "a5e-ag_planar-ally": (NEAR, "the same bargaining and payment per minute, hour or day"),
    "a5e-ag_planar-binding": (NEAR, "the same binding and the same durations by slot"),
    "a5e-ag_plane-shift": (A5E, "a banished creature comes back unless you concentrate for a minute"),
    "a5e-ag_plant-growth": (RANGE, "the book casts it in 1 action or 8 hours too; the enrichment states no year"),
    "a5e-ag_polymorph": (NEAR, "the same beast form by CR or level"),
    "a5e-ag_power-word-kill": (A5E, "a creature over 100 hit points takes 50 damage instead of nothing"),
    "a5e-ag_power-word-stun": (A5E, "a creature over 150 hit points is rattled instead of unaffected"),
    "a5e-ag_prayer-of-healing": (NEAR, "the same 2d8 + modifier healing and scaling"),
    "a5e-ag_prestidigitation": (A5E, "a bonus action, not an action (the book's casting time); range 30 feet, not 10"),
    "a5e-ag_prismatic-spray": (A5E, "the indigo ray petrifies after two failed saves, not three"),
    "a5e-ag_prismatic-wall": (NEAR, "the same seven layers, damage and ways to destroy them"),
    "a5e-ag_private-sanctum": (NEAR, "the same protections and 100 feet more per slot level"),
    "a5e-ag_produce-flame": (NEAR, "the same light and 1d8 fire throw, same cantrip scaling"),
    "a5e-ag_programmed-illusion": (NEAR, "the same triggered 5-minute performance and 10-minute rest"),
    "a5e-ag_project-image": (NEAR, "the same illusory double and senses, 500 miles away"),
    "a5e-ag_protection-from-energy": (
        A5E,
        "2nd level and 1 minute, not 3rd and 1 hour; more resistances per slot level",
    ),
    "a5e-ag_protection-from-evil-and-good": (NEAR, "the same protection against six creature types"),
    "a5e-ag_protection-from-poison": (NEAR, "the same cure of one poison, advantage and resistance"),
    "a5e-ag_purify-food-and-drink": (
        A5E,
        "purifies Supply by your proficiency bonus, one more per slot; range 30 feet",
    ),
    "a5e-ag_raise-dead": (A5E, "the returned creature has 3 levels of fatigue and strife, not a -4 penalty"),
    "a5e-ag_ray-of-enfeeblement": (A5E, "the target ends it with a Strength save, not a Constitution save"),
    "a5e-ag_ray-of-frost": (NEAR, "the same 1d8 cold and 10 feet off speed, same cantrip scaling"),
    "a5e-ag_regenerate": (NEAR, "the same 4d8 + 15 and a hit point each turn, limbs regrown"),
    "a5e-ag_reincarnate": (NEAR, "the same new body; its d100 table rolls A5E's heritages, an A5E-only rider"),
    "a5e-ag_remove-curse": (A5E, "ends only curses up to a spell level or CR, both growing per slot level"),
    "a5e-ag_resilient-sphere": (A5E, "broken by 15 force damage or a 4th-level dispel, not only disintegrate"),
    "a5e-ag_resistance": (NEAR, "an expertise die for dnd-sheet's d4 on one save (a minor edit)"),
    "a5e-ag_resurrection": (PRICE, "the diamond is worth 2,500 gp, not 1,000, consumed alike; the same return"),
    "a5e-ag_reverse-gravity": (RANGE, "the same reversed gravity and Dexterity save to hold on"),
    "a5e-ag_revivify": (NEAR, "the same return with 1 hit point"),
    "a5e-ag_rope-trick": (A5E, "its material, a 50 gp silver chain, is consumed; dnd-sheet's is not"),
    "a5e-ag_sacred-flame": (NEAR, "the same 1d8 radiant ignoring cover and cantrip scaling"),
    "a5e-ag_sanctuary": (NEAR, "the same Wisdom save to attack the warded creature"),
    "a5e-ag_scorching-ray": (NEAR, "the same three 2d6 fire rays and one more per slot level"),
    "a5e-ag_scrying": (
        PRICE,
        "a crystal focus of no set price, not 1,000 gp; the book's DC table mirrors the save table",
    ),
    "a5e-ag_secret-chest": (NEAR, "the same ethereal chest and 5% a day after 60 days"),
    "a5e-ag_see-invisibility": (NEAR, "the same sight of the invisible and the Ethereal Plane"),
    "a5e-ag_seeming": (NEAR, "the same disguise of many creatures"),
    "a5e-ag_sending": (NEAR, "the same 25 words anywhere and 5% across planes"),
    "a5e-ag_sequester": (NEAR, "the same hiding and suspended animation"),
    "a5e-ag_shapechange": (NEAR, "the same forms by CR, proficiencies and reverting"),
    "a5e-ag_shatter": (NEAR, "the same 3d8 thunder and scaling"),
    "a5e-ag_shield": (NEAR, "the same +5 AC and magic missile protection"),
    "a5e-ag_shield-of-faith": (A5E, "the AC bonus grows by 1 every three slot levels above 1st"),
    "a5e-ag_shillelagh": (NEAR, "the same d8 magic weapon using your spellcasting ability"),
    "a5e-ag_shocking-grasp": (NEAR, "the same 1d8 lightning, no reactions, advantage against metal"),
    "a5e-ag_silence": (NEAR, "the same silence, deafness and thunder immunity"),
    "a5e-ag_silent-image": (NEAR, "the same purely visual illusion"),
    "a5e-ag_simulacrum": (A5E, "the duplicate cannot cast spells of 7th level or higher"),
    "a5e-ag_sleep": (A5E, "2d10 more hit points per slot level, not 2d8; rattles if it sleeps no one; range 60 feet"),
    "a5e-ag_sleet-storm": (A5E, "2nd level, not 3rd; range 120 feet, not 150"),
    "a5e-ag_slow": (A5E, "A5E's slowed condition and rattled on a success, not dnd-sheet's list of penalties"),
    "a5e-ag_spare-the-dying": (NEAR, "the same stabilizing"),
    "a5e-ag_speak-with-animals": (NEAR, "the same speech with beasts"),
    "a5e-ag_speak-with-dead": (RANGE, "the same five questions"),
    "a5e-ag_speak-with-plants": (NEAR, "the same plant speech and terrain change"),
    "a5e-ag_spider-climb": (A5E, "one more target per slot level above 2nd"),
    "a5e-ag_spike-growth": (RANGE, "the same 2d4 per 5 feet and the hidden spikes"),
    "a5e-ag_spirit-guardians": (A5E, "3d6 (1d6 per slot level), not 3d8 (1d8 per slot level)"),
    "a5e-ag_spiritual-weapon": (NEAR, "the same 1d8 + modifier force weapon and 1d8 per two slot levels"),
    "a5e-ag_stinking-cloud": (A5E, "the area grows 5 feet every two slot levels; range 120 feet, not 90"),
    "a5e-ag_stone-shape": (A5E, "one more target per slot level above 4th"),
    "a5e-ag_stoneskin": (A5E, "a 7th-level slot adds resistance to magical weapon damage"),
    "a5e-ag_storm-of-vengeance": (NEAR, "the same storm rounds and damage"),
    "a5e-ag_suggestion": (A5E, "higher slots lengthen it from 24 hours up to until dispelled"),
    "a5e-ag_sunbeam": (A5E, "an 8th-level slot adds 1d8 damage"),
    "a5e-ag_sunburst": (A5E, "a 9th-level slot adds 2d6 damage; range 120 feet, not 150"),
    "a5e-ag_symbol": (A5E, "a confusion glyph (A5E's confused condition) instead of insanity; glyphs 20 feet apart"),
    "a5e-ag_telekinesis": (
        A5E,
        "the target checks against your spell save DC, not a contest; no concentration at 8th",
    ),
    "a5e-ag_telepathic-bond": (A5E, "evocation, not divination, and 1d4 more hours per slot level"),
    "a5e-ag_teleport": (A5E, "a ritual in A5E's record (dnd-sheet's is not) and other familiarity odds in its table"),
    "a5e-ag_teleportation-circle": (RANGE, "the same portal to a known circle"),
    "a5e-ag_thaumaturgy": (NEAR, "the same minor wonders"),
    "a5e-ag_thunderwave": (NEAR, "the same 2d8 thunder and 10-foot push and scaling"),
    "a5e-ag_time-stop": (NEAR, "the same 1d4 + 1 turns and the same end conditions"),
    "a5e-ag_tiny-hut": (
        A5E,
        "creatures and objects pass through the dome freely; it keeps out only weather and magic",
    ),
    "a5e-ag_tongues": (NEAR, "the same understanding and being understood"),
    "a5e-ag_transport-via-plants": (RANGE, "the same path between plants"),
    "a5e-ag_tree-stride": (A5E, "one more creature within reach per slot level above 5th"),
    "a5e-ag_true-polymorph": (
        NEAR,
        "the same three transformations; a save against an A5E alignment trait is A5E-only",
    ),
    "a5e-ag_true-resurrection": (A5E, "a new body costs 50,000 gp of diamonds, consumed"),
    "a5e-ag_true-seeing": (NEAR, "the same 120-foot truesight and secret doors"),
    "a5e-ag_true-strike": (NEAR, "the same advantage on your first attack against the target"),
    "a5e-ag_unseen-servant": (A5E, "one more servant per slot level above 1st"),
    "a5e-ag_vampiric-touch": (NEAR, "the same 3d6 necrotic healing you by half, scaling"),
    "a5e-ag_vicious-mockery": (A5E, "1d6 psychic per die, not 1d4"),
    "a5e-ag_wall-of-fire": (NEAR, "the same 5d8 fire wall and scaling"),
    "a5e-ag_wall-of-force": (A5E, "broken by 25 force damage or a 5th-level dispel; an enclosed creature may escape"),
    "a5e-ag_wall-of-ice": (NEAR, "the same 10d6 and 5d6 cold and scaling"),
    "a5e-ag_wall-of-stone": (NEAR, "the same panels, hit points and permanence"),
    "a5e-ag_wall-of-thorns": (NEAR, "the same 7d8 piercing and slashing and scaling"),
    "a5e-ag_warding-bond": (A5E, "1 more hour per slot level above 2nd"),
    "a5e-ag_water-breathing": (NEAR, "the same water breathing for 24 hours"),
    "a5e-ag_water-walk": (A5E, "no ritual in A5E's record and 1 more hour per slot level"),
    "a5e-ag_web": (A5E, "higher slots summon one to three giant wolf spiders"),
    "a5e-ag_weird": (NEAR, "the same fear and 4d10 psychic each turn"),
    "a5e-ag_wind-walk": (NEAR, "the same cloud form at 300 feet and the same reverting"),
    "a5e-ag_wind-wall": (A5E, "the damage grows by 1d8 per slot level above 3rd"),
    "a5e-ag_wish": (NEAR, "the same uses and the same stress"),
    "a5e-ag_word-of-recall": (NEAR, "the same teleport to your sanctuary"),
    "a5e-ag_zone-of-truth": (A5E, "liars take 2d4 psychic damage and may give themselves away"),
}


if __name__ == "__main__":
    sys.exit(main())
