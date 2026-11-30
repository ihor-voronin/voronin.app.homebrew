"""`CardRenderer` with Pillow: a 750 x 1050 PNG, drawn in the brand's homebrew colours.

Layout, top to bottom: the category line, the title (Alegreya Bold), a rule, the key data as lines, a rule, the
author's text as plain wrapped lines (cut with «…» when it does not fit), the credit line of an open-licensed
source (when there is one) and, under a rule, the footer. The frame
has brass corner marks (brand `docs/projects/homebrew.md`, «Картка»). No headless browser, no network, no runtime
font conversion: the fonts are the `.ttf` files in `fonts/`.
"""

import io
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from homebrew.cards.domain.card import CardContent
from homebrew.cards.domain.facts import facts, footer, subtitle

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
MAX_TEXT_CHARS = 20_000  # what could ever fit is a few hundred; the rest is never measured
ELLIPSIS = "…"


@dataclass(frozen=True)
class Line:
    """A line of the text block: `y` is its top, `height` its line height."""

    text: str
    bold: bool
    x: int
    y: int
    height: int
    heading: bool = False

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
        draw.text((LEFT, SUBTITLE_Y), layout.subtitle, font=load_font("sans", True, 24), fill=ACCENT)
        title = load_font("title", True, 54)
        for text, y in zip(layout.title_lines, layout.title_ys, strict=True):
            draw.text((LEFT, y), text, font=title, fill=INK)
        for y in layout.rule_ys:
            draw.line((LEFT, y, RIGHT, y), fill=LINE, width=2)
        label_font, value_font = load_font("sans", False, 24), load_font("sans", True, 24)
        for fact in layout.fact_lines:
            if fact.label is not None:
                draw.text((LEFT, fact.y), fact.label, font=label_font, fill=MUTED)
            draw.text((layout.fact_x, fact.y), fact.text, font=value_font, fill=INK)
        for line in layout.text_lines:
            draw.text(
                (line.x, line.y),
                line.text,
                font=load_font("sans", line.bold, 26),
                fill=ACCENT if line.heading else INK,
            )
        footer_font = load_font("sans", False, 22)
        if layout.credit is not None:
            draw.text((LEFT, CREDIT_Y), layout.credit, font=footer_font, fill=MUTED)
        draw.line((LEFT, FOOTER_RULE_Y, RIGHT, FOOTER_RULE_Y), fill=ACCENT, width=2)
        draw.text((LEFT, FOOTER_Y), _cut(layout.footer, footer_font, TEXT_WIDTH), font=footer_font, fill=MUTED)
        out = io.BytesIO()
        image.save(out, "PNG")
        return out.getvalue()

    def width(self, text: str, bold: bool = False) -> float:
        """The measured width of a text line of the card."""
        return load_font("sans", bold, 26).getlength(text)

    def layout(self, card: CardContent) -> Layout:
        title_font = load_font("title", True, 54)
        title_lines = _fit(
            _wrap(_clean(card.name).replace("\n", " "), title_font, TEXT_WIDTH),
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
            lines = _fit(
                _wrap(_clean(row.value).replace("\n", " "), value_font, width), FACT_MAX_LINES, value_font, width
            )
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
            subtitle=subtitle(card),
            title_lines=title_lines,
            title_ys=title_ys,
            rule_ys=rule_ys,
            fact_lines=fact_lines,
            fact_x=int(fact_x),
            text_lines=text_lines,
            text_width=TEXT_WIDTH,
            text_limit=text_limit,
            footer=footer(card),
            credit=credit,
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


def _clean(text: str) -> str:
    """No control or invisible format characters (they draw as boxes or break measuring); tabs become spaces."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    return "".join(ch for ch in text if ch == "\n" or unicodedata.category(ch) not in ("Cc", "Cf", "Cs"))


_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$")
_BULLET = re.compile(r"^\s*[-*+]\s+(.*)$")
_QUOTE = re.compile(r"^\s{0,3}>\s?")
_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_EMPHASIS = (
    re.compile(r"\*\*(.+?)\*\*"),
    re.compile(r"__(.+?)__"),
    re.compile(r"\*(.+?)\*"),
    re.compile(r"(?<![\w])_(.+?)_(?![\w])"),
    re.compile(r"`+([^`]*)`+"),
)


def _inline(text: str) -> str:
    text = _LINK.sub(r"\1", text)
    for pattern in _EMPHASIS:
        text = pattern.sub(r"\1", text)
    return text.replace("`", "").strip()


def _blocks(markdown: str) -> list[tuple[str, bool, bool]]:
    """The author's markdown as (text, heading, gap before) per source line; blank lines become a gap."""
    blocks: list[tuple[str, bool, bool]] = []
    gap = False
    for raw in _clean(markdown[:MAX_TEXT_CHARS]).split("\n"):
        line = _QUOTE.sub("", raw)
        if not line.strip():
            gap = bool(blocks)
            continue
        if match := _HEADING.match(line):
            blocks.append((_inline(match.group(1)), True, gap))
        elif match := _BULLET.match(line):
            blocks.append((f"• {_inline(match.group(1))}", False, gap))
        else:
            blocks.append((_inline(line), False, gap))
        gap = False
    return [block for block in blocks if block[0]]


def _text_lines(markdown: str, top: int, limit: int = TEXT_LIMIT) -> list[Line]:
    """The text as wrapped lines from `top` down to `limit`; when more is left, the last line ends with «…»."""
    lines: list[Line] = []
    y = top
    for text, heading, gap in _blocks(markdown):
        font = load_font("sans", heading, 26)
        y += PARAGRAPH_GAP if gap and lines else 0
        for piece in _wrap(text, font, TEXT_WIDTH):
            if y + TEXT_LINE > limit:
                if lines:
                    last = lines[-1]
                    lines[-1] = Line(
                        _with_ellipsis(last.text, load_font("sans", last.bold, 26), TEXT_WIDTH),
                        last.bold,
                        last.x,
                        last.y,
                        last.height,
                        last.heading,
                    )
                return lines
            lines.append(Line(piece, heading, LEFT, y, TEXT_LINE, heading))
            y += TEXT_LINE
    return lines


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
