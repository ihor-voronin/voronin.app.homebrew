"""The Dungeon Delver's Guide's spells (A5E SRD «Exploring the Dungeon», chapter «Dungeon Spells») → `RawSpell`s.

The chapter, as `tools.a5esrd.pdf` reads it (two columns, lines with their font and size), has two parts:

- **Spell lists** («Spell Lists», 20 points): a class heading «<Class> Spells» (16), level headings («Cantrips»,
  «2nd-Level», 14) and entries «**Magic Map** (div): Create a map …» (11, the name bold, a summary that may wrap; a
  rare spell's summary opens «Rare spell.»). A list runs on across columns and pages until the next class heading.
- **Spell entries**: a name (16 points, wrapped lines joined; a rare spell's «Shocking Grasp rare spell: Amber Prince’s
  Shocking Grasp»), an italic level line («4th-level (divination; arcane, communication, …)», «Cantrip (evocation;
  …)»), stat lines with a bold label («**Classes:** …», «**Casting Time:** 1 action (ritual)», «**Range:** Short (30
  feet)», «**Target:**», «**Area:**», «**Components:** V, S, M (… worth at least 1,000 gp, consumed by the spell)»,
  «**Duration:** Concentration (1 minute)», «**Saving Throw:**»; a stat runs on in a line opening in lower case or
  inside an open parenthesis), then the rules text up to the next name. Paragraphs: a first line indented (36 points),
  a bold run-in heading («**Area Suppression:**», «**Cast at Higher Levels.**», «**Rare: Finor’s Imprisoning
  Skeletal Hands.**», a bold heading that wraps going on in bold), a numbered item («1. Squid-like»), or a big gap
  opens one. «**Cast at Higher Levels.**» is the spell's `higher_levels` (a cantrip's «This spell’s damage increases
  by …» too, as Open5e has A5E's cantrips); a stat block's «STR DEX CON INT WIS CHA» row is a table.

A spell's classes come from the lists (dnd-sheet's class keys: `bard` …); its own «Classes:» line is kept
(`stated_classes`) and every difference between the two is listed, as are a list entry no spell has, a name, level
or school the list gives otherwise, a higher-levels text naming another level, a level line set with «:» for «;», and
anything not read. Nothing is guessed: a spell whose name, level line or stats cannot be read is not given.

`parse_spells` is pure (tested on hand-made lines); `read_spells` reads the PDF. `RawSpell.open5e_record` is the
spell as an Open5e v2 spell record (`tools.open5e.map.map_spell`'s input). `uv run python -m tools.a5esrd.spells
[--json PATH]` prints what the DDG's spells and the Gazette's items parse to (`--json`: all of it as JSON).
"""

import argparse
import json
import logging
import re
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

from tools.a5esrd.parse import BULLET, Block, Line, Table, Word, parse_type_line, render_words
from tools.open5e.common import REPO
from tools.open5e.map import CLASSES

DOCUMENT = "a5e-ddg"
PDF = "https://a5esrd.com/s/A5E-SRD-DDG-1-Player-Options.pdf"
RAW_PDF = REPO / "var" / "a5esrd" / "raw" / "A5E-SRD-DDG-1-Player-Options.pdf"
logger = logging.getLogger("tools.a5esrd.spells")

CHAPTER = "Dungeon Spells"
LISTS = "Spell Lists"

#: Font sizes (points): the book's parts 26, a chapter's sections («Spell Lists») 20, spell names and class headings
#: 16, list levels 14, text 11.
PART_SIZE = 25.0
SECTION_SIZE = 19.0
NAME_SIZE = 15.5
LEVEL_SIZE = 13.5
#: A line this far below the previous one (same column) opens a paragraph; lines are 12.6 apart.
PARAGRAPH_GAP = 19.5
#: A first line indented this far (points) or more opens a paragraph (the book's is 36).
FIRST_INDENT = 24.0

