"""`uv run python -m tools.a5esrd.spell_fill`: what the A5E SRD's spell chapter gives Open5e's `a5e-ag` spells.

Open5e's A5E Adventurer's Guide spell records (`var/open5e/raw/spells/a5e-ag.json`, 371) leave out the stat block's
Target, Area and Saving Throw lines and every material component's text, cost and consumption; a few have no classes,
a few lose a rule, a table or a conjured creature's stat block. The A5E SRD's chapter 11 «Spellcasting»
(`var/a5esrd/raw/a5e_srd_11.pdf`, git-ignored; https://a5esrd.com/s/a5e_srd_11.pdf, CC BY 4.0) has every spell whole.
This reads the chapter (`tools.a5esrd.spells.read_chapter_11`), matches each spell to its Open5e record by name
(`normalise_name`) and writes:

- `tools/open5e/a5e_spell_fill.json` (`A5E_SPELL_FILL`): Open5e key → the PDF's `name`, `page`, `target`, `area`,
  `saving_throw`, `material_text`, `material_cost`, `material_consumed`, `classes`, and the book's corrections:
  `casting_time`, `range`, `duration` where they disagree with Open5e's, `text` (and `higher_level`) where Open5e's
  text lacks a rule (`PDF_TEXT`, read by hand), `extras` (the tables and stat blocks Open5e's text lacks). The Open5e
  mapper (`tools.open5e.map.with_pdf_fill`) and the same-name comparison (`tools.a5esrd.spell_dedupe`) read it.
- `content/open5e/spell/a5e-ag-pdf.md`: what was read with a remark or not at all, the spells matched on one side
  only, what was taken from the PDF and what stayed Open5e's, with why (names, fields and mechanics tokens only).

The book is the source of truth where it and Open5e disagree on a rule (controller's ruling, 2026-12-05): structured
fields take the book's value; a text lacking a rule the book has takes the book's rules text; a text that only words
the same rule otherwise stays Open5e's (`KEPT_TEXT`). The book's rare versions («Rare: …» paragraphs) are left out, as
Open5e leaves them out: a rare version is a spell of its own, learned only from a scroll or by research.

The same inputs give the same bytes.
"""

import argparse
import logging
import re
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from tools.a5esrd.dedupe import SPELL_EFFECTS, mechanics
from tools.a5esrd.spell_dedupe import RAW, casting, duration, spell_range
from tools.a5esrd.spells import CHAPTER_11_PDF, RAW_CHAPTER_11, ParsedSpells, RawSpell, read_chapter_11
from tools.open5e.common import A5E_SPELL_FILL, OUT_DIR, normalise_name, read_json, write_json
from tools.open5e.map import SCHOOL_FIXES

logger = logging.getLogger("tools.a5esrd.spell_fill")

REPORT_NAME = "a5e-ag-pdf.md"
#: A rare version's paragraph («**Rare: Agile Accelerando.** …»): left out (a spell of its own, as Open5e has it).
_RARE = re.compile(r"^\*\*Rare:")
#: A table's caption or rows, and a conjured creature's stat block title («**CELESTIAL CREATURE**», read to the end).
_TABLE = re.compile(r"^(?:\||\*\*Table: [^*]+\*\*$)")
_STAT_TITLE = re.compile(r"^\*\*[A-Z][A-Z ’'(),-]+\*\*$")

