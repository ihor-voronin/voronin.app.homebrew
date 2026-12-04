"""The PDF → lines and tables in reading order (`tools.a5esrd.parse`'s input), with pdfplumber (a dev-only tool
dependency).

The chapter is set in two columns (the left one from x 72, the right one from x 324, split at the page's middle).
A page is read top to bottom in bands cut by the tables that span both columns: in each band the left column, then
the right one, then the spanning table. Tables are pdfplumber's (`find_tables`: the book draws every cell as a filled
rectangle); a word whose middle lies in a table is that table's, in the cell holding it. Lines are words of one
column within 3 points of the same top, with their font: bold (`Bold` in the font's name), italic (`Italic`) or
regular. The running footer («A5E System Reference Document», 9 points, below y 720) is dropped.
"""

from collections import defaultdict
from pathlib import Path

import pdfplumber

from tools.a5esrd.parse import Block, Line, Table, Word, render_words

MIDDLE = 306.0
COLUMN_LEFT = (72.0, 324.0)
FOOTER_TOP = 720.0
SAME_LINE = 3.0


def read_blocks(path: Path) -> list[Block]:
    blocks: list[Block] = []
    with pdfplumber.open(path) as pdf:
        for number, page in enumerate(pdf.pages, 1):
            blocks += page_blocks(number, page)
    return blocks


def _style(fontname: str) -> str:
    return "B" if "Bold" in fontname else "I" if "Italic" in fontname else "R"


def page_blocks(number: int, page) -> list[Block]:
    words = [
        word
        for word in page.extract_words(extra_attrs=["fontname", "size"], x_tolerance=1.5, keep_blank_chars=False)
        if not (word["top"] > FOOTER_TOP and word["size"] < 9.5)
    ]
    found = page.find_tables()
    in_table: dict[int, list[dict]] = defaultdict(list)
    free = []
    for word in words:
        middle = ((word["x0"] + word["x1"]) / 2, (word["top"] + word["bottom"]) / 2)
        owner = next((i for i, table in enumerate(found) if _inside(middle, table.bbox)), None)
        if owner is None:
            free.append(word)
        else:
            in_table[owner].append(word)
    tables = [_table(number, table, in_table[i]) for i, table in enumerate(found)]
    spanning = sorted(
        (
            t
            for t, table in zip(tables, found, strict=True)
            if table.bbox[0] < MIDDLE - 10 < MIDDLE + 10 < table.bbox[2]
        ),
        key=lambda t: t.top,
    )
    in_column = [t for t in tables if t not in spanning]
    blocks: list[Block] = []
    edges = [*[(t.top, t) for t in spanning], (float("inf"), None)]
    start = float("-inf")
    for edge, table in edges:
        for column in (0, 1):
            band = [
                *_lines(number, column, [w for w in free if _column(w["x0"]) == column and start <= w["top"] < edge]),
                *[t for t in in_column if t.column == column and start <= t.top < edge],
            ]
            blocks += sorted(band, key=lambda block: block.top)
        if table is not None:
            blocks.append(table)
            start = _bottom_of(table, found, tables)
    return blocks


def _bottom_of(table: Table, found, tables: list[Table]) -> float:
    return found[tables.index(table)].bbox[3]


def _inside(point: tuple[float, float], bbox: tuple[float, float, float, float]) -> bool:
    x, y = point
    return bbox[0] <= x <= bbox[2] and bbox[1] <= y <= bbox[3]


def _column(x0: float) -> int:
    return 0 if x0 < MIDDLE else 1


def _lines(number: int, column: int, words: list[dict]) -> list[Line]:
    lines: list[list[dict]] = []
    for word in sorted(words, key=lambda w: (w["top"], w["x0"])):
        if lines and abs(word["top"] - lines[-1][0]["top"]) <= SAME_LINE:
            lines[-1].append(word)
        else:
            lines.append([word])
    out = []
    for found in lines:
        found.sort(key=lambda w: w["x0"])
        out.append(
            Line(
                page=number,
                column=column,
                top=found[0]["top"],
                indent=round(found[0]["x0"] - COLUMN_LEFT[column], 1),
                size=round(max(w["size"] for w in found), 1),
                words=tuple(_word(w) for w in found),
            )
        )
    return out


def _word(word: dict) -> Word:
    return Word(word["text"], _style(word["fontname"]), word["x0"], word["x1"])


def _table(number: int, table, words: list[dict]) -> Table:
    """The table's rows of cells as inline Markdown; a cell pdfplumber merged into its neighbour (`None`) is empty."""
    rows = []
    bold_first = False
    for index, row in enumerate(table.rows):
        cells = []
        all_bold = True
        any_word = False
        for bbox in row.cells:
            if bbox is None:
                cells.append("")
                continue
            inside = [w for w in words if _inside(((w["x0"] + w["x1"]) / 2, (w["top"] + w["bottom"]) / 2), bbox)]
            any_word = any_word or bool(inside)
            all_bold = all_bold and all(_style(w["fontname"]) == "B" for w in inside)
            cells.append(_cell(inside))
        if index == 0:
            bold_first = any_word and all_bold
        rows.append(tuple(cells))
    left = table.bbox[0]
    return Table(number, _column(left), table.bbox[1], tuple(rows), bold_first)


#: Short words a cell's line may hold alone; any other one or two letters alone are a word the narrow cell cut.
_WORDS = {
    "a",
    "an",
    "as",
    "at",
    "be",
    "by",
    "do",
    "go",
    "if",
    "in",
    "is",
    "it",
    "no",
    "of",
    "on",
    "or",
    "so",
    "to",
    "up",
}


def _cell(words: list[dict]) -> str:
    """A cell's words as one run of text; a word cut by a narrow cell (`LEVE` / `R`, `Bronz` / `e`) is joined back."""
    lines: list[list[dict]] = []
    for word in sorted(words, key=lambda w: (w["top"], w["x0"])):
        if lines and abs(word["top"] - lines[-1][0]["top"]) <= SAME_LINE:
            lines[-1].append(word)
        else:
            lines.append([word])
    joined: list[list[Word]] = []
    for found in lines:
        found.sort(key=lambda w: w["x0"])
        line = [_word(w) for w in found]
        fragment = line[0].text
        last = joined[-1][-1] if joined else None
        cut = len(fragment) <= 2 and (
            (fragment.isalpha() and fragment.lower() not in _WORDS)
            or (fragment.isdigit() and last is not None and last.text[-1:].isdigit())  # «98–10» / «0»
        )
        if last is not None and len(line) == 1 and cut:
            joined[-1][-1] = Word(last.text + line[0].text, last.style, last.x0, line[0].x1)
            continue
        joined.append(line)
    return render_words(joined)
