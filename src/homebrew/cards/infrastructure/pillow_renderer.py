"""`CardRenderer` with Pillow: a 750 x 1050 PNG, drawn in the brand's homebrew colours.

Layout, top to bottom: the category line, the title (Alegreya Bold), a rule, the key data as lines, a rule, the
author's text as wrapped lines with its bold runs drawn bold (`markdown_text.py`; cut with «…» when it does not fit),
the credit line of an open-licensed source (when there is one) and, under a rule, the footer. Every string is cut to
the publishing limits (`limits.py`) before it is measured, whatever was published before them. The frame
has brass corner marks (brand `docs/projects/homebrew.md`, «Картка»). No headless browser, no network, no runtime
font conversion: the fonts are the `.ttf` files in `fonts/`.
"""

import io
import logging
import re
import unicodedata
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from homebrew.authoring.domain.limits import MAX_NAME, MAX_SHORT, MAX_TEXT
from homebrew.cards.domain.card import CardContent
from homebrew.cards.domain.facts import facts, footer, subtitle
from homebrew.cards.infrastructure.markdown_text import (
    Run,
    cells,
    inline_runs,
    merged,
    split_lines,
    starts_table,
    unglued,
)

logger = logging.getLogger("homebrew.cards")

WIDTH, HEIGHT = 750, 1050

# Colours: voronin.app.brand `tokens/tokens.json` (bg, surface, line, ink, ink-muted) and `tokens/projects.json`,
# project `homebrew` (accent `#d1a654`).
BG = "#0c111b"
SURFACE = "#131a27"
LINE = "#243046"
INK = "#e6ecf5"
MUTED = "#8e9ab0"
ACCENT = "#d1a654"

FONTS = Path(__file__).parent / "fonts"
LEFT, RIGHT = 80, WIDTH - 80
TEXT_WIDTH = RIGHT - LEFT
SUBTITLE_Y, TITLE_Y, TITLE_LINE, TITLE_MAX_LINES = 78, 112, 62, 3
FACT_LINE, FACT_MAX_LINES = 34, 2
TEXT_LINE, PARAGRAPH_GAP = 36, 14
FOOTER_RULE_Y, FOOTER_Y = 962, 982
TEXT_LIMIT = FOOTER_RULE_Y - 18
#: The credit line sits over the footer rule; the text stops above it.
CREDIT_Y = FOOTER_RULE_Y - 36
CREDIT_TEXT_LIMIT = CREDIT_Y - 10
#: What of each string the card measures at most (the publishing limits, `limits.py`): what could ever fit is far
#: less, and an entry published before the limits (or saved any other way) stays cheap to draw. Cut with «…».
MAX_TEXT_CHARS = MAX_TEXT  # the author's text
TITLE_CHARS = MAX_NAME
CREDIT_CHARS = MAX_NAME  # the credit line, and the author's name in the footer
FACT_CHARS = MAX_SHORT  # the subtitle and each fact's value
ELLIPSIS = "…"


@dataclass(frozen=True)
class Line:
    """A line of the text block as runs of (text, bold), drawn one after another: `y` is its top, `height` its line
    height."""

    runs: tuple[Run, ...]
    x: int
    y: int
    height: int
    heading: bool = False

    @property
    def text(self) -> str:
        return "".join(text for text, _ in self.runs)

    @property
    def bold(self) -> bool:
        """The whole line is bold (a heading, a table's header)."""
        return bool(self.runs) and all(bold for _, bold in self.runs)

    @property
    def bottom(self) -> int:
        return self.y + self.height


@dataclass(frozen=True)
class FactLine:
    label: str | None  # drawn on a fact's first line only
    text: str
    y: int


@dataclass(frozen=True)
class Layout:
    subtitle: str
    title_lines: list[str]
    title_ys: list[int]
    rule_ys: list[int]
    fact_lines: list[FactLine]
    fact_x: int
    text_lines: list[Line]
    text_width: int
    text_limit: int
    footer: str
    credit: str | None = None