#: Spells whose Open5e text lacks a rule the book has, read by hand (2026-12-05): their rules text is the book's
#: (`higher`: their higher-levels text too). Key → (why, in our own words; whether the higher-levels text is taken).
PDF_TEXT: dict[str, tuple[str, bool]] = {
    "a5e-ag_color-spray": ("Open5e's text lacks the 6d10 hit points the spell affects", False),
    "a5e-ag_detect-thoughts": (
        "other barriers (wood or dirt, a foot of stone, an inch of metal) and the scan finds only Intelligence 4 or "
        "higher; Open5e's higher-levels number is garbled",
        True,
    ),
    "a5e-ag_feeblemind": ("Open5e's text lacks the Intelligence saving throw", False),
    "a5e-ag_magic-jar": ("the caster's body is unconscious; the host's death save is against the spell's DC", False),
    "a5e-ag_true-polymorph": ("Open5e's text lacks the Charisma save against a new alignment trait", False),
}
#: Spells whose texts the token comparison calls different but which word the same rule otherwise, read by hand
#: (2026-12-05): Open5e's text stays. Key → why.
KEPT_TEXT: dict[str, str] = {
    "a5e-ag_antipathysympathy": "the same saves and effects, worded otherwise",
    "a5e-ag_circular-breathing": "the same durations by level, worded otherwise",
    "a5e-ag_clairvoyance": "Open5e names truesight as an example; the same sensor",
    "a5e-ag_control-water": "a 25% chance is the book's 1 on a d4",
    "a5e-ag_darkness": "the same dispelling of light of 2nd level or lower, worded otherwise",
    "a5e-ag_daylight": "the same dispelling of darkness of 3rd level or lower, worded otherwise",
    "a5e-ag_dimension-door": "Open5e keeps two examples of distance and direction; the same teleport",
    "a5e-ag_dominate-monster": "the book refers to dominate beast; Open5e spells the same rules out",
    "a5e-ag_dominate-person": "the book refers to dominate beast; Open5e spells the same rules out",
    "a5e-ag_enthrall": "the same ending, worded otherwise",
    "a5e-ag_etherealness": "10 force damage per 5 feet is twice the feet moved",
    "a5e-ag_faerie-fire": "the same outline and dim light; the book's area is its Area line",
    "a5e-ag_freedom-of-movement": "the same immunities, worded otherwise",
    "a5e-ag_inflict-wounds": "the same attack and damage; Open5e adds flavour",
    "a5e-ag_power-word-kill": "the same 50 damage over 100 hit points",
    "a5e-ag_teleport": "the same text, a number written otherwise; the table is added",
    "a5e-ag_time-stop": "the same text, a number written otherwise",
    "a5e-ag_wall-of-force": "the same 25 force damage at once",
}


@dataclass(frozen=True)
class Matched:
    """The PDF's spells matched to Open5e's records: (key, record, spell) by key, and the names on one side only."""

    pairs: list[tuple[str, dict, RawSpell]]
    pdf_only: list[RawSpell]
    open5e_only: list[dict]


def match(spells: Iterable[RawSpell], records: Iterable[dict]) -> Matched:
    """Each PDF spell with the Open5e record of the same name (`normalise_name`: «Arcanist’s» = «Arcanist's»)."""
    by_name = {normalise_name(record["name"]): record for record in records}
    pairs, pdf_only, seen = [], [], set()
    for spell in spells:
        record = by_name.get(normalise_name(spell.name))
        if record is None or record["key"] in seen:
            pdf_only.append(spell)
            continue
        seen.add(record["key"])
        pairs.append((record["key"], record, spell))
    open5e_only = sorted((r for r in by_name.values() if r["key"] not in seen), key=lambda r: r["key"])
    return Matched(sorted(pairs, key=lambda pair: pair[0]), pdf_only, open5e_only)


@dataclass(frozen=True)
class Parts:
    """A PDF spell's description in parts: the rules text (no rare versions), its tables, its stat block."""

    rules: str
    tables: list[str]
    stat_block: list[str]


def parts(spell: RawSpell) -> Parts:
    rules: list[str] = []
    tables: list[str] = []
    stat_block: list[str] = []
    for paragraph in spell.description.split("\n\n") if spell.description else []:
        if stat_block or _STAT_TITLE.match(paragraph):
            stat_block.append(paragraph)
        elif _TABLE.match(paragraph):
            tables.append(paragraph)
        elif not _RARE.match(paragraph):
            rules.append(paragraph)
    return Parts("\n\n".join(rules), tables, stat_block)


@dataclass(frozen=True)
class Corrections:
    """What the book corrects in an Open5e record: fields (name → (Open5e's, the book's)), the rules text (why) and
    the higher-levels text, the extras added (tables, a stat block); and what stays Open5e's though they differ
    (fields with no value in the book; a text worded otherwise: why)."""

    fields: dict[str, tuple[str, str]]
    text: str | None
    higher: bool
    tables: list[str]
    stat_block: list[str]
    kept_fields: dict[str, tuple[str, str]]
    kept_text: str | None
    unread: str | None  # a text difference read by no one yet, or a field the ruling does not name


