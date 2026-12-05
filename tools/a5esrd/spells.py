"""The A5E SRD's spells → `RawSpell`s: the Dungeon Delver's Guide's (A5E SRD «Exploring the Dungeon», chapter
«Dungeon Spells», `DDG`) and the Adventurer's Guide's (the SRD's chapter 11 «Spellcasting», part «Spells»,
`CHAPTER_11`).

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

Chapter 11 (`CHAPTER_11`, `read_chapter_11`) sets the same entries otherwise: spell names 20 points (one 26, one
16: any heading an italic level line follows is a name), no class lists (a spell's classes are its own «Classes:»
line, A5E's Herald read as the Paladin: `tools.open5e.map.CLASS_COUNTERPARTS`), the part «Spells» running to the
PDF's end, a paragraph's first line indented 7 points, and a hanging indent (14) that goes on a stat line («Target: Up
to two creatures within 5 feet of» / «each other») or a paragraph («Rare: …» paragraphs hang).

`parse_spells` is pure (tested on hand-made lines); `read_spells` reads the PDF. `RawSpell.open5e_record` is the
spell as an Open5e v2 spell record (`tools.open5e.map.map_spell`'s input; the Target, Area and Saving Throw lines open
its text: `header_paragraph`). `uv run python -m tools.a5esrd.spells [--json PATH]` prints what the DDG's spells,
chapter 11's and the Gazette's items parse to (`--json`: all of it as JSON).
"""

import argparse
import itertools
import json
import logging
import re
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from tools.a5esrd.parse import (
    BULLET,
    Block,
    Line,
    Table,
    Word,
    _TableBlock,
    parse_type_line,
    render_words,
    title_case,
)
from tools.open5e.common import REPO
from tools.open5e.map import CLASS_COUNTERPARTS, CLASSES, SCHOOL_FIXES, header_paragraph, v1_classes

DOCUMENT = "a5e-ddg"
PDF = "https://a5esrd.com/s/A5E-SRD-DDG-1-Player-Options.pdf"
RAW_PDF = REPO / "var" / "a5esrd" / "raw" / "A5E-SRD-DDG-1-Player-Options.pdf"
#: The A5E SRD's chapter 11 «Spellcasting» (the Adventurer's Guide's spells, Open5e's `a5e-ag`), cached git-ignored.
CHAPTER_11_PDF = "https://a5esrd.com/s/a5e_srd_11.pdf"
RAW_CHAPTER_11 = REPO / "var" / "a5esrd" / "raw" / "a5e_srd_11.pdf"
logger = logging.getLogger("tools.a5esrd.spells")

CHAPTER = "Dungeon Spells"
LISTS = "Spell Lists"
SPELLS_PART = "Spells"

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


@dataclass(frozen=True)
class SpellLayout:
    """How a book sets its spells. `section_size`: a heading this big closes a class list (None: no sections);
    `first_indent`: a line indented this far or more opens a paragraph; `hanging_indent`: a line indented this far or
    more (not opening in bold, a number or a bullet) goes on the stat line or paragraph before it (None: none);
    `lists`: classes come from the book's class lists (else from each entry's «Classes:» line); `to_end`: the part
    runs to the PDF's end (a part-size heading inside it is a spell's name); `bold_names`: a line in bold at the
    text's size that an italic level line follows is a spell's name set too small (remarked); `tables`: a spell's
    tables are read into its text (their «TABLE: …» captions as bold lines), else remarked; `stat_blocks`: a line in
    bold capitals at the edge opens a creature's stat block (`_stat_block`), read to the spell's end."""

    section_size: float | None
    first_indent: float
    hanging_indent: float | None
    lists: bool
    to_end: bool
    part: str
    bold_names: bool = False
    tables: bool = False
    stat_blocks: bool = False


