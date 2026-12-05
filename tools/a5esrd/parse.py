"""The magic items chapter's text, as `tools.a5esrd.pdf` reads it (lines and tables in reading order), → items.

An item is a name (one or more lines in the item-name size, a wrap across a column or page included) followed by an
italic type line («Wondrous item, rare (requires attunement; cost 1,000 gp)», its wrapped lines hanging), an optional
«Crafting Component(s):» paragraph (hanging too) and the rules text up to the next name or chapter. A name-size heading
with no type line is a section: before a chapter's first item it is the chapter's introduction (no item: listed in
`Parsed.sections`), inside an item a sub-heading of it (an artifact's «Zombie Template»), as the smaller headings are
(«Legends and Lore»).

Paragraphs follow the book's indents (measured from the column's left edge): a first line indented about 7 points
opens a paragraph, a bold run-in heading («**Cursed.**») indented further opens an indented one whose next lines
hang at their own indent, «●» opens a list item; a line at the paragraph's continuation indent continues it. Italic
and bold become Markdown (`*…*`, `**…**`), tables pipe tables (a table cut by a column or page break and continued
in the next one is one table), a «TABLE: …» caption a bold line.

Pure: no PDF here, so the tests give it hand-made lines.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

#: Font sizes (points) of the chapter's headings: chapters 20 and 26, item names and sections 16, sub-headings 14.
CHAPTER_SIZE = 19.0
NAME_SIZE = 15.5
SUBHEADING_SIZE = 13.5
#: A line this far below the previous one (points, same column) opens a paragraph; lines are 12.5–14.6 apart.
PARAGRAPH_GAP = 19.5
#: The indent (points) of a hanging line: a type line's or a crafting paragraph's second line (14).
HANGING = 11.0
BULLET = "●"


@dataclass(frozen=True)
class Layout:
    """A book's heading sizes and indents (points); the defaults are the magic items chapter's (`CHAPTER_18`).

    `chapter`: a line this size or bigger is a chapter (it closes the item); `name`: an item's name, or a section
    when no type line follows; `subheading`: the smallest heading. `gap`: a vertical gap that opens a paragraph.
    `hanging`: the indent of a type line's or crafting paragraph's next lines. `plain_type_lines`: a type line may be
    set upright too (the Gazette's «Ring, rare (cost 3,000 gp)»), when it opens with a known type; `known_types`: a
    heading opens an item only when the line after it opens with a known type («Wondrous item, …»), else it is a
    section (a Gazette's monster variants, archetype features). `crafting_goes_on`: a crafting paragraph cut
    mid-sentence goes on in a lower-case line at any indent («Crafting Components: Vitrified heart of a» /
    «khalkoi, …»). `first_indent`: when set, a capitalised line at this indent from the paragraph's margin opens a
    paragraph even after a line cut mid-sentence (the Gazette's «… taste in your mouth» / «Each piece of …», its
    period missing). `header_notes`: an upright line at the type line's own indent after it (before the rules
    text, not a crafting line) is a paragraph of its own (the Gazette's «Unique (uncraftable)»)."""

    chapter: float = CHAPTER_SIZE
    name: float = NAME_SIZE
    subheading: float = SUBHEADING_SIZE
    gap: float = PARAGRAPH_GAP
    hanging: float = HANGING
    plain_type_lines: bool = False
    known_types: bool = False
    crafting_goes_on: bool = False
    first_indent: float | None = None
    header_notes: bool = False


CHAPTER_18 = Layout()
#: The Gate Pass Gazette (issues 1–3): articles 18–20 points, their parts 14.5 (both close an item), item names and
#: other sections 13, type lines hanging at 13.5.
GAZETTE = Layout(
    chapter=14.0,
    name=12.5,
    subheading=12.5,
    plain_type_lines=True,
    known_types=True,
    crafting_goes_on=True,
    first_indent=9.0,
    header_notes=True,
)


@dataclass(frozen=True)
class Word:
    text: str
    style: str  # "R" regular, "I" italic, "B" bold
    x0: float = 0.0
    x1: float = 0.0


@dataclass(frozen=True)
class Line:
    page: int
    column: int
    top: float
    indent: float  # from the column's left edge
    size: float
    words: tuple[Word, ...]

    @property
    def text(self) -> str:
        return render_words([self.words], plain=True)

    @property
    def starts(self) -> str:
        return self.words[0].style if self.words else "R"


@dataclass(frozen=True)
class Table:
    page: int
    column: int
    top: float
    rows: tuple[tuple[str, ...], ...]  # cells as inline Markdown
    header: bool  # the first row is the table's (bold) header


Block = Line | Table


# --- inline text ----------------------------------------------------------------------------------------------------

_JOINING_ENDS = ("-", "—", "–")
_CLOSING = (")", "]", ",", ".", ";", ":", "!", "?")
_PUNCTUATION = re.compile(r"[\W_]+")


def render_words(lines: Sequence[Sequence[Word]], *, plain: bool = False) -> str:
    """The words of consecutive lines as one run of text: a space where the PDF leaves a gap (none before a mark set
    right after a word, nor before a closing mark after an italic's slant: `*Guide* ).`), none after a hyphen or dash
    ending a line (`four-` / `chambered`); italic and bold as Markdown unless `plain`. A style that changes inside a
    word (the book's `th` / `*e Veil of Fate*`) keeps the word's first style."""
    segments: list[tuple[str, str, bool]] = []  # style, text, a space before it
    previous: Word | None = None
    for words in lines:
        for index, word in enumerate(words):
            if previous is None:
                space = False
            elif index > 0:
                space = word.x0 - previous.x1 > 0.8 and not word.text.startswith(_CLOSING)
            else:
                space = not (len(previous.text) > 1 and previous.text.endswith(_JOINING_ENDS))
            style = "R" if plain else word.style
            inside_word = previous is not None and previous.text[-1:].isalpha() and word.text[:1].isalpha()
            if segments and not space and inside_word:
                style = segments[-1][0]  # the style changed inside a word («th» / «*e Veil of Fate*»): its first one
            if segments and segments[-1][0] == style:
                kind, text, before = segments[-1]
                segments[-1] = (kind, text + (" " if space else "") + word.text, before)
            else:
                segments.append((style, word.text, space))
            previous = word
    out = []
    for style, text, space in segments:
        if style == "R" or _PUNCTUATION.fullmatch(text):
            marked = text
        else:
            mark = "**" if style == "B" else "*"
            marked = f"{mark}{text}{mark}"
        out.append((" " if space else "") + marked)
    return "".join(out)


# --- type lines -----------------------------------------------------------------------------------------------------


class TypeLineError(ValueError):
    """The type line names no item type this parser knows, or is not «<type>, <rarity> (…)»."""


#: The book's words for an item type (case and its slips ignored) → Open5e's category, as `tools.open5e.map`.
ITEM_TYPES = {
    "wondrous item": "wondrous item",
    "wondrous items": "wondrous item",
    "wondrous": "wondrous item",
    "wondrous iitem": "wondrous item",
    "weapon": "weapon",
    "armor": "armor",
    "ring": "ring",
    "rod": "rod",
    "staff": "staff",
    "wand": "wand",
    "potion": "potion",
    "scroll": "scroll",
}
RARITIES = {
    "common": "common",
    "uncommon": "uncommon",
    "rare": "rare",
    "very rare": "very rare",
    "legendary": "legendary",
    "artifact": "artifact",
    "artifacts": "artifact",
}
_TYPE = re.compile(
    r"(?P<type>[A-Za-z ]+?)\s*(?:\((?P<sub>[^)]*)\))?\s*,\s*(?:\((?P<sub2>[^)]*)\)\s*)?,?\s*(?P<rest>.+)", re.S
)
_TYPE_OPENING = re.compile(r"(?P<type>[A-Za-z ]+?)\s*(?:\([^)]*\))?\s*,")
_RARITY = re.compile(r"\b(very rare|uncommon|common|rare|legendary|artifacts?)\b", re.IGNORECASE)
_VARIES = re.compile(r"^(?:rarity varies|varies|rarity by [a-z]+)\b", re.IGNORECASE)
_PAREN = re.compile(r"\(((?:[^()]|\([^)]*\))*)\)")
_ATTUNEMENT = re.compile(r"requires attunement\s*(?P<detail>.*?)\s*(?:;|,\s*costs?\b|$)", re.IGNORECASE)


@dataclass(frozen=True)
class TypeLine:
    item_type: str
    base_item: str | None  # the type's parenthesis: «any sword», «full plate», «charm», «patron token»
    rarity: str
    attunement: bool
    attunement_detail: str | None  # «by a spellcaster»
    cost: str | None  # as the book words it, without «cost»: «1,000 gp», «300 gp each», «varies»
    note: str | None  # what the fields cannot say (several rarities and costs): kept in the text


def parse_type_line(text: str) -> TypeLine:
    text = " ".join(text.split())
    match = _TYPE.fullmatch(text)
    if match is None:
        raise TypeLineError(f"not «<type>, <rarity> (…)»: «{text}»")
    kind = ITEM_TYPES.get(match["type"].strip().casefold())
    if kind is None:
        raise TypeLineError(f"unknown item type «{match['type'].strip()}» in «{text}»")
    sub = (match["sub"] or match["sub2"] or "").strip() or None
    base = sub
    if kind == "armor" and sub and sub.casefold() == "shield":
        kind, base = "shield", None
    elif sub and sub.casefold() == "varies":
        base = None
    rest = match["rest"].strip()
    head = _PAREN.sub("", rest)
    rarities = [RARITIES[found.casefold()] for found in _RARITY.findall(head)]
    parens = _PAREN.findall(rest)
    if _VARIES.match(rest) or not rarities:
        if not _VARIES.match(rest):
            raise TypeLineError(f"no rarity in «{text}»")
        rarity = "varies"
    else:
        rarity = rarities[0] if len(set(rarities)) == 1 else "varies"
    several = len(set(rarities)) > 1
    attuned = [_ATTUNEMENT.search(paren) for paren in parens]
    details = {(found["detail"].strip() or None) for found in attuned if found}
    attunement = any(attuned)
    detail = details.pop() if len(details) == 1 else None
    cost = None
    if len(parens) == 1:
        cost = _cost(parens[0])
    elif parens and several:
        cost = None
    note = None
    if several:
        note = rest[:1].upper() + rest[1:]
        if len(parens) == 1 and len(rest) > len(head) and rest.endswith(")"):
            note = head.strip()[:1].upper() + head.strip()[1:]
    return TypeLine(kind, base, rarity, attunement, detail, cost, note)


def _cost(paren: str) -> str | None:
    parts = [part.strip() for part in re.split(r";|,\s*(?=costs?\b)", paren) if part.strip()]
    found = []
    for part in parts:
        if re.match(r"requires attunement\b", part, re.IGNORECASE):
            continue
        found.append(re.sub(r"^costs?\s*:?\s*", "", part, flags=re.IGNORECASE))
    return "; ".join(found) or None


# --- items ----------------------------------------------------------------------------------------------------------


@dataclass
class RawItem:
    name: str
    type_line: str
    page: int
    chapter: str
    crafting: str | None = None
    blocks: list = field(default_factory=list)  # str (a paragraph, list or heading) or _TableBlock

    @property
    def paragraphs(self) -> list[str]:
        return [block if isinstance(block, str) else block.markdown() for block in self.blocks]


@dataclass(frozen=True)
class Problem:
    page: int
    name: str  # the item's name, or «» outside one
    what: str


@dataclass
class Parsed:
    items: list[RawItem]
    problems: list[Problem]
    sections: list[str]  # «<chapter>: <heading>» of the name-size headings that are no item (chapter introductions)


@dataclass
class _TableBlock:
    rows: list[list[str]]
    header: bool

    def markdown(self) -> str:
        width = max(len(row) for row in self.rows)
        rows = [[*row, *[""] * (width - len(row))] for row in self.rows]
        head = [_header_cell(cell) for cell in rows[0]] if self.header else rows[0]
        lines = [_row(head), "|" + "---|" * width]
        lines += [_row(row) for row in rows[1:]]
        return "\n".join(lines)


def _row(cells: Sequence[str]) -> str:
    return "| " + " | ".join(cell.replace("|", "\\|") for cell in cells) + " |"


_DIE = re.compile(r"D(\d+)")


def _header_cell(cell: str) -> str:
    text = cell.replace("**", "").strip()
    if _DIE.fullmatch(text):
        return text.lower()
    return title_case(text)


_SMALL = {"a", "an", "and", "as", "at", "by", "for", "in", "of", "on", "or", "the", "to", "with"}
_KEPT_UPPER = {"AC", "DC", "CR", "HP", "XP"}


def title_case(text: str) -> str:
    """`TABLE: MADAM YOLANDA’S PRISON` → `Table: Madam Yolanda’s Prison`: a word in capitals in title case (small
    words lower case but the first; AC, DC, CR, HP and XP kept), any other word as it is (`(rare; cost 800 gp)`)."""
    out = []
    for index, word in enumerate(text.split()):
        if not word.isupper() or word.strip("+-–.,:;()") in _KEPT_UPPER:
            out.append(word)
            continue
        lower = word.lower()
        out.append(lower if index and lower in _SMALL else lower[:1].upper() + lower[1:])
    return " ".join(out)


_SENTENCE_END = re.compile(r"[.:!?][”’\")*]*$")


class _Paragraph:
    """Lines of one paragraph or list item, with its first line's indent and its next lines' (`cont`). `margin`: the
    indent the text around it runs at (0, or an indented block's), where a paragraph may start unindented."""

    def __init__(self, line: Line, margin: float = 0.0, layout: Layout = CHAPTER_18) -> None:
        self.layout = layout
        self.lines = [line]
        self.bullet = _is_bullet(line)
        self.first = line.indent
        self.cont: float | None = None
        self.margin = margin

    def takes(self, line: Line) -> bool:  # noqa: PLR0911 (one return per layout rule)
        last = self.lines[-1]
        mid_sentence = not _SENTENCE_END.search(last.text.rstrip())
        if _is_bullet(line) or line.size >= self.layout.subheading:
            return False
        if line.starts == "B" and not (mid_sentence and line.text[:1].islower()):
            return False  # a bold run-in heading («**Cursed.**», «**Armor Class**»), not a bold word going on a
            # sentence («… uses the statistics of a» / «**cambion**, but …»)
        if last.page == line.page and last.column == line.column and line.top - last.top > self.layout.gap:
            return False
        if mid_sentence and self._opens_at_first_indent(line):
            return False
        if mid_sentence:
            # mid-sentence: the next line goes on, but a capitalised line at a bold-headed paragraph's own indent
            # after an unpunctuated stat line («**Damage Immunities:** poison, psychic» / «The item requires …»),
            # unless it goes on an italic run («**DC 15** This is the *Sword of Three*» / «*Traditions*, which …»)
            headed = self.lines[0].starts == "B" and len(self.lines) == 1
            italic_run = bool(last.words) and last.words[-1].style == "I" and line.starts == "I"
            return italic_run or not (headed and abs(line.indent - self.first) <= 2 and line.text[:1].isupper())
        if self.cont is not None:
            return abs(line.indent - self.cont) <= 2
        if self.bullet:
            return line.indent > self.first + 2
        if abs(self.first - self.margin) <= 2:
            return abs(line.indent - self.first) <= 2
        # a first-line indent's next line is back at the margin; a short line's next one may hang a little further
        # in («**Speed:** 30 ft. (both are 0 ft.» / «without legs …»)
        return line.indent < self.first - 2 or self.first + 2 < line.indent <= self.first + 8

    def _opens_at_first_indent(self, line: Line) -> bool:
        """`Layout.first_indent`: a capitalised line at the first-line indent, not at the paragraph's own next-line
        indent nor at its last line's."""
        indent = self.layout.first_indent
        if indent is None or not line.text[:1].isupper():
            return False
        own = [found for found in (self.cont, self.lines[-1].indent) if found is not None]
        return abs(line.indent - self.margin - indent) <= 1 and all(abs(line.indent - found) > 2 for found in own)

    def add(self, line: Line) -> None:
        self.lines.append(line)
        if self.cont is None:
            self.cont = line.indent

    def markdown(self) -> str:
        lines = [line.words for line in self.lines]
        if self.bullet:
            first = list(lines[0])
            if first and first[0].text == BULLET:
                first.pop(0)
            elif first:
                first[0] = Word(first[0].text.removeprefix(BULLET).lstrip(), first[0].style, first[0].x0, first[0].x1)
            return "- " + render_words([first, *lines[1:]])
        return render_words(lines)


def _is_bullet(line: Line) -> bool:
    return bool(line.words) and line.words[0].text.startswith(BULLET)


_CRAFTING = re.compile(r"^\**\s*Crafting (Components?|Materials?)\s*\**\s*:?\s*\**\s*:?\s*", re.IGNORECASE)


class _Parser:
    def __init__(self, layout: Layout = CHAPTER_18) -> None:
        self.layout = layout
        self.items: list[RawItem] = []
        self.problems: list[Problem] = []
        self.sections: list[str] = []
        self.chapter = ""
        self.chapter_line: Line | None = None  # the block fed last, when a chapter line
        self.item: RawItem | None = None
        self.heading: list[Line] = []
        self.type_lines: list[Line] | None = None
        self.crafting: list[Line] | None = None
        self.paragraph: _Paragraph | None = None
        self.caption: list[Line] | None = None
        self.last_was_table = False
        self.margin = 0.0

    # the stream

    def feed(self, block: Block) -> None:  # noqa: PLR0911, PLR0912 (one branch per kind of line)
        last_chapter, self.chapter_line = self.chapter_line, None
        if isinstance(block, Table):
            self._resolve_heading(None)
            self._close_header_parts()
            self._table(block)
            return
        if not block.words:
            return
        if block.size >= self.layout.chapter:
            self._resolve_heading(None)
            self._close_item()
            place = (block.page, block.column, block.size)
            wrapped = last_chapter is not None and (last_chapter.page, last_chapter.column, last_chapter.size) == place
            self.chapter = f"{self.chapter} {block.text}" if wrapped else block.text  # a title wrapped in two lines
            self.chapter_line = block
            return
        if block.size >= self.layout.subheading:
            if self.heading and abs(self.heading[-1].size - block.size) > 1:
                self._resolve_heading(None)
            if not self.heading:
                self._close_header_parts()
                self._flush()
            self.heading.append(block)
            return
        if self.heading:
            self._resolve_heading(block)
            if self.type_lines is not None:
                return
        if self.type_lines is not None:
            if self._type_style(block) and (block.indent >= self.layout.hanging or self._type_line_open(block)):
                self.type_lines.append(block)
                return
            self._close_type_line()
        if self.crafting is not None:
            # its next lines hang, or (a few) stay at its first line's indent, going on in lower case
            hangs = block.indent >= self.layout.hanging or (block.indent > 2 and block.text[:1].islower())
            hangs = hangs or (self.layout.crafting_goes_on and self._crafting_open(block))
            if hangs and not _is_bullet(block) and block.starts != "B":
                self.crafting.append(block)
                return
            self._close_crafting()
        if (
            self.item is not None
            and not self.item.blocks
            and self.item.crafting is None
            and _CRAFTING.match(block.text)
        ):
            self._flush()
            self.crafting = [block]
            return
        if self._header_note(block):
            self._flush()
            self.item.blocks.append(render_words([block.words]))
            return
        self._body(block)

    def finish(self) -> Parsed:
        self._resolve_heading(None)
        self._close_item()
        self._relocate_tables()
        return Parsed(self.items, self.problems, self.sections)

    def _relocate_tables(self) -> None:
        """A table the layout pushed past the next item's heading («Table: Bag of Beans» after «Bag of Devouring»)
        goes back to the item its caption names: the caption and the table(s) right after it move to the end of
        that item's text (listed in the problems as a remark)."""
        by_key = {_caption_key(item.name): item for item in self.items}
        for item in self.items:
            index = 0
            while index < len(item.blocks):
                block = item.blocks[index]
                caption = _CAPTION.fullmatch(block) if isinstance(block, str) else None
                owner = by_key.get(_caption_key(caption[1])) if caption else None
                if caption is None or owner is None or owner is item:
                    index += 1
                    continue
                end = index + 1
                while end < len(item.blocks) and isinstance(item.blocks[end], _TableBlock):
                    end += 1
                owner.blocks += item.blocks[index:end]
                del item.blocks[index:end]
                moved = f"its table «{caption[1]}» moved back from «{item.name}»"
                self.problems.append(Problem(owner.page, owner.name, moved))

    # headings and items

    def _resolve_heading(self, after: Line | None) -> None:
        """The collected name-size lines: an item's name when `after` (the next line) opens a type line, else a
        section heading."""
        if not self.heading:
            return
        name = render_words([line.words for line in self.heading], plain=True)
        first = self.heading[0]
        self.heading = []
        if after is not None and after.size < self.layout.subheading and self._opens_type_line(after):
            self._close_item()
            self.item = RawItem(name, "", first.page, self.chapter)
            self.margin = 0.0
            self.type_lines = [after]
            return
        if self.item is not None:
            self._flush()
            self.item.blocks.append(f"### {name}")
            self.last_was_table = False
        elif first.size >= self.layout.name:
            self.sections.append(f"{self.chapter}: {name}")

    def _type_style(self, line: Line) -> bool:
        return line.starts == "I" or (self.layout.plain_type_lines and line.starts == "R")

    def _opens_type_line(self, line: Line) -> bool:
        """`line` (after a heading) opens an item's type line: italic, or (`Layout.plain_type_lines`) upright; with
        `Layout.known_types` (or upright) only when it opens with a known type («Wondrous item, …», «Weapon (dagger),
        …»)."""
        if not self._type_style(line):
            return False
        if not (self.layout.known_types or line.starts != "I"):
            return True
        found = _TYPE_OPENING.match(line.text)
        return bool(found) and found["type"].strip().casefold() in ITEM_TYPES

    def _header_note(self, line: Line) -> bool:
        """`Layout.header_notes`: an upright line at the type line's indent before the rules text."""
        return (
            self.layout.header_notes
            and self.item is not None
            and not self.item.blocks
            and self.paragraph is None
            and line.starts == "R"
            and 2 < line.indent < self.layout.hanging
            # a note is one whole line («Unique (uncraftable)»); a line stopping mid-sentence opens the rules text at
            # its first-line indent («Not to be mistaken for a simple *spectral*» / «*camera*, this …»)
            and (bool(_SENTENCE_END.search(line.text.rstrip())) or line.text.rstrip().endswith(")"))
        )

    def _crafting_open(self, line: Line) -> bool:
        """The crafting paragraph stops mid-sentence and `line` goes on in lower case."""
        text = render_words([found.words for found in self.crafting or []], plain=True)
        return not _SENTENCE_END.search(text.rstrip()) and line.text[:1].islower()

    def _type_line_open(self, after: Line) -> bool:
        """A type line whose next line is at its own indent still goes on: a parenthesis open, or the next line
        opening one («Armor (shield), rare (cost 1,000 gp) or very rare» / «(cost 7,000 gp or 49,000 gp)»)."""
        text = render_words([line.words for line in self.type_lines or []], plain=True)
        return text.count("(") > text.count(")") or after.text.startswith("(")

    def _close_type_line(self) -> None:
        if self.type_lines is None or self.item is None:
            return
        self.item.type_line = render_words([line.words for line in self.type_lines], plain=True)
        self.type_lines = None

    def _close_crafting(self) -> None:
        if self.crafting is None or self.item is None:
            return
        text = render_words([line.words for line in self.crafting], plain=True)  # the book bolds its label unevenly
        match = _CRAFTING.match(text)
        rest = text[match.end() :] if match else text
        label = f"Crafting {match[1].capitalize()}" if match else "Crafting Components"
        self.item.crafting = f"**{label}:** {rest.strip()}"
        self.crafting = None

    def _close_header_parts(self) -> None:
        self._close_type_line()
        self._close_crafting()

    def _close_item(self) -> None:
        self._close_header_parts()
        self._flush()
        if self.item is not None:
            if not self.item.blocks:
                self.problems.append(Problem(self.item.page, self.item.name, "no rules text"))
            self.items.append(self.item)
        self.item = None
        self.last_was_table = False

    # body text

    def _body(self, line: Line) -> None:
        if self.item is None:
            return  # a chapter's introduction
        if line.text.startswith("TABLE:") and line.starts == "B":
            self._flush()
            self.caption = [line]
            return
        if self.caption is not None:
            if line.starts == "B" and line.text.isupper():
                self.caption.append(line)
                return
            self._flush()
        if self.paragraph is not None and self.paragraph.takes(line):
            self.paragraph.add(line)
            return
        self._flush()
        self.paragraph = _Paragraph(line, self.margin, self.layout)

    def _flush(self) -> None:
        """Closes the open paragraph or caption into the item's blocks (list items of one list together)."""
        if self.item is None:
            self.paragraph = self.caption = None
            return
        if self.caption is not None:
            text = render_words([line.words for line in self.caption], plain=True)
            self.item.blocks.append(f"**{title_case(text)}**")
            self.caption = None
            self.last_was_table = False
        if self.paragraph is not None:
            if self.paragraph.cont is not None and not self.paragraph.bullet:
                self.margin = self.paragraph.cont
            text = self.paragraph.markdown()
            previous = self.item.blocks[-1] if self.item.blocks else None
            if self.paragraph.bullet and isinstance(previous, str) and previous.startswith("- "):
                self.item.blocks[-1] = f"{previous}\n{text}"
            else:
                self.item.blocks.append(text)
            self.paragraph = None
            self.last_was_table = False

    def _table(self, table: Table) -> None:
        if self.item is None:
            return
        caption = self.caption is not None
        self._flush()
        rows = [list(row) for row in table.rows if any(cell.strip() for cell in row)]
        if not rows:
            return
        if table.header:  # the book repeats the header row inside a long table (Ioun Stones)
            rows = [rows[0], *[row for row in rows[1:] if row != rows[0]]]
        previous = self.item.blocks[-1] if self.item.blocks else None
        continued = not table.header or rows[0] == (previous.rows[0] if isinstance(previous, _TableBlock) else None)
        if self.last_was_table and not caption and isinstance(previous, _TableBlock) and continued:
            if table.header:
                rows = rows[1:]  # the header repeated after a column or page break
            if previous.header:  # … or further down the next column (Ioun Stones)
                rows = [row for row in rows if row != previous.rows[0]]
            if rows and not rows[0][0].strip() and previous.rows:
                last = previous.rows[-1]
                for index, cell in enumerate(rows[0]):
                    if index < len(last) and cell.strip():
                        last[index] = f"{last[index]} {cell}".strip()
                rows = rows[1:]
            previous.rows.extend(rows)
            return
        if not table.header:
            self.problems.append(Problem(table.page, self.item.name, "a table without a header row (first row used)"))
        self.item.blocks.append(_TableBlock(rows, table.header))
        self.last_was_table = True


_CAPTION = re.compile(r"\*\*Table: (.+)\*\*")


def _caption_key(name: str) -> str:
    """A name as a table caption may give it: lower case, letters and digits only, plurals dropped (`Bags of
    Tricks` = `Bag of Tricks`)."""
    words = re.findall(r"[a-z0-9]+", name.casefold().replace("’", "").replace("'", ""))
    return " ".join(w[:-1] if len(w) > 3 and w.endswith("s") and w[-2] not in "su" else w for w in words)


def parse(blocks: Sequence[Block], layout: Layout = CHAPTER_18) -> Parsed:
    parser = _Parser(layout)
    for block in blocks:
        parser.feed(block)
    return parser.finish()


@dataclass
class GazetteIssue:
    """A Gate Pass Gazette issue's magic items. `not_read`: the item-like entries refused (their type line names no
    known type, or is not «<type>, <rarity> (…)»); `remarks`: what was read with a remark (`Parsed.problems`);
    `sections`: the headings that are no item (archetype features, monsters, challenges …)."""

    items: list[RawItem]
    not_read: list[str]
    remarks: list[str]
    sections: list[str]


def gazette_issue(blocks: Sequence[Block]) -> GazetteIssue:
    """An issue's blocks (all its pages) → its magic items: a 13-point name with a type line after it (`GAZETTE`);
    monsters, traps, archetypes, mundane gear and the rest have none, and are listed as sections."""
    parsed = parse(blocks, GAZETTE)
    items, not_read = [], []
    for item in parsed.items:
        try:
            parse_type_line(item.type_line)
        except TypeLineError as error:
            not_read.append(f"p{item.page} «{item.name}»: {error}")
            continue
        items.append(item)
    remarks = [f"p{problem.page} «{problem.name}»: {problem.what}" for problem in parsed.problems]
    return GazetteIssue(items, not_read, remarks, parsed.sections)