@lru_cache(maxsize=16)
def load_font(kind: str, bold: bool, size: int) -> ImageFont.FreeTypeFont:
    """`kind` is `title` (Alegreya, always bold) or `sans` (Alegreya Sans)."""
    name = "Alegreya-Bold" if kind == "title" else "AlegreyaSans-Bold" if bold else "AlegreyaSans-Regular"
    return ImageFont.truetype(str(FONTS / f"{name}.ttf"), size)


class PillowCardRenderer:
    def render(self, card: CardContent) -> bytes:
        layout = self.layout(card)
        image = Image.new("RGB", (WIDTH, HEIGHT), BG)
        draw = ImageDraw.Draw(image)
        _frame(draw)

        def text(xy: tuple[float, float], value: str, font: ImageFont.FreeTypeFont, fill: str) -> None:
            """Every string of the card is drawn through here: only what `_drawable` allows."""
            safe = _drawable(value, font)
            if safe:
                try:
                    draw.text(xy, safe, font=font, fill=fill)
                except LAYOUT_ERRORS:
                    logger.warning("card %s: a string Pillow cannot draw is left out", card.entry_id, exc_info=True)

        text((LEFT, SUBTITLE_Y), layout.subtitle, load_font("sans", True, 24), ACCENT)
        title = load_font("title", True, 54)
        for line_text, y in zip(layout.title_lines, layout.title_ys, strict=True):
            text((LEFT, y), line_text, title, INK)
        for y in layout.rule_ys:
            draw.line((LEFT, y, RIGHT, y), fill=LINE, width=2)
        label_font, value_font = load_font("sans", False, 24), load_font("sans", True, 24)
        for fact in layout.fact_lines:
            if fact.label is not None:
                text((LEFT, fact.y), fact.label, label_font, MUTED)
            text((layout.fact_x, fact.y), fact.text, value_font, INK)
        for line in layout.text_lines:
            x: float = line.x
            for run, bold in line.runs:
                font = load_font("sans", bold, 26)
                text((x, line.y), run, font, ACCENT if line.heading else INK)
                x += font.getlength(run)
        footer_font = load_font("sans", False, 22)
        if layout.credit is not None:
            text((LEFT, CREDIT_Y), layout.credit, footer_font, MUTED)
        draw.line((LEFT, FOOTER_RULE_Y, RIGHT, FOOTER_RULE_Y), fill=ACCENT, width=2)
        text((LEFT, FOOTER_Y), _cut(layout.footer, footer_font, TEXT_WIDTH), footer_font, MUTED)
        out = io.BytesIO()
        image.save(out, "PNG")
        return out.getvalue()

    def width(self, text: str, bold: bool = False) -> float:
        """The measured width of a text line of the card."""
        return load_font("sans", bold, 26).getlength(text)

    def line_width(self, line: Line) -> float:
        """The measured width of a text line: each run in its own font."""
        return _runs_width(line.runs)

    def layout(self, card: CardContent) -> Layout:
        card = _capped_card(card)
        title_font = load_font("title", True, 54)
        title_lines = _fit(
            _wrap(_clean(card.name), title_font, TEXT_WIDTH),
            TITLE_MAX_LINES,
            title_font,
            TEXT_WIDTH,
        )
        title_ys = [TITLE_Y + i * TITLE_LINE for i in range(len(title_lines))]
        rule_1 = TITLE_Y + len(title_lines) * TITLE_LINE + 8

        label_font, value_font = load_font("sans", False, 24), load_font("sans", True, 24)
        fact_lines: list[FactLine] = []
        fact_x = LEFT
        rows = facts(card)
        if rows:
            fact_x = LEFT + max(label_font.getlength(f"{row.label}:") for row in rows) + 16
        y = rule_1 + 20
        for row in rows:
            width = int(RIGHT - fact_x)
            value = _clean(_capped(row.value, FACT_CHARS))
            lines = _fit(_wrap(value, value_font, width), FACT_MAX_LINES, value_font, width)
            for i, text in enumerate(lines):
                fact_lines.append(FactLine(f"{row.label}:" if i == 0 else None, text, y))
                y += FACT_LINE
        rule_ys = [rule_1]
        if rows:
            y += 2
            rule_ys.append(y)
        text_limit = TEXT_LIMIT if card.credit is None else CREDIT_TEXT_LIMIT
        text_lines = _text_lines(card.text, y + 22, text_limit)
        credit = None if card.credit is None else _cut(_clean(card.credit), load_font("sans", False, 22), TEXT_WIDTH)
        return Layout(
            subtitle=_clean(_capped(subtitle(card), FACT_CHARS)),
            title_lines=title_lines,
            title_ys=title_ys,
            rule_ys=rule_ys,
            fact_lines=fact_lines,
            fact_x=int(fact_x),
            text_lines=text_lines,
            text_width=TEXT_WIDTH,
            text_limit=text_limit,
            footer=_clean(footer(card)),  # the author's name is the author's text too
            credit=credit,
        )