SCHOOLS = {
    "abjuration": "abj",
    "conjuration": "con",
    "divination": "div",
    "enchantment": "enc",
    "evocation": "evo",
    "illusion": "ill",
    "necromancy": "nec",
    "transmutation": "tra",
}
#: dnd-sheet's spellcasting classes (`tools.open5e.map.CLASSES`' values).
CLASS_KEYS = frozenset(CLASSES.values())
STATS = ("Classes", "Casting Time", "Range", "Target", "Area", "Components", "Duration", "Saving Throw")
REQUIRED_STATS = ("Classes", "Casting Time", "Range", "Components", "Duration")


@dataclass(frozen=True)
class ListEntry:
    class_key: str  # «bard»; a class dnd-sheet lacks stays as the book words it, lower case
    level: int  # 0 for a cantrip
    name: str
    school: str  # the book's three letters: «div»
    summary: str
    page: int


@dataclass
class RawSpell:
    name: str
    page: int
    level: int  # 0 for a cantrip
    school: str  # «evocation»
    tags: list[str]  # A5E's spell tags: «arcane», «lightning» …
    rare: bool  # A5E's «rare spell»
    rare_of: str | None  # the spell it is a rare version of: «Shocking Grasp»
    classes: list[str]  # dnd-sheet's class keys, from the book's spell lists (sorted)
    stated_classes: list[str]  # the entry's own «Classes:» line, lower case, in its order
    casting_time: str  # «1 action», «10 minutes» («(ritual)» dropped)
    ritual: bool
    range: str  # as the book has it: «Medium (60 feet)», «Touch»
    target: str | None
    area: str | None
    saving_throw: str | None
    verbal: bool
    somatic: bool
    material: bool
    material_text: str | None  # the parenthesis: «opal worth at least 1,000 gp, consumed by the spell»
    material_cost: int | None  # gp
    material_consumed: bool
    duration: str  # without «Concentration»: «1 minute»
    concentration: bool
    description: str  # Markdown, paragraphs apart by a blank line
    higher_levels: str | None
    rare_variants: list[str] = field(default_factory=list)  # «Rare: <name>.» paragraphs in the description

    def open5e_record(self) -> dict:
        """The spell as an Open5e v2 spell record, the fields `tools.open5e.map.map_spell` reads (the range as
        Open5e gives A5E's: «60 feet» for «Medium (60 feet)»)."""
        return {
            "key": f"{DOCUMENT}_{_slug(self.name)}",
            "name": self.name,
            "level": self.level,
            "school": {"name": self.school.capitalize(), "key": self.school},
            "classes": [{"name": key.capitalize(), "key": f"srd_{key}"} for key in self.classes],
            "casting_time": _open5e_casting_time(self.casting_time),
            "reaction_condition": None,
            "ritual": self.ritual,
            "range_text": _open5e_range(self.range),
            "verbal": self.verbal,
            "somatic": self.somatic,
            "material": self.material,
            "material_specified": self.material_text or "",
            "material_cost": f"{self.material_cost:.2f}" if self.material_cost is not None else None,
            "material_consumed": self.material_consumed,
            "duration": self.duration,
            "concentration": self.concentration,
            "desc": self.description,
            "higher_level": self.higher_levels or "",
        }


@dataclass(frozen=True)
class Remark:
    page: int
    name: str  # the spell's name, or «» outside one
    what: str


@dataclass
class ParsedSpells:
    spells: list[RawSpell]
    lists: list[ListEntry]
    remarks: list[Remark]  # what was read with a remark or not read at all


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.casefold().replace("’", "").replace("'", "")).strip("-")


def name_key(name: str) -> str:
    """Letters and digits only, lower case: the lists' «Thunder Bolt» is the entry «Thunderbolt»."""
    return re.sub(r"[^a-z0-9]", "", name.casefold())


# --- stat lines -----------------------------------------------------------------------------------------------------