#: The Dungeon Delver's Guide's «Dungeon Spells» (the module's docstring).
DDG = SpellLayout(SECTION_SIZE, FIRST_INDENT, None, lists=True, to_end=False, part=CHAPTER)
#: Chapter 11's «Spells»: first lines at 7 points (4 on pp. 107–122, 2 to 10 on a few lines), the rest of a paragraph
#: at the edge, hanging lines at 14 (11 in Forest Army's stat block), list items at 17 (a bold run-in opens them);
#: «Arcane Sword»'s name is set in the text's bold; tables (Animate Objects, Control Weather, …) and the conjured
#: creatures' stat blocks (the Conjure spells, Forest Army) are read.
CHAPTER_11 = SpellLayout(
    None, 2.0, 11.0, lists=False, to_end=True, part=SPELLS_PART, bold_names=True, tables=True, stat_blocks=True
)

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
REQUIRED_STATS = ("Classes", "Casting Time", "Components", "Duration")
#: Until these are read, a line that is no stat goes on the last one (chapter 11 sets a few wraps at the stats'
#: indent: «Target: Up to three corpses of Medium or» / «Small humanoids»); the rules text comes after them.
STATS_BEFORE_TEXT = ("Components", "Duration")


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
        Open5e gives A5E's: «60 feet» for «Medium (60 feet)»; the Target, Area and Saving Throw lines open the text,
        `header_paragraph`, as the `a5e-ag` spells' do)."""
        header = header_paragraph(asdict(self))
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
            "desc": "\n\n".join(part for part in (header, self.description) if part),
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
    r"(?:(?P<cantrip>Cantrip)|(?P<level>\d)(?P<ordinal>st|nd|rd|th|h)-level)\s*\((?P<school>[a-z]+)\s*"
    r"(?P<mark>[;:])\s*(?P<tags>[^)]*)\)",
    re.IGNORECASE,
)
#: Chapter 11's Unseen Servant: «1st-level conjuration (arcane, summoning, utility)», the school out of its brackets.
_LEVEL_LINE_SCHOOL_OUTSIDE = re.compile(
    r"(?:(?P<cantrip>Cantrip)|(?P<level>\d)(?P<ordinal>st|nd|rd|th)-level)\s+(?P<school>[a-z]+)\s*"
    r"\((?P<tags>[^)]*)\)",
    re.IGNORECASE,
)
_RARE_NAME = re.compile(r"(?P<of>.+?)\s+rare spell:\s*(?P<name>.+)", re.IGNORECASE)
_STAT = re.compile(r"(?P<label>" + "|".join(STATS) + r"):\s*(?P<value>.*)")
_COMPONENTS = re.compile(r"(?P<letters>[VSM](?:\s*,?\s*[VSM])*)\s*(?:\((?P<material>.*)\))?")
_COST = re.compile(r"worth (?:at least\s+)?(?P<cost>[\d,]+)\s*(?:gp|gold)\b", re.IGNORECASE)
_CONSUMED = re.compile(r"\bconsumed\b", re.IGNORECASE)
_CONCENTRATION = re.compile(r"Concentration\s*\((?P<duration>.+)\)", re.IGNORECASE)
_RITUAL = re.compile(r"\s*\(ritual\)$", re.IGNORECASE)
_HIGHER = re.compile(r"^(?:\*\*)?Cast at Higher Levels[.:]?(?:\*\*)?\s*", re.IGNORECASE)
_CANTRIP_SCALING = re.compile(r"^(?:This|The) spell[’']s damage increases by\b")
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


def chapter_blocks(blocks: Sequence[Block], chapter: str = CHAPTER, *, to_end: bool = False) -> list[Block]:
    """The blocks from the chapter's heading (a part-size line) to the next part (or the end; `to_end`: the end)."""
    start = next(
        (i for i, b in enumerate(blocks) if isinstance(b, Line) and b.size >= PART_SIZE and b.text == chapter), None
    )
    if start is None:
        return []
    if to_end:
        return list(blocks[start + 1 :])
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
    body: list[Line | Table] = field(default_factory=list)  # a table only with the layout's `tables`
    in_body: bool = False
    notes: list[str] = field(default_factory=list)  # what was read with a remark (a stat set in regular type)