def corrections(record: dict, spell: RawSpell) -> Corrections:
    found = parts(spell)
    fields, kept = {}, {}
    open5e_casting, book_casting = (
        casting(record.get("casting_time") or ""),
        casting(_REACTION.sub("", spell.casting_time)),
    )
    if open5e_casting != book_casting:
        fields["casting time"] = (open5e_casting, spell.casting_time)
    ranges = spell_range(record.get("range_text")), _pdf_range(spell.range)
    if not _same_range(*ranges):
        (fields if spell.range else kept)["range"] = (ranges[0], _book_range(spell.range) or "(no Range line)")
    if duration(record.get("duration")) != duration(spell.duration):
        fields["duration"] = (duration(record.get("duration")), spell.duration)
    open5e_letters = _letters(*(bool(record.get(flag)) for flag in ("verbal", "somatic", "material")))
    if open5e_letters != _letters(spell.verbal, spell.somatic, spell.material):
        fields["components"] = (open5e_letters, _letters(spell.verbal, spell.somatic, spell.material))
    school = str((record.get("school") or {}).get("key") or "")
    others = [
        f"{name}: Open5e {theirs} / PDF {ours}"
        for name, theirs, ours in (
            ("level", record.get("level"), spell.level),
            ("school", SCHOOL_FIXES.get(school, school), spell.school),
            ("ritual", bool(record.get("ritual")), spell.ritual),
            ("concentration", bool(record.get("concentration")), spell.concentration),
        )
        if theirs != ours
    ]
    difference = _differ(_tokens(found.rules + "\n\n" + (spell.higher_levels or "")), _tokens(_open5e_text(record)))
    key = record["key"]
    text = PDF_TEXT[key][0] if key in PDF_TEXT else None
    kept_text = KEPT_TEXT.get(key) if difference and text is None else None
    unread = "; ".join([*others, *([difference] if difference and text is None and kept_text is None else [])])
    tables = found.tables if found.tables and "\n|" not in "\n" + (record.get("desc") or "") else []
    stat_block = found.stat_block if found.stat_block and "Armor Class" not in (record.get("desc") or "") else []
    higher = key in PDF_TEXT and PDF_TEXT[key][1]
    return Corrections(fields, text, higher, tables, stat_block, kept, kept_text, unread or None)


def fill_of(spell: RawSpell, record: dict | None = None) -> dict:
    """What the PDF gives a spell (`A5E_SPELL_FILL`'s entry): what Open5e's record lacks and, with the record, the
    book's corrections."""
    found = corrections(record, spell) if record is not None else None
    book = found.fields if found is not None else {}
    return {
        "name": spell.name,
        "page": spell.page,
        "target": spell.target,
        "area": spell.area,
        "saving_throw": spell.saving_throw,
        "material_text": spell.material_text,
        "material_cost": spell.material_cost,
        "material_consumed": spell.material_consumed,
        "classes": spell.classes,
        "casting_time": _REACTION.sub("", spell.casting_time) if "casting time" in book else None,
        "range": _book_range(spell.range) if "range" in book else None,
        "duration": spell.duration if "duration" in book else None,
        "components": book["components"][1] if "components" in book else None,
        "text": parts(spell).rules if found is not None and found.text else None,
        "higher_level": spell.higher_levels if found is not None and found.higher else None,
        "extras": [*found.tables, *found.stat_block] if found is not None else [],
    }


def _open5e_text(record: dict) -> str:
    return (record.get("desc") or "") + "\n\n" + (record.get("higher_level") or "")


def _tokens(text: str) -> set[str]:
    return set(mechanics(text, extra=SPELL_EFFECTS))


def _differ(pdf: set[str], open5e: set[str]) -> str | None:
    only_pdf, only_open5e = sorted(pdf - open5e), sorted(open5e - pdf)
    if not only_pdf and not only_open5e:
        return None
    return f"text: only the PDF {', '.join(only_pdf) or '-'}; only Open5e {', '.join(only_open5e) or '-'}"


def _letters(verbal: bool, somatic: bool, material: bool) -> str:
    return "".join(letter for letter, flag in zip("VSM", (verbal, somatic, material), strict=True) if flag) or "-"