_LEVEL_LINE = re.compile(
    r"(?:(?P<cantrip>Cantrip)|(?P<level>\d)(?:st|nd|rd|th)-level)\s*\((?P<school>[a-z]+)\s*(?P<mark>[;:])\s*"
    r"(?P<tags>[^)]*)\)",
    re.IGNORECASE,
)
_RARE_NAME = re.compile(r"(?P<of>.+?)\s+rare spell:\s*(?P<name>.+)", re.IGNORECASE)
_STAT = re.compile(r"(?P<label>" + "|".join(STATS) + r"):\s*(?P<value>.*)")
_COMPONENTS = re.compile(r"(?P<letters>[VSM](?:\s*,\s*[VSM])*)\s*(?:\((?P<material>.*)\))?")
_COST = re.compile(r"worth at least\s+(?P<cost>[\d,]+)\s*(?:gp|gold)\b", re.IGNORECASE)
_CONSUMED = re.compile(r"\bconsumed\b", re.IGNORECASE)
_CONCENTRATION = re.compile(r"Concentration\s*\((?P<duration>.+)\)", re.IGNORECASE)
_RITUAL = re.compile(r"\s*\(ritual\)$", re.IGNORECASE)
_HIGHER = re.compile(r"^\*\*Cast at Higher Levels\.?\*\*\s*")
_CANTRIP_SCALING = re.compile(r"^This spell[’']s damage increases by\b")
_RARE_VARIANT = re.compile(r"^\*\*Rare:\s*(?P<name>.+?)\.\*\*")
_ABOVE = re.compile(r"\babove (?P<level>\d)(?:st|nd|rd|th)\b")
_LIST_LEVEL = re.compile(r"(?:(?P<cantrips>Cantrips)|(?P<level>\d)(?:st|nd|rd|th)-Level)", re.IGNORECASE)
_LIST_ENTRY = re.compile(r"(?P<name>.+?)\s*\((?P<school>[a-z]{3})\):\s*(?P<summary>.*)")
_CLASS_HEADING = re.compile(r"(?P<class>[A-Za-z]+) Spells")


def _open5e_casting_time(text: str) -> str:
    """«1 action» → Open5e's `action`, «10 minutes» → `10minutes` (`tools.open5e.map`'s `CASTING_TIMES`,
    `TIMED_CAST`); any other text stays as it is (and the mapper refuses it)."""
    words = {"1 action": "action", "1 bonus action": "bonus-action", "1 reaction": "reaction"}
    if text in words:
        return words[text]
    timed = re.fullmatch(r"(\d+) (minute|hour|day|week)s?", text)
    return f"{timed[1]}{timed[2]}{'' if timed[1] == '1' else 's'}" if timed else text


def _open5e_range(text: str) -> str:
    """A5E's «Short (30 feet)» / «Medium (60 feet)» / «Long (120 feet)» → «30 feet» …, as Open5e gives A5E's."""
    match = re.fullmatch(r"(?:Short|Medium|Long)\s*\((?P<inner>.+)\)", text)
    return match["inner"] if match else text


# --- the stream -----------------------------------------------------------------------------------------------------


def chapter_blocks(blocks: Sequence[Block], chapter: str = CHAPTER) -> list[Block]:
    """The blocks from the chapter's heading (a part-size line) to the next part (or the end)."""
    start = next(
        (i for i, b in enumerate(blocks) if isinstance(b, Line) and b.size >= PART_SIZE and b.text == chapter), None
    )
    if start is None:
        return []
    end = next(
        (i for i in range(start + 1, len(blocks)) if isinstance(blocks[i], Line) and blocks[i].size >= PART_SIZE),
        len(blocks),
    )
    return list(blocks[start + 1 : end])


@dataclass
class _Entry:
    """A spell entry being read: its name lines, level line(s), stat lines and body lines."""

    name: str
    page: int
    level_lines: list[Line] = field(default_factory=list)
    stats: list[list[Line]] = field(default_factory=list)
    body: list[Line] = field(default_factory=list)
    in_body: bool = False