class _Reader:
    def __init__(self, layout: SpellLayout = DDG) -> None:
        self.layout = layout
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
            if self.layout.tables and self.entry is not None and self.entry.in_body:
                self.entry.body.append(block)
                return
            name = self.entry.name if self.entry else ""
            self.remarks.append(Remark(block.page, name, f"a table not read: {block.rows[:1]}"))
            return
        if not block.words:
            return
        if self.layout.section_size is not None and block.size >= self.layout.section_size:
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
        heading = _CLASS_HEADING.fullmatch(text) if self.layout.lists else None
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
        stat = _STAT.match(line.text)
        labels = [_STAT.match(lines[0].text)["label"] for lines in entry.stats]  # type: ignore[index]
        if stat and (line.starts == "B" or stat["label"] not in labels):
            if line.starts != "B":
                entry.notes.append(f"«{stat['label']}:» set in regular type, read as a stat")
            entry.stats.append([line])
            return
        if entry.stats:
            text = render_words([found.words for found in entry.stats[-1]], plain=True)
            wraps = text.count("(") > text.count(")") or line.text[:1].islower() or _hangs(line, self.layout)
            if wraps or not all(label in labels for label in STATS_BEFORE_TEXT):
                entry.stats[-1].append(line)
                return
        entry.in_body = True
        entry.body.append(line)


# --- spells ---------------------------------------------------------------------------------------------------------


def _hangs(line: Line, layout: SpellLayout) -> bool:
    """A line at the layout's hanging indent that opens in no bold run-in, number or bullet: it goes on."""
    if layout.hanging_indent is None or line.indent < layout.hanging_indent or line.starts == "B":
        return False
    return not (_NUMBERED.match(line.text) or line.words[0].text.startswith(BULLET))