def disagreements(record: dict, spell: RawSpell) -> list[str]:
    """Where the PDF and Open5e's record disagree on a field Open5e has (each as «field: Open5e … / PDF …»), and the
    mechanics tokens (`tools.a5esrd.dedupe.mechanics`) only one of their rules texts with the higher-levels text
    names (the book's rare versions, tables and stat blocks apart)."""
    school = str((record.get("school") or {}).get("key") or "")
    ranges = spell_range(record.get("range_text")), _pdf_range(spell.range)
    fields = (
        ("level", record.get("level"), spell.level),
        ("school", SCHOOL_FIXES.get(school, school), spell.school),
        ("casting time", casting(record.get("casting_time") or ""), casting(_REACTION.sub("", spell.casting_time))),
        ("ritual", bool(record.get("ritual")), spell.ritual),
        ("range", ranges[0], ranges[1] if not _same_range(*ranges) else ranges[0]),
        ("duration", duration(record.get("duration")), duration(spell.duration)),
        ("concentration", bool(record.get("concentration")), spell.concentration),
        (
            "components",
            _letters(*(bool(record.get(flag)) for flag in ("verbal", "somatic", "material"))),
            _letters(spell.verbal, spell.somatic, spell.material),
        ),
    )
    found = [
        f"{name}: Open5e {theirs} / PDF {'(none)' if ours == '' else ours}"
        for name, theirs, ours in fields
        if theirs != ours
    ]
    book = parts(spell).rules + "\n\n" + (spell.higher_levels or "")
    text = _differ(_tokens(book), _tokens(_open5e_text(record)))
    return found + ([text] if text else [])


#: «1 reaction which you take when you or a creature within range falls» (Feather Fall): a trigger, no casting time.
_REACTION = re.compile(r"\s*,?\s*which you take when.*$", re.IGNORECASE)


def _pdf_range(text: str) -> str:
    """The PDF's range as `spell_range` normalises Open5e's: A5E's band word and its parenthesis dropped («Medium (60
    feet)», «Medium 60 (feet)» → «60 feet»; «Special (30-foot radius)» → «30-foot radius»)."""
    plain = re.sub(r"^(?:Short|Medium|Long|Special)\b\s*", "", text, flags=re.IGNORECASE)
    return " ".join(plain.replace("(", " ").replace(")", " ").split()).casefold().replace(",", "") or (
        "special" if text.strip() else ""
    )


def _book_range(text: str) -> str:
    """The book's range as Open5e words A5E's: «Medium (60 feet)», «Special (500 miles)» → «60 feet», «500 miles»;
    «Special», «Same plane» as they are."""
    found = re.fullmatch(r"(?:Short|Medium|Long|Special)\s*\((?P<inner>.+)\)", text.strip())
    return found["inner"] if found else text.strip()


def _same_range(open5e: str, pdf: str) -> bool:
    """The same range, or the same distance said otherwise («30 feet» / «30-foot radius»); no range in the book is
    no disagreement to take."""
    numbers = re.findall(r"\d+", open5e)
    return open5e == pdf or (bool(numbers) and numbers == re.findall(r"\d+", pdf))