class _Reader:
    def __init__(self) -> None:
        self.lists: list[ListEntry] = []
        self.remarks: list[Remark] = []
        self.entries: list[_Entry] = []
        self.heading: list[Line] = []
        self.list_class: str | None = None
        self.list_level: int | None = None
        self.list_entry: list[Line] | None = None
        self.entry: _Entry | None = None

    def feed(self, block: Block) -> None:
        if isinstance(block, Table):
            name = self.entry.name if self.entry else ""
            self.remarks.append(Remark(block.page, name, f"a table not read: {block.rows[:1]}"))
            return
        if not block.words:
            return
        if block.size >= SECTION_SIZE:
            self._close_heading(None)
            self._close()
            self.list_class = None
            return
        if block.size >= NAME_SIZE:
            if not self.heading:
                self._close_list_entry()
            self.heading.append(block)
            return
        if self.heading:
            self._close_heading(block)
        if self.entry is not None:
            self._entry_line(block)
        elif self.list_class is not None:
            self._list_line(block)

    def finish(self) -> None:
        self._close_heading(None)
        self._close()

    # headings

    def _close_heading(self, after: Line | None) -> None:
        """The collected name-size lines: a class list's heading («Bard Spells») or a spell's name (an italic level
        line follows)."""
        if not self.heading:
            return
        text = render_words([line.words for line in self.heading], plain=True)
        first = self.heading[0]
        self.heading = []
        self._close()
        heading = _CLASS_HEADING.fullmatch(text)
        if heading and not (after is not None and after.starts == "I"):
            self.list_class = heading["class"].casefold()
            self.list_level = None
            return
        self.list_class = None
        if after is None or after.starts != "I":
            self.remarks.append(Remark(first.page, text, "a heading with no level line after it: not a spell"))
            return
        self.entry = _Entry(text, first.page)

    def _close(self) -> None:
        self._close_list_entry()
        if self.entry is not None:
            self.entries.append(self.entry)
        self.entry = None

    # spell lists

    def _list_line(self, line: Line) -> None:
        if line.size >= LEVEL_SIZE:
            self._close_list_entry()
            level = _LIST_LEVEL.fullmatch(line.text)
            if level is None:
                self.remarks.append(Remark(line.page, "", f"a list heading not read: «{line.text}»"))
                self.list_level = None
            else:
                self.list_level = 0 if level["cantrips"] else int(level["level"])
            return
        if line.starts == "B":
            self._close_list_entry()
            self.list_entry = [line]
        elif self.list_entry is not None:
            self.list_entry.append(line)
        else:
            self.remarks.append(Remark(line.page, "", f"a list line not read: «{line.text}»"))

    def _close_list_entry(self) -> None:
        if self.list_entry is None:
            return
        lines, self.list_entry = self.list_entry, None
        text = render_words([line.words for line in lines], plain=True)
        found = _LIST_ENTRY.fullmatch(text)
        if found is None or self.list_level is None or self.list_class is None:
            self.remarks.append(Remark(lines[0].page, "", f"a list entry not read: «{text}»"))
            return
        name, school, summary = found["name"], found["school"], found["summary"]
        self.lists.append(ListEntry(self.list_class, self.list_level, name, school, summary, lines[0].page))

    # spell entries

    def _entry_line(self, line: Line) -> None:
        entry = self.entry
        assert entry is not None
        if entry.in_body:
            entry.body.append(line)
            return
        if not entry.stats:
            text = render_words([found.words for found in entry.level_lines], plain=True)
            if line.starts == "I" and (not entry.level_lines or text.count("(") > text.count(")")):
                entry.level_lines.append(line)
                return
        if line.starts == "B" and _STAT.match(line.text):
            entry.stats.append([line])
            return
        if entry.stats:
            text = render_words([found.words for found in entry.stats[-1]], plain=True)
            if text.count("(") > text.count(")") or line.text[:1].islower():
                entry.stats[-1].append(line)
                return
        entry.in_body = True
        entry.body.append(line)