def _capped(text: str, limit: int) -> str:
    """`text` as it is, or its first `limit` characters with «…» last (in place of the last one, spaces before it
    dropped)."""
    return text if len(text) <= limit else text[: limit - 1].rstrip() + ELLIPSIS


def _capped_card(card: CardContent) -> CardContent:
    """The card with its title, author and credit cut to their caps (`TITLE_CHARS`, `CREDIT_CHARS`); the text is cut
    where it is read (`_blocks`)."""
    return replace(
        card,
        name=_capped(card.name, TITLE_CHARS),
        author=None if card.author is None else _capped(card.author, CREDIT_CHARS),
        credit=None if card.credit is None else _capped(card.credit, CREDIT_CHARS),
    )


def _frame(draw: ImageDraw.ImageDraw) -> None:
    draw.rectangle((20, 20, WIDTH - 21, HEIGHT - 21), fill=SURFACE, outline=LINE, width=2)
    left, top, right, bottom = 38, 38, WIDTH - 39, HEIGHT - 39
    draw.rectangle((left, top, right, bottom), outline=ACCENT, width=2)
    mark, thick = 58, 7  # brass corner marks: an L over each corner of the frame
    for x, dx in ((left, 1), (right, -1)):
        for y, dy in ((top, 1), (bottom, -1)):
            draw.rectangle(sorted_box(x - dx * 6, y - dy * 6, x + dx * mark, y + dy * (thick - 6)), fill=ACCENT)
            draw.rectangle(sorted_box(x - dx * 6, y - dy * 6, x + dx * (thick - 6), y + dy * mark), fill=ACCENT)


def sorted_box(x0: int, y0: int, x1: int, y1: int) -> tuple[int, int, int, int]:
    return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


# --- text ----------------------------------------------------------------------------------


#: Combining marks (Mn, Me) kept on one character: enough for Ukrainian (a decomposed «й», the stress mark) and Latin.
#: With libraqm (Linux) a letter under a long stack of them lays out as one glyph thousands of pixels tall, and Pillow
#: renders a drawn string as one bitmap of its box first: 20 000 marks asked for 260 megapixels.
MAX_MARKS = 2

#: Every line and paragraph break `str.splitlines` knows, `\r\n` as one. Pillow draws a string holding one as several
#: lines, and with libraqm (Linux) cannot measure or draw it at all (`RuntimeError: raqm_layout() failed`).
_BREAKS = re.compile(r"\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]")
#: The breaks between the lines of the author's text (`_blocks`), as the card page reads them.
_NEWLINES = re.compile(r"\r\n|\r|\n")
#: What Pillow raises when it cannot lay out or rasterise a string: that string is left out, not the whole card.
LAYOUT_ERRORS = (RuntimeError, ValueError, OSError)


def _one_line(text: str) -> str:
    """`text` with every line or paragraph break and tab as a space: a string the card draws is always one line."""
    return _BREAKS.sub(" ", text).replace("\t", " ")


def _clean(text: str) -> str:
    """One line of the card as it may be measured and drawn (`_one_line`); no control or invisible format characters
    (they draw as boxes or break measuring); at most `MAX_MARKS` combining marks on a character, the rest dropped."""
    kept: list[str] = []
    marks = 0
    for char in _one_line(text):
        category = unicodedata.category(char)
        if category in ("Cc", "Cf", "Cs"):
            continue
        if category in ("Mn", "Me"):
            marks += 1
            if marks > MAX_MARKS:
                continue
        else:
            marks = 0
        kept.append(char)
    return "".join(kept)


