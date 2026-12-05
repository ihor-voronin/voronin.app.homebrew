"""The PDF → lines and tables in reading order (`tools.a5esrd.parse`'s input), with pdfplumber (a dev-only tool
dependency).

The chapter is set in two columns (the left one from x 72, the right one from x 324, split at the page's middle).
A page is read top to bottom in bands cut by the tables that span both columns: in each band the left column, then
the right one, then the spanning table. Tables are pdfplumber's (`find_tables`: the book draws every cell as a filled
rectangle); a word whose middle lies in a table is that table's, in the cell holding it. Lines are words of one
column within 3 points of the same top, with their font: bold (`Bold` in the font's name), italic (`Italic`) or
regular. The running footer («A5E System Reference Document», 9 points, below y 720) is dropped. A word a narrow
table cell hyphenated («Legen-» / «dary») is joined back when the whole word is one the chapter uses elsewhere.
"""

import re
from collections import defaultdict
from pathlib import Path

import pdfplumber

from tools.a5esrd.parse import Block, GazetteIssue, Line, Table, Word, gazette_issue, render_words

RAW_DIR = Path(__file__).resolve().parents[2] / "var" / "a5esrd" / "raw"
#: The Gate Pass Gazette's issues with magic items (issue 0 has none) and their cached PDFs (`RAW_DIR`, git-ignored;
#: https://a5esrd.com/s/<name>).
GAZETTE_ISSUES = {1: "GPG-Issue-1-SRD.pdf", 2: "GPG-Issue-2-SRD.pdf", 3: "GPG-Issue-3-SRD.pdf"}
MIDDLE = 306.0
COLUMN_LEFT = (72.0, 324.0)
FOOTER_TOP = 720.0
SAME_LINE = 3.0


def read_blocks(path: Path) -> list[Block]:
    blocks: list[Block] = []
    with pdfplumber.open(path) as pdf:
        pages = [(number, page, page_words(page)) for number, page in enumerate(pdf.pages, 1)]
        vocabulary = {
            found.lower() for _, _, words in pages for word in words for found in _LETTERS.findall(word["text"])
        }
        for number, page, words in pages:
            blocks += page_blocks(number, page, words, frozenset(vocabulary))
    return blocks


_LETTERS = re.compile(r"[A-Za-z]+")


def read_gazette(raw_dir: Path = RAW_DIR, issues: dict[int, str] | None = None) -> dict[int, GazetteIssue]:
    """Each Gazette issue's magic items (`tools.a5esrd.parse.gazette_issue`), with what was not read; the pages are
    set as the items chapter's (two columns from x 72 and 324, no running footer)."""
    issues = GAZETTE_ISSUES if issues is None else issues
    return {number: gazette_issue(read_blocks(raw_dir / name)) for number, name in sorted(issues.items())}


def page_words(page) -> list[dict]:
    """The page's words with their font and size, the running footer left out."""
    return [
        word
        for word in page.extract_words(extra_attrs=["fontname", "size"], x_tolerance=1.5, keep_blank_chars=False)
        if not (word["top"] > FOOTER_TOP and word["size"] < 9.5)
    ]


def _style(fontname: str) -> str:
    return "B" if "Bold" in fontname else "I" if "Italic" in fontname else "R"


def page_blocks(
    number: int, page, words: list[dict] | None = None, vocabulary: frozenset[str] = frozenset()
) -> list[Block]:
    """The page's lines and tables in reading order. `vocabulary`: the chapter's words in lower case (`read_blocks`),
    for the hyphenated words of table cells."""
    words = page_words(page) if words is None else words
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
    tables = [_table(number, table, in_table[i], vocabulary) for i, table in enumerate(found)]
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


def _table(number: int, table, words: list[dict], vocabulary: frozenset[str] = frozenset()) -> Table:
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
            cells.append(_cell(inside, vocabulary))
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


def _cell(words: list[dict], vocabulary: frozenset[str] = frozenset()) -> str:
    """A cell's words as one run of text; a word cut by a narrow cell (`LEVE` / `R`, `Bronz` / `e`, `Defendin` /
    `g Drum`, `Adventurer’` / `s choice`) or a number (`98–10` / `0`, `52,50` / `0 gp`) is joined back, and a
    hyphenated one (`Legen-` / `dary`, `Legend` / `-ary`) when the whole word is in `vocabulary` (the chapter's
    words)."""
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
        last = joined[-1][-1] if joined else None
        whole = _rejoined(last.text, line[0].text, vocabulary, alone=len(line) == 1) if last is not None else None
        if last is not None and whole is not None:
            joined[-1][-1] = Word(whole, last.style, last.x0, line[0].x1)
            line = line[1:]
            if line:
                joined.append(line)
            continue
        joined.append(line)
    return render_words(joined)


_THOUSANDS_CUT = re.compile(r"\d,(\d{1,2})$")


def _rejoined(last: str, fragment: str, vocabulary: frozenset[str], *, alone: bool) -> str | None:  # noqa: PLR0911 (one return per kind of cut)
    """`last` (a cell line's last word) and `fragment` (the next line's first word) as the one word a narrow cell cut,
    or None when they are two. `alone`: the fragment is its line's only word."""

    def known(word: str) -> bool:
        return "".join(_LETTERS.findall(word)).lower() in vocabulary

    def same_case(head: str, tail: str) -> bool:
        return tail[:1].islower() or (tail.isupper() and head.isupper())

    if last.endswith("-") and len(last) > 1:  # «Legen-» / «dary»
        whole = last[:-1] + fragment
        return whole if same_case(last[:-1], fragment) and known(whole) else None
    if fragment.startswith("-") and len(fragment) > 1 and last[-1:].isalpha():  # «Legend» / «-ary»
        whole = last + fragment[1:]
        return whole if same_case(last, fragment[1:]) and known(whole) else None
    if fragment.isdigit() and last[-1:].isdigit():
        thousands = _THOUSANDS_CUT.search(last)
        if thousands and len(thousands[1]) + len(fragment) == 3:  # «52,50» / «0 gp»
            return last + fragment
        return last + fragment if alone and len(fragment) <= 2 else None  # «98–10» / «0»
    if last.endswith(("’", "'")) and fragment == "s":  # «Adventurer’» / «s choice»
        return last + fragment
    cut = (
        len(fragment) <= 2
        and fragment.isalpha()
        and fragment.lower() not in _WORDS
        and last[-1:].isalpha()
        and same_case(last, fragment)
    )
    # alone on its line, the whole a word of the chapter, or one lower-case letter (no word but «a»: «Defendin» / «g»)
    if cut and (alone or known(last + fragment) or (len(fragment) == 1 and fragment.islower())):
        return last + fragment
    return None