# --- spells ---------------------------------------------------------------------------------------------------------


def _spell(entry: _Entry, remarks: list[Remark]) -> RawSpell | None:
    def remark(what: str) -> None:
        remarks.append(Remark(entry.page, name, what))

    rare_name = _RARE_NAME.fullmatch(entry.name)
    name = rare_name["name"] if rare_name else entry.name
    level_text = render_words([line.words for line in entry.level_lines], plain=True)
    level = _LEVEL_LINE.fullmatch(level_text)
    if level is None:
        remark(f"level line not read: «{level_text}»; not given")
        return None
    school = level["school"].casefold()
    if school not in SCHOOLS:
        remark(f"unknown school «{school}»; not given")
        return None
    if level["mark"] == ":":
        remark(f"level line «{level_text}»: «:» read as «;»")
    stats: dict[str, str] = {}
    for lines in entry.stats:
        found = _STAT.match(render_words([line.words for line in lines], plain=True))
        assert found is not None
        if found["label"] in stats:
            remark(f"«{found['label']}» twice; the first kept")
            continue
        stats[found["label"]] = " ".join(found["value"].split())
    missing = [label for label in REQUIRED_STATS if not stats.get(label)]
    if missing:
        remark(f"no {', '.join(missing)}; not given")
        return None
    components = _COMPONENTS.fullmatch(stats["Components"])
    if components is None:
        remark(f"components not read: «{stats['Components']}»; not given")
        return None
    letters = {letter.strip() for letter in components["letters"].split(",")}
    material_text = (components["material"] or "").strip() or None
    if "M" in letters and material_text is None:
        remark("M with no material named")
    cost = _COST.search(material_text or "")
    casting = stats["Casting Time"]
    ritual = bool(_RITUAL.search(casting))
    duration = stats["Duration"]
    concentration = _CONCENTRATION.fullmatch(duration)
    description, higher, variants = _text(entry, level["cantrip"] is not None, remarks, name)
    numeric = 0 if level["cantrip"] else int(level["level"])
    if higher:
        for above in _ABOVE.finditer(higher):
            if int(above["level"]) != numeric:
                remark(f"«Cast at Higher Levels» counts from {above[0]!r} for a level {numeric} spell (kept as is)")
    if not description:
        remark("no rules text")
    return RawSpell(
        name=name,
        page=entry.page,
        level=numeric,
        school=school,
        tags=[tag.strip() for tag in level["tags"].split(",") if tag.strip()],
        rare=rare_name is not None,
        rare_of=rare_name["of"] if rare_name else None,
        classes=[],
        stated_classes=[word.strip().casefold() for word in stats["Classes"].split(",") if word.strip()],
        casting_time=_RITUAL.sub("", casting),
        ritual=ritual,
        range=stats["Range"],
        target=stats.get("Target"),
        area=stats.get("Area"),
        saving_throw=stats.get("Saving Throw"),
        verbal="V" in letters,
        somatic="S" in letters,
        material="M" in letters,
        material_text=material_text,
        material_cost=int(cost["cost"].replace(",", "")) if cost else None,
        material_consumed=bool(_CONSUMED.search(material_text or "")),
        duration=concentration["duration"] if concentration else duration,
        concentration=concentration is not None,
        description=description,
        higher_levels=higher,
        rare_variants=variants,
    )


def _text(entry: _Entry, cantrip: bool, remarks: list[Remark], name: str) -> tuple[str, str | None, list[str]]:
    """The rules text as Markdown paragraphs, the higher-levels text taken out, and the rare variants named."""
    paragraphs: list[str] = []
    for lines in _paragraphs(entry.body):
        text = _markdown(lines)
        if paragraphs and _NUMBERED.match(text) and _NUMBERED.match(paragraphs[-1].rsplit("\n", 1)[-1]):
            paragraphs[-1] += "\n" + text  # the items of one numbered list together
        else:
            paragraphs.append(text)
    higher: str | None = None
    kept = []
    for paragraph in paragraphs:
        label = _HIGHER.match(paragraph)
        scaling = cantrip and _CANTRIP_SCALING.match(paragraph)
        if (label or scaling) and higher is None:
            higher = paragraph[label.end() :] if label else paragraph
            continue
        if label or scaling:
            remarks.append(Remark(entry.page, name, "a second higher-levels paragraph (kept in the text)"))
        kept.append(paragraph)
    variants = [found["name"] for found in (_RARE_VARIANT.match(p) for p in kept) if found]
    return "\n\n".join(kept), higher, variants