def _spell(entry: _Entry, remarks: list[Remark], layout: SpellLayout = DDG) -> RawSpell | None:
    def remark(what: str) -> None:
        remarks.append(Remark(entry.page, name, what))

    rare_name = _RARE_NAME.fullmatch(entry.name)
    name = rare_name["name"] if rare_name else entry.name
    for note in entry.notes:
        remark(note)
    level = _level(render_words([line.words for line in entry.level_lines], plain=True), remark)
    if level is None:
        return None
    numeric, school, tags = level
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
    components = _components(stats["Components"], remark)
    if components is None:
        return None
    letters, material_text = components
    cost = _COST.search(material_text or "")
    casting = stats["Casting Time"]
    ritual = bool(_RITUAL.search(casting))
    duration = stats["Duration"]
    concentration = _CONCENTRATION.fullmatch(duration)
    description, higher, variants = _text(entry, numeric == 0, remarks, name, layout)
    if higher:
        for above in _ABOVE.finditer(higher):
            if int(above["level"]) != numeric:
                remark(f"«Cast at Higher Levels» counts from {above[0]!r} for a level {numeric} spell (kept as is)")
    if not description:
        remark("no rules text")
    if not stats.get("Range"):
        remark("no Range line: the range left empty")
    return RawSpell(
        name=name,
        page=entry.page,
        level=numeric,
        school=school,
        tags=tags,
        rare=rare_name is not None,
        rare_of=rare_name["of"] if rare_name else None,
        classes=[],
        stated_classes=[word.strip().casefold() for word in stats["Classes"].split(",") if word.strip()],
        casting_time=_RITUAL.sub("", casting),
        ritual=ritual,
        range=stats.get("Range", ""),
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


def _level(text: str, remark: Callable[[str], None]) -> tuple[int, str, list[str]] | None:
    """The level line → the level (0 for a cantrip), the school and the tags; None (remarked) when not read."""
    level = _LEVEL_LINE.fullmatch(text)
    if level is None and (level := _LEVEL_LINE_SCHOOL_OUTSIDE.fullmatch(text)):
        remark(f"level line «{text}»: the school before the parenthesis")
    if level is None:
        remark(f"level line not read: «{text}»; not given")
        return None
    if level["ordinal"] == "h":
        remark(f"level line «{text}»: «{level['level']}h» read as level {level['level']}")
    school = level["school"].casefold()
    if school in SCHOOL_FIXES:
        remark(f"school «{school}» read as «{SCHOOL_FIXES[school]}» (`tools.open5e.map.SCHOOL_FIXES`)")
        school = SCHOOL_FIXES[school]
    if school not in SCHOOLS:
        remark(f"unknown school «{school}»; not given")
        return None
    if level.groupdict().get("mark") == ":":
        remark(f"level line «{text}»: «:» read as «;»")
    tags = [tag.strip() for tag in level["tags"].split(",") if tag.strip()]
    return (0 if level["cantrip"] else int(level["level"])), school, tags


def _components(text: str, remark: Callable[[str], None]) -> tuple[set[str], str | None] | None:
    """The Components line → its letters and the material's text; None (remarked) when not read."""
    components = _COMPONENTS.fullmatch(text)
    if components is None:
        remark(f"components not read: «{text}»; not given")
        return None
    letters = set(re.findall(r"[VSM]", components["letters"]))
    if len(letters) > 1 and "," not in components["letters"]:
        remark(f"components «{components['letters']}» read as {', '.join(sorted(letters, key='VSM'.index))}")
    material_text = (components["material"] or "").strip() or None
    if "M" in letters and material_text is None:
        remark("M with no material named")
    return letters, material_text


def _text(
    entry: _Entry, cantrip: bool, remarks: list[Remark], name: str, layout: SpellLayout = DDG
) -> tuple[str, str | None, list[str]]:
    """The rules text as Markdown paragraphs, the higher-levels text taken out, and the rare variants named."""
    found: list[str | _TableBlock] = []
    for kind, items in _segments(entry.body, layout):
        if kind == "caption":
            found.append(f"**{title_case(items[0].text)}**")  # type: ignore[union-attr]
        elif kind == "table":
            _table(found, items[0])  # type: ignore[arg-type]
        elif kind == "stat block":
            found += _stat_block(items, layout)  # type: ignore[arg-type]
        else:
            for lines in _paragraphs(items, layout):  # type: ignore[arg-type]
                text = _markdown(lines)
                last = found[-1] if found else None
                if isinstance(last, str) and _NUMBERED.match(text) and _NUMBERED.match(last.rsplit("\n", 1)[-1]):
                    found[-1] = last + "\n" + text  # the items of one numbered list together
                else:
                    found.append(text)
    paragraphs = [p if isinstance(p, str) else p.markdown() for p in found]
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


def _caps(line: Line) -> bool:
    letters = [char for char in line.text if char.isalpha()]
    return len(letters) > 1 and all(char.isupper() for char in letters)


def _segments(body: Sequence[Line | Table], layout: SpellLayout) -> list[tuple[str, list]]:
    """The body in runs: «lines» (paragraphs), a table's «caption» line, a «table», and a «stat block» (from a line
    in bold capitals at the edge to the spell's end). Without the layout's `tables` and `stat_blocks`: one run of
    lines, as before."""
    out: list[tuple[str, list]] = []
    for item in body:
        if isinstance(item, Table):
            out.append(("table", [item]))
        elif out and out[-1][0] == "stat block":
            out[-1][1].append(item)
        elif layout.tables and item.starts == "B" and _caps(item) and item.text.upper().startswith("TABLE:"):
            out.append(("caption", [item]))
        elif layout.stat_blocks and _caps(item) and all(w.style == "B" for w in item.words) and item.indent < 5:
            out.append(("stat block", [item]))
        elif out and out[-1][0] == "lines":
            out[-1][1].append(item)
        else:
            out.append(("lines", [item]))
    return out


def _table(found: list, table: Table) -> None:
    """A table of the spell's into `found` (a `_TableBlock`, its header title-cased): its own «TABLE: …» first row as
    a bold caption line before it; a table with no header goes on the table before it (a column or page break)."""
    rows = [list(row) for row in table.rows if any(cell.strip() for cell in row)]
    header = table.header
    if rows and rows[0][0].upper().startswith("**TABLE:") and not any(cell.strip() for cell in rows[0][1:]):
        found.append(f"**{title_case(rows[0][0].replace('**', '').strip())}**")
        rows = rows[1:]
        header = bool(rows) and all(cell.startswith("**") for cell in rows[0] if cell.strip())
    previous = found[-1] if found else None
    if not header and isinstance(previous, _TableBlock):
        if rows and not rows[0][0].strip() and previous.rows:
            last = previous.rows[-1]
            for index, cell in enumerate(rows[0]):
                if index < len(last) and cell.strip():
                    last[index] = f"{last[index]} {cell}".strip()
            rows = rows[1:]
        previous.rows.extend(rows)
        return
    if rows:
        found.append(_TableBlock(rows, header))


#: A stat block's headings in capitals (set upright, not bold).
_STAT_HEADINGS = frozenset({"ACTIONS", "TRAITS", "BONUS ACTIONS", "REACTIONS", "LEGENDARY ACTIONS"})
_ABILITY = re.compile(r"\b(STR|DEX|CON|INT|WIS|CHA)\s+(\d+\s*\([+\-–−]\s*\d+\)|[+\-–−]\s*\d+)")


def _stat_block(lines: Sequence[Line], layout: SpellLayout) -> list[str]:
    """A conjured creature's stat block (chapter 11's Conjure spells, Forest Army) as paragraphs, as Conjure
    Aberration's reads in the DDG: the name in bold capitals, its type line in italics, «**Armor Class** 18 …» lines
    (a wrap hangs), the abilities as a table, «**ACTIONS**», bold run-in actions."""
    entries: list[list[Line]] = []
    for line in lines:
        if entries and _stat_goes_on(entries[-1], line, layout):
            entries[-1].append(line)
        else:
            entries.append([line])
    return [_stat_entry(entry, index) for index, entry in enumerate(entries)]


def _stat_goes_on(entry: list[Line], line: Line, layout: SpellLayout) -> bool:
    first, text = entry[0], " ".join(found.text for found in entry)
    if layout.hanging_indent is not None and line.indent >= layout.hanging_indent:
        return True
    if first.text.startswith("STR") and len(_ABILITY.findall(text)) < len(_ABILITIES):
        return True  # «STR +7 DEX –2 CON +4 INT +0 WIS +0» / «CHA –2»
    if line.starts == "B":
        return False
    if _caps(line):  # a type line in capitals goes on in capitals; a heading stands alone
        return first.starts != "B" and _caps(first) and text not in _STAT_HEADINGS and line.text not in _STAT_HEADINGS
    return True


def _stat_entry(entry: list[Line], index: int) -> str:
    plain = render_words([line.words for line in entry], plain=True)
    if index == 0:
        return f"**{plain}**"
    if all(line.starts != "B" and _caps(line) for line in entry):
        return f"**{plain}**" if plain in _STAT_HEADINGS else f"*{plain}*"
    abilities = _ABILITY.findall(plain)
    if plain.startswith("STR") and len(abilities) == len(_ABILITIES):
        values = [" ".join(value.split()) for _, value in abilities]
        return "\n".join(
            ["| " + " | ".join(_ABILITIES) + " |", "|" + "---|" * len(_ABILITIES), "| " + " | ".join(values) + " |"]
        )
    return _HIT_COMMA.sub(" ", render_words([line.words for line in entry]))


#: A stat block's «+4 to hit,6 (2d4 + 1)…»: the book's missing space after «hit,».
_HIT_COMMA = re.compile(r"(?<=to hit,)(?=\d)")
_SENTENCE_END = re.compile(r"[.:!?][”’\")*]*$")
_NUMBERED = re.compile(r"^\d+\.\s")


def _paragraphs(lines: Sequence[Line], layout: SpellLayout = DDG) -> list[list[Line]]:
    """The body's lines in paragraphs (see the module's docstring)."""
    out: list[list[Line]] = []
    for line in lines:
        if out and not _opens(out[-1], line, layout):
            out[-1].append(line)
        else:
            out.append([line])
    return out


def _opens(paragraph: list[Line], line: Line, layout: SpellLayout = DDG) -> bool:
    last = paragraph[-1]
    if last.page == line.page and last.column == line.column and line.top - last.top > PARAGRAPH_GAP:
        return True
    if _NUMBERED.match(line.text) or line.words[0].text.startswith(BULLET):
        return True
    # chapter 11: a hanging line goes on, and so does a line at the edge (a word in bold too): paragraphs open indented
    edge = layout.hanging_indent is not None and line.indent < layout.first_indent
    if _hangs(line, layout) or edge:
        return False
    if line.indent >= layout.first_indent:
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


def parse_spells(blocks: Sequence[Block], layout: SpellLayout = DDG) -> ParsedSpells:
    """The chapter's blocks (`chapter_blocks`) → its spells with their classes (from the lists, or from each entry's
    own line where the layout has no lists), the lists, remarks."""
    reader = _Reader(layout)
    for block in _names_set_small(blocks, reader.remarks) if layout.bold_names else blocks:
        reader.feed(block)
    reader.finish()
    remarks = reader.remarks
    spells = [spell for spell in (_spell(entry, remarks, layout) for entry in reader.entries) if spell is not None]
    if layout.lists:
        _classes(spells, reader.lists, remarks)
    else:
        _stated_classes(spells, remarks)
    return ParsedSpells(spells, reader.lists, remarks)


_LEVEL_OPENING = re.compile(r"(?:Cantrip|\d(?:st|nd|rd|th|h)-level)\b", re.IGNORECASE)


def _names_set_small(blocks: Sequence[Block], remarks: list[Remark]) -> list[Block]:
    """The blocks with a spell name set in the text's bold (a line all bold, an italic level line after it) raised to
    a name's size, remarked."""
    found = list(blocks)
    for i, (block, after) in enumerate(itertools.pairwise(found)):
        if not isinstance(block, Line) or not isinstance(after, Line) or block.size >= NAME_SIZE or not block.words:
            continue
        if all(word.style == "B" for word in block.words) and after.starts == "I" and _LEVEL_OPENING.match(after.text):
            found[i] = replace(block, size=NAME_SIZE)
            remarks.append(Remark(block.page, block.text, "its name set in the text's bold: read as a spell's name"))
    return found


def _stated_classes(spells: list[RawSpell], remarks: list[Remark]) -> None:
    """Each spell's classes from its own «Classes:» line: dnd-sheet's class keys (`v1_classes`: A5E's Herald as the
    Paladin, `CLASS_COUNTERPARTS`); a class dnd-sheet lacks is dropped and remarked."""
    for spell in spells:
        keys, unknown = v1_classes(", ".join(spell.stated_classes))
        spell.classes = keys
        for word in unknown:
            remarks.append(Remark(spell.page, spell.name, f"the class «{word}» is not dnd-sheet's: dropped"))
        if not keys:
            remarks.append(Remark(spell.page, spell.name, "no dnd-sheet class in its «Classes:» line"))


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
        class_key = CLASS_COUNTERPARTS.get(entry.class_key, entry.class_key)
        if class_key not in CLASS_KEYS:
            dropped = f"the class «{entry.class_key}» is not dnd-sheet's: dropped"
            remarks.append(Remark(entry.page, spell.name, dropped))
        elif class_key not in spell.classes:
            spell.classes.append(class_key)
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


def read_spells(path: Path = RAW_PDF, layout: SpellLayout = DDG) -> ParsedSpells:
    from tools.a5esrd.pdf import read_blocks  # noqa: PLC0415 (pdfplumber is a dev-only dependency)

    return parse_spells(chapter_blocks(read_blocks(path), layout.part, to_end=layout.to_end), layout)


def read_chapter_11(path: Path = RAW_CHAPTER_11) -> ParsedSpells:
    """The A5E SRD's chapter 11 «Spellcasting»: its part «Spells» (the Adventurer's Guide's spells)."""
    return read_spells(path, CHAPTER_11)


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