def _clean_lines(text: str) -> list[str]:
    """The lines of the author's text, each `_clean`: only LF, CRLF and CR break it, as before; any other break is
    a space within its line."""
    return [_clean(line) for line in _NEWLINES.split(text)]


def _drawable(text: str, font: ImageFont.FreeTypeFont) -> str | None:
    """`text` as it may be drawn, or None: always one line (`_one_line`). Pillow renders a string as one bitmap of its
    box, so a box wider than the card or taller than three font sizes (a layout this card never makes) is drawn
    without its combining marks, and not at all if that does not help. Measuring the box allocates nothing. A string
    Pillow cannot lay out (`LAYOUT_ERRORS`) is not drawn either."""

    def fits(candidate: str) -> bool:
        left, top, right, bottom = font.getbbox(candidate)
        return right - left <= WIDTH and bottom - top <= 3 * font.size

    text = _one_line(text)
    try:
        if fits(text):
            return text
        bare = "".join(char for char in text if unicodedata.category(char) not in ("Mn", "Me"))
        return bare if fits(bare) else None
    except LAYOUT_ERRORS:
        logger.warning("a string Pillow cannot lay out is left out of a card", exc_info=True)
        return None


#: Its closing `#`s are cut in code (`_heading`): a lazy group before `\s*#*\s*$` backtracks cubically.
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.*)$")
_BULLET = re.compile(r"^\s*[-*+]\s+(.*)$")
_NUMBERED = re.compile(r"^\s*(\d{1,9}[.)])\s+(.*)$")
_RULE = re.compile(r"^\s{0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
#: Every level of a quote's markers, as on the card page (nested quotes read as one).
_QUOTE = re.compile(r"^(?:\s{0,3}>\s?)+")
#: Between the cells of a table's row, drawn as one line; an empty cell is drawn as a dash, so the columns keep
#: their meaning.
CELL_JOIN = " · "
EMPTY_CELL = "—"


def _heading(text: str) -> str:
    """A heading's text without its closing `#`s (`## Назва ##`): they close it only after a space."""
    text = text.strip()
    bare = text.rstrip("#")
    if bare != text and (not bare or bare[-1].isspace()):
        text = bare.rstrip()
    return text


def _bold(runs: list[Run]) -> list[Run]:
    return merged([(text, True) for text, _ in runs])


def _row(line: str) -> list[Run]:
    """A table row as one line: its cells joined with « · », an empty one as «—»."""
    row: list[Run] = []
    for index, cell in enumerate(inline_runs(cell) for cell in cells(line)):
        row.extend([*([(CELL_JOIN, False)] if index else []), *(cell or [(EMPTY_CELL, False)])])
    return merged(row)


def _quoted_lines(markdown: str) -> tuple[list[str], list[bool]]:
    """The lines of the text without their quote markers, and whether each was quoted. A table's header and
    separator are read within one quote or outside it, as on the page, where a quote is a block of its own (so a
    header glued to its paragraph is split within each stretch)."""
    lines: list[str] = []
    quoted: list[bool] = []
    stretch: list[str] = []
    inside = False

    def end() -> None:
        found = unglued(stretch)
        lines.extend(found)
        quoted.extend([inside] * len(found))
        stretch.clear()

    for raw in _clean_lines(markdown[:MAX_TEXT_CHARS]):
        line = _QUOTE.sub("", raw)
        if (line != raw) != inside:
            end()
            inside = line != raw
        stretch.append(line)
    end()
    quoted.append(False)  # the line after the last has no quote, so no table starts at the last line
    return lines, quoted


def _blocks(markdown: str) -> list[tuple[list[Run], bool, bool]]:
    """The author's markdown as (runs, heading, gap before) per source line; blank lines and rules become a gap.
    A table is a line per row (a header row bold), its separator row skipped. The lines of a paragraph are read
    together, as on the card page, so bold may go on over a line break; each still draws as a line of its own."""
    blocks: list[tuple[list[Run], bool, bool]] = []
    paragraph: list[str] = []
    paragraph_gap = False

    def flush() -> None:
        for at, runs in enumerate(split_lines(inline_runs("\n".join(paragraph)))):
            blocks.append((runs, False, paragraph_gap and at == 0))
        paragraph.clear()

    gap = False
    table = False
    header_at = -2
    lines, quoted = _quoted_lines(markdown)
    for index, line in enumerate(lines):
        if index and quoted[index] != quoted[index - 1]:
            flush()  # a quote ends or begins: a block of its own, as on the page
            table = False
        if not line.strip() or _RULE.match(line):
            flush()
            gap, table = bool(blocks), False
            continue
        # As on the page: a line that is a heading or a list item is that block, never a table's header.
        is_start = (
            starts_table(lines, index)
            and quoted[index] == quoted[index + 1]
            and not (_HEADING.match(line) or _NUMBERED.match(line) or _BULLET.match(line))
        )
        if is_start:
            flush()
            blocks.append((_bold(_row(line)), False, gap))
            table, header_at = True, index
        elif table and index == header_at + 1:
            continue  # the header's own separator row; a later one is a row, as on the page
        elif table and "|" in line and not (starts_table(lines, index) and quoted[index] == quoted[index + 1]):
            blocks.append((_row(line), False, gap))
        elif match := _HEADING.match(line):
            flush()
            blocks.append((_bold(inline_runs(_heading(match.group(1)))), True, gap))
            table = False
        elif match := _NUMBERED.match(line) or _BULLET.match(line):
            flush()
            item = inline_runs(match.group(match.lastindex or 1))
            if item:  # an item with no text draws nothing
                marker = f"{match.group(1)} " if match.re is _NUMBERED else "• "
                blocks.append((merged([(marker, False), *item]), False, gap))
            table = False
        else:
            if not paragraph:
                paragraph_gap = gap
            paragraph.append(line)
            table = False
        gap = False
    flush()
    return [block for block in blocks if block[0]]


def _text_lines(markdown: str, top: int, limit: int = TEXT_LIMIT) -> list[Line]:
    """The text as wrapped lines from `top` down to `limit`; when more is left, the last line ends with «…». A block
    is wrapped only as far as the lines left can show (one more tells that the text goes on)."""
    lines: list[Line] = []
    y = top
    for runs, heading, gap in _blocks(markdown):
        y += PARAGRAPH_GAP if gap and lines else 0
        for piece in _wrap_runs(runs, TEXT_WIDTH, max(0, (limit - y) // TEXT_LINE) + 1):
            if y + TEXT_LINE > limit:
                if lines:
                    last = lines[-1]
                    lines[-1] = Line(
                        _runs_with_ellipsis(last.runs, TEXT_WIDTH), last.x, last.y, last.height, last.heading
                    )
                return lines
            lines.append(Line(piece, LEFT, y, TEXT_LINE, heading))
            y += TEXT_LINE
    return lines


def _runs_width(runs: list[Run] | tuple[Run, ...]) -> float:
    return sum(load_font("sans", bold, 26).getlength(text) for text, bold in merged(runs))


def _words(runs: list[Run]) -> list[list[Run]]:
    """The runs as words (a word may change weight inside, as in `**Сила**:`)."""
    words: list[list[Run]] = []
    new_word = True
    for text, bold in runs:
        for part in re.split(r"(\s+)", text):
            if not part:
                continue
            if part.isspace():
                new_word = True
            elif new_word:
                words.append([(part, bold)])
                new_word = False
            else:
                words[-1].append((part, bold))
    return words


def _split_runs(runs: list[Run], at: int) -> tuple[list[Run], list[Run]]:
    """The runs before and after the `at`-th character."""
    head: list[Run] = []
    tail: list[Run] = []
    for text, bold in runs:
        if at >= len(text):
            head.append((text, bold))
        elif at <= 0:
            tail.append((text, bold))
        else:
            head.append((text[:at], bold))
            tail.append((text[at:], bold))
        at -= len(text)
    return head, tail


def _fitting(runs: list[Run], width: float) -> int:
    """How many characters of `runs` fit in `width` (each run in its own font). Only a prefix about a line long is
    measured, however long the runs are: the search doubles a cap from 64 characters, then halves."""
    size = sum(len(text) for text, _ in runs)
    cap = min(size, 64)
    while cap < size and _runs_width(_split_runs(runs, cap)[0]) <= width:
        cap = min(size, cap * 2)
    low, high = 0, cap
    while low < high:
        mid = (low + high + 1) // 2
        if _runs_width(_split_runs(runs, mid)[0]) <= width:
            low = mid
        else:
            high = mid - 1
    return low


def _wrap_runs(runs: list[Run], width: float, max_lines: int | None = None) -> list[tuple[Run, ...]]:
    """Greedy wrap by measured width, each run in its own font; a word wider than the line is broken. With
    `max_lines`, the wrap stops once it has that many lines."""
    lines: list[list[Run]] = []
    current: list[Run] = []

    def full() -> bool:
        return max_lines is not None and len(lines) >= max_lines

    for word in _words(runs):
        space = [(" ", current[-1][1] and word[0][1])] if current else []
        candidate = [*current, *space, *word]
        if _runs_width(candidate) <= width:
            current = candidate
            continue
        if current:
            lines.append(current)
        rest = word
        while not full():
            fits = _fitting(rest, width)
            if fits >= sum(len(text) for text, _ in rest):
                break
            head, rest = _split_runs(rest, max(1, fits))
            lines.append(head)
        current = rest
        if full():
            return [tuple(merged(line)) for line in lines]
    if current:
        lines.append(current)
    return [tuple(merged(line)) for line in lines]


def _runs_with_ellipsis(runs: tuple[Run, ...], width: float) -> tuple[Run, ...]:
    """The line with «…» at its end, shortened until it fits; the «…» takes the weight of the text before it."""
    chars = [(char, bold) for text, bold in runs for char in text]

    def ended(count: int) -> list[Run]:
        kept = chars[:count]
        while kept and kept[-1][0].isspace():
            kept.pop()
        return [*kept, (ELLIPSIS, kept[-1][1] if kept else False)]

    low, high = 0, len(chars)
    while low < high:  # the longest start of the line that fits with «…»
        mid = (low + high + 1) // 2
        if _runs_width(ended(mid)) <= width:
            low = mid
        else:
            high = mid - 1
    return tuple(merged(ended(low)))


def _wrap(text: str, font: ImageFont.FreeTypeFont, width: float) -> list[str]:
    """Greedy wrap by measured width; a word wider than the line is broken."""
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}" if current else word
        if font.getlength(candidate) <= width:
            current = candidate
            continue
        if current:
            lines.append(current)
        rest = word
        while font.getlength(rest) > width:
            cut = max(1, _longest_prefix(rest, font, width))
            lines.append(rest[:cut])
            rest = rest[cut:]
        current = rest
    if current:
        lines.append(current)
    return lines


def _longest_prefix(word: str, font: ImageFont.FreeTypeFont, width: float) -> int:
    low, high = 0, len(word)
    while low < high:
        mid = (low + high + 1) // 2
        if font.getlength(word[:mid]) <= width:
            low = mid
        else:
            high = mid - 1
    return low


def _fit(lines: list[str], max_lines: int, font: ImageFont.FreeTypeFont, width: float) -> list[str]:
    if len(lines) <= max_lines:
        return lines or [""]
    kept = lines[:max_lines]
    kept[-1] = _with_ellipsis(kept[-1], font, width)
    return kept


def _with_ellipsis(line: str, font: ImageFont.FreeTypeFont, width: float) -> str:
    line = line.rstrip()
    while line and font.getlength(line + ELLIPSIS) > width:
        line = line[:-1].rstrip()
    return line + ELLIPSIS


def _cut(text: str, font: ImageFont.FreeTypeFont, width: float) -> str:
    return text if font.getlength(text) <= width else _with_ellipsis(text, font, width)