_SENTENCE_END = re.compile(r"[.:!?][”’\")*]*$")
_NUMBERED = re.compile(r"^\d+\.\s")


def _paragraphs(lines: Sequence[Line]) -> list[list[Line]]:
    """The body's lines in paragraphs (see the module's docstring)."""
    out: list[list[Line]] = []
    for line in lines:
        if out and not _opens(out[-1], line):
            out[-1].append(line)
        else:
            out.append([line])
    return out


def _opens(paragraph: list[Line], line: Line) -> bool:
    last = paragraph[-1]
    if last.page == line.page and last.column == line.column and line.top - last.top > PARAGRAPH_GAP:
        return True
    if _NUMBERED.match(line.text) or line.words[0].text.startswith(BULLET):
        return True
    if line.indent >= FIRST_INDENT:
        return True
    if line.starts == "B":
        # a bold heading that wraps goes on in bold («**Rare: Vornift’s Ecstatic Conjure**» / «**Aberration.** …»)
        # a heading in capitals stands alone («**ACTIONS**» / «**Slam.** …»)
        all_bold = all(word.style == "B" for word in last.words)
        wraps = all_bold and not last.text.isupper() and not _SENTENCE_END.search(last.text.rstrip())
        return not (wraps and len(paragraph) == 1)
    return False


_ABILITIES = ("STR", "DEX", "CON", "INT", "WIS", "CHA")
_SCORE = re.compile(r"\d+\s*\([+\-−–]\s*\d+\)")


def _markdown(lines: list[Line]) -> str:
    words = [line.words for line in lines]
    tokens = [word.text for row in words for word in row]
    if tuple(tokens[: len(_ABILITIES)]) == _ABILITIES:  # a stat block's «STR DEX …» / «18 (+4) 14 (+2) …»
        values = [" ".join(value.split()) for value in _SCORE.findall(" ".join(tokens[len(_ABILITIES) :]))]
        if len(values) == len(_ABILITIES):
            rows = [
                "| " + " | ".join(_ABILITIES) + " |",
                "|" + "---|" * len(_ABILITIES),
                "| " + " | ".join(values) + " |",
            ]
            return "\n".join(rows)
    if _NUMBERED.match(lines[0].text):
        return render_words(words)
    if words[0][0].text.startswith(BULLET):
        head = [Word(words[0][0].text.removeprefix(BULLET).lstrip(), words[0][0].style), *words[0][1:]]
        return "- " + render_words([[word for word in head if word.text], *words[1:]])
    return render_words(words)


# --- classes --------------------------------------------------------------------------------------------------------


def parse_spells(blocks: Sequence[Block]) -> ParsedSpells:
    """The chapter's blocks (`chapter_blocks`) → its spells with their classes from the lists, the lists, remarks."""
    reader = _Reader()
    for block in blocks:
        reader.feed(block)
    reader.finish()
    remarks = reader.remarks
    spells = [spell for spell in (_spell(entry, remarks) for entry in reader.entries) if spell is not None]
    _classes(spells, reader.lists, remarks)
    return ParsedSpells(spells, reader.lists, remarks)