def report(parsed: ParsedSpells, matched: Matched) -> str:
    """`a5e-ag-pdf.md`: what was read with a remark, the spells on one side only, what was taken from the PDF and
    what stayed Open5e's."""
    found = [(record, spell, corrections(record, spell)) for _, record, spell in matched.pairs]
    taken = [c for c in found if c[2].fields or c[2].text or c[2].tables or c[2].stat_block]
    kept = [c for c in found if c[2].kept_fields or c[2].kept_text]
    unread = [c for c in found if c[2].unread]
    filled = [
        spell
        for _, record, spell in matched.pairs
        if spell.target or spell.area or spell.saving_throw or (record.get("material") and spell.material_text)
    ]
    lines = [
        "# A5E spells (Adventurer's Guide): what the A5E SRD's spell chapter gives Open5e's records",
        "",
        "Written by `uv run python -m tools.a5esrd.spell_fill` from the A5E SRD's chapter 11 «Spellcasting»",
        f"({CHAPTER_11_PDF}) and Open5e's `a5e-ag` spells. Do not edit: run it again. Open5e's records leave out",
        "the Target, Area and Saving Throw lines and every material's text, cost and consumption; the PDF gives them",
        "(`tools/open5e/a5e_spell_fill.json`): the lines open the spell's text, the material goes into its",
        "components, and the PDF's classes go where Open5e gives none (A5E's Herald as the Paladin). Where the two",
        "disagree on a rule, the book is the source of truth (controller's ruling, 2026-12-05): its casting time,",
        "range and duration replace Open5e's; where Open5e's text lacks a rule the book has, the book's rules text",
        "replaces it (each read by hand); the tables and conjured creatures' stat blocks Open5e's text lacks are",
        "added after it. A text that only words the same rule otherwise stays Open5e's (read by hand, the reason",
        "below). The book's rare versions («Rare: …» paragraphs) are left out, as Open5e leaves them out: a rare",
        "version is a spell of its own, learned only from a scroll or by research.",
        "",
        f"Spells read from the PDF: {len(parsed.spells)}; matched to Open5e's records: {len(matched.pairs)};",
        f"completed (a line or a material): {len(filled)}; corrected from the book: {len(taken)}; differing but kept",
        f"Open5e's: {len(kept)}; not yet read by hand: {len(unread)}.",
        "",
        f"## Matched on one side only ({len(matched.pdf_only) + len(matched.open5e_only)})",
        "",
    ]
    lines += [f"- In the PDF, not in Open5e: {spell.name} (p. {spell.page})" for spell in matched.pdf_only]
    lines += [f"- In Open5e, not in the PDF: {record['name']} (`{record['key']}`)" for record in matched.open5e_only]
    if not matched.pdf_only and not matched.open5e_only:
        lines.append("None.")
    lines += ["", f"## Read with a remark or not read ({len(parsed.remarks)})", ""]
    lines += [f"- {r.name or '(outside a spell)'} (p. {r.page}): {r.what}" for r in parsed.remarks] or ["None."]
    lines += ["", f"## Taken from the book ({len(taken)})", ""]
    for _, spell, fixed in sorted(taken, key=lambda c: c[1].name.casefold()):
        what = [f"{name}: Open5e {theirs} → the book's {ours}" for name, (theirs, ours) in fixed.fields.items()]
        if fixed.text:
            what.append(f"the rules text{' and higher levels' if fixed.higher else ''} the book's: {fixed.text}")
        if fixed.tables:
            what.append(f"{sum(t.startswith('|') for t in fixed.tables)} table(s) added, Open5e's text has none")
        if fixed.stat_block:
            what.append("the stat block added, Open5e's text has none")
        lines.append(f"- {spell.name} (p. {spell.page}): " + "; ".join(what))
    if not taken:
        lines.append("None.")
    lines += ["", f"## Open5e's kept though they differ ({len(kept)})", ""]
    for _, spell, fixed in sorted(kept, key=lambda c: c[1].name.casefold()):
        what = [f"{name}: Open5e {theirs}, the book {ours}" for name, (theirs, ours) in fixed.kept_fields.items()]
        if fixed.kept_text:
            what.append(f"text: {fixed.kept_text}")
        lines.append(f"- {spell.name} (p. {spell.page}): " + "; ".join(what))
    if not kept:
        lines.append("None.")
    lines += ["", f"## Not yet read by hand ({len(unread)})", ""]
    lines += [f"- {spell.name} (p. {spell.page}): {fixed.unread}" for _, spell, fixed in unread] or ["None."]
    return "\n".join(lines) + "\n"


def run(pdf: Path, raw: Path, fill_path: Path, report_path: Path) -> tuple[ParsedSpells, Matched]:
    parsed = read_chapter_11(pdf)
    content = read_json(raw)
    assert isinstance(content, dict)
    matched = match(parsed.spells, content["results"])
    write_json(fill_path, {key: fill_of(spell, record) for key, record, spell in matched.pairs})
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_bytes(report(parsed, matched).encode("utf-8"))
    for _, record, spell in matched.pairs:
        if unread := corrections(record, spell).unread:
            logger.warning("%s: %s; not read by hand (`PDF_TEXT`, `KEPT_TEXT`)", record["key"], unread)
    return parsed, matched


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.a5esrd.spell_fill", description=__doc__.split("\n")[0])
    parser.add_argument("--pdf", type=Path, default=RAW_CHAPTER_11, help="the A5E SRD's chapter 11 PDF")
    parser.add_argument("--raw", type=Path, default=RAW, help="Open5e's a5e-ag spells (default: var/open5e/raw)")
    parser.add_argument("--out", type=Path, default=A5E_SPELL_FILL, help="the fill file")
    parser.add_argument("--report", type=Path, default=OUT_DIR / "spell" / REPORT_NAME, help="the report")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if not args.pdf.exists():
        logger.error("%s is missing: download %s there first", args.pdf, CHAPTER_11_PDF)
        return 1
    if not args.raw.exists():
        logger.error("%s is missing: run `python -m tools.open5e.fetch` first", args.raw)
        return 1
    parsed, matched = run(args.pdf, args.raw, args.out, args.report)
    logger.info(
        "chapter 11: %d spells read, %d matched, %d in the PDF only, %d in Open5e only, %d remarks",
        *(len(parsed.spells), len(matched.pairs), len(matched.pdf_only), len(matched.open5e_only)),
        len(parsed.remarks),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