def _classes(spells: list[RawSpell], lists: list[ListEntry], remarks: list[Remark]) -> None:
    by_key = {name_key(spell.name): spell for spell in spells}
    for entry in lists:
        spell = by_key.get(name_key(entry.name))
        if spell is None:
            remarks.append(Remark(entry.page, entry.name, f"in the {entry.class_key} list, but no such spell"))
            continue
        if entry.name != spell.name:
            remarks.append(Remark(entry.page, spell.name, f"the {entry.class_key} list names it «{entry.name}»"))
        if entry.level != spell.level:
            remarks.append(Remark(entry.page, spell.name, f"the {entry.class_key} list gives level {entry.level}"))
        if SCHOOLS[spell.school] != entry.school:
            remarks.append(Remark(entry.page, spell.name, f"the {entry.class_key} list gives school «{entry.school}»"))
        if entry.summary.casefold().startswith("rare spell") != spell.rare:
            remarks.append(Remark(entry.page, spell.name, f"the {entry.class_key} list differs on «rare spell»"))
        if entry.class_key not in CLASS_KEYS:
            dropped = f"the class «{entry.class_key}» is not dnd-sheet's: dropped"
            remarks.append(Remark(entry.page, spell.name, dropped))
        elif entry.class_key not in spell.classes:
            spell.classes.append(entry.class_key)
    for spell in spells:
        spell.classes.sort()
        if not spell.classes:
            remarks.append(Remark(spell.page, spell.name, "in no class list"))
        stated = sorted(spell.stated_classes)
        if stated != spell.classes:
            remarks.append(
                Remark(
                    spell.page,
                    spell.name,
                    f"its «Classes:» line ({', '.join(stated)}) is not the lists' "
                    f"({', '.join(spell.classes)}); the lists' kept",
                )
            )


# --- the PDFs -------------------------------------------------------------------------------------------------------


def read_spells(path: Path = RAW_PDF) -> ParsedSpells:
    from tools.a5esrd.pdf import read_blocks  # noqa: PLC0415 (pdfplumber is a dev-only dependency)

    return parse_spells(chapter_blocks(read_blocks(path)))


def _item_json(item) -> dict:
    kind = parse_type_line(item.type_line)
    return {
        "name": item.name,
        "page": item.page,
        "chapter": item.chapter,
        "type_line": item.type_line,
        "type": asdict(kind),
        "crafting": item.crafting,
        "text": item.paragraphs,
    }


def main(argv: list[str] | None = None) -> int:
    from tools.a5esrd.pdf import RAW_DIR, read_gazette  # noqa: PLC0415 (pdfplumber is a dev-only dependency)

    parser = argparse.ArgumentParser(description="What tools.a5esrd parses from the DDG's spells and the Gazette.")
    parser.add_argument("--ddg", type=Path, default=RAW_PDF, help="the Dungeon Delver's Guide PDF")
    parser.add_argument("--raw", type=Path, default=RAW_DIR, help="the folder of the Gazette's PDFs")
    parser.add_argument("--json", type=Path, help="write everything parsed here as JSON")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    spells = read_spells(args.ddg)
    issues = read_gazette(args.raw)
    for spell in spells.spells:
        rare = f", rare ({spell.rare_of})" if spell.rare else ""
        logger.info(
            "spell %s: level %s %s%s; %s", spell.name, spell.level, spell.school, rare, ", ".join(spell.classes)
        )
    for remark in spells.remarks:
        logger.info("  remark p%s %s: %s", remark.page, remark.name, remark.what)
    for number, issue in issues.items():
        logger.info("gazette %s: %s", number, ", ".join(item.name for item in issue.items))
        for what in [*issue.not_read, *issue.remarks]:
            logger.info("  not read or remarked: %s", what)
    if args.json:
        data = {
            "spells": [{**asdict(spell), "open5e_record": spell.open5e_record()} for spell in spells.spells],
            "spell_lists": [asdict(entry) for entry in spells.lists],
            "spell_remarks": [asdict(remark) for remark in spells.remarks],
            "gazette": {
                str(number): {
                    "items": [_item_json(item) for item in issue.items],
                    "not_read": issue.not_read,
                    "sections": issue.sections,
                }
                for number, issue in issues.items()
            },
        }
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
