"""The author's markdown as the PNG card draws it: inline text as runs of (text, bold), and pipe tables' rows.

The same subset as the card page (`frontend/src/features/card/markdown.ts`): `**bold**`, `__bold__` and
`***bold italic***` are bold runs; `*italic*` and `_italic_` lose their markers (no italic font is bundled); links and
images are their text, inline code is plain text. Markers are paired by CommonMark's delimiter rules, so a marker
without its pair (`2 * 3 * 4`, `**без пари`, `snake_case`) stays as typed.
"""

import re
import unicodedata
from dataclasses import dataclass

Run = tuple[str, bool]

_ESCAPABLE = frozenset("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")
_LINK = re.compile(r"!?\[([^\[\]\n]*)\]\(\s*<?((?:[^()\s<>]|\([^()\s]*\))*)>?(?:\s+(?:\"[^\"\n]*\"|'[^'\n]*'))?\s*\)")
_SEPARATOR = re.compile(r"^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$")


@dataclass
class _Delimiter:
    marker: str
    count: int
    length: int
    open: bool
    close: bool


@dataclass
class _Node:
    strong: bool
    children: list["_Piece"]


_Piece = str | _Delimiter | _Node


def _space(char: str) -> bool:
    return not char or char.isspace()


def _punctuation(char: str) -> bool:
    return bool(char) and unicodedata.category(char)[0] in "PS"


def _delimiter(marker: str, length: int, before: str, after: str) -> _Delimiter:
    """A run of `*` or `_` and whether it may open or close emphasis (CommonMark's flanking rules)."""
    left = not _space(after) and (not _punctuation(after) or _space(before) or _punctuation(before))
    right = not _space(before) and (not _punctuation(before) or _space(after) or _punctuation(after))
    if marker == "*":
        return _Delimiter(marker, length, length, left, right)
    opens = left and (not right or _punctuation(before))
    closes = right and (not left or _punctuation(after))
    return _Delimiter(marker, length, length, opens, closes)


def _literal(piece: _Piece) -> str | _Node:
    return piece.marker * piece.count if isinstance(piece, _Delimiter) else piece


def _code(text: str, at: int) -> tuple[str, int]:
    """Inline code from `at` (a run of backticks) as plain text, and where it ends; unclosed: the backticks."""
    end = at
    while end < len(text) and text[end] == "`":
        end += 1
    fence = text[at:end]
    close = text.find(fence, end)
    if close >= 0 and text[close + len(fence) : close + len(fence) + 1] != "`":
        return text[end:close], close + len(fence)
    return fence, end


def _pieces(text: str) -> list[_Piece]:
    pieces: list[_Piece] = []
    plain: list[str] = []

    def push(piece: _Piece) -> None:
        if plain:
            pieces.append("".join(plain))
            plain.clear()
        pieces.append(piece)

    at = 0
    while at < len(text):
        char = text[at]
        link = _LINK.match(text, at) if char in "[!" else None
        if char == "\\" and at + 1 < len(text) and text[at + 1] in _ESCAPABLE:
            plain.append(text[at + 1])
            at += 2
        elif char == "`":
            code, at = _code(text, at)
            plain.append(code)
        elif link:
            for inner in _pieces(link.group(1)):
                push(_literal(inner))
            at = link.end()
        elif char in "*_":
            end = at
            while end < len(text) and text[end] == char:
                end += 1
            push(_delimiter(char, end - at, text[at - 1] if at else "", text[end] if end < len(text) else ""))
            at = end
        else:
            plain.append(char)
            at += 1
    if plain:
        pieces.append("".join(plain))
    return _emphasis(pieces)


def _emphasis(pieces: list[_Piece]) -> list[_Piece]:
    """CommonMark's matching of the delimiter runs: each closer takes the nearest opener of its marker."""
    index = 0
    while index < len(pieces):
        closer = pieces[index]
        if not isinstance(closer, _Delimiter) or not closer.close:
            index += 1
            continue
        found = -1
        for back in range(index - 1, -1, -1):
            opener = pieces[back]
            if not isinstance(opener, _Delimiter) or opener.marker != closer.marker or not opener.open:
                continue
            both = opener.close or closer.open
            of_three = (opener.length + closer.length) % 3 == 0 and not (
                opener.length % 3 == 0 and closer.length % 3 == 0
            )
            if both and of_three:
                continue
            found = back
            break
        if found < 0:
            index += 1
            continue
        opener = pieces[found]
        assert isinstance(opener, _Delimiter)
        use = 2 if opener.count >= 2 and closer.count >= 2 else 1
        node = _Node(use == 2, [_literal(piece) for piece in pieces[found + 1 : index]])
        opener.count -= use
        closer.count -= use
        kept: list[_Piece] = [*([opener] if opener.count else []), node, *([closer] if closer.count else [])]
        pieces[found : index + 1] = kept
        index = found + (1 if opener.count else 0) + 1
    return pieces


def _flatten(pieces: list[_Piece], bold: bool, into: list[Run]) -> None:
    for piece in pieces:
        if isinstance(piece, _Node):
            _flatten(piece.children, bold or piece.strong, into)
        else:
            into.append((piece if isinstance(piece, str) else piece.marker * piece.count, bold))


def merged(runs: list[Run] | tuple[Run, ...]) -> list[Run]:
    """Adjacent runs of the same weight as one; empty runs dropped."""
    result: list[Run] = []
    for text, bold in runs:
        if not text:
            continue
        if result and result[-1][1] == bold:
            result[-1] = (result[-1][0] + text, bold)
        else:
            result.append((text, bold))
    return result


def inline_runs(text: str) -> list[Run]:
    """A line of the author's text as runs of (text, bold), without the outer whitespace."""
    runs: list[Run] = []
    _flatten(_pieces(text), False, runs)
    runs = merged(runs)
    if runs:
        runs[0] = (runs[0][0].lstrip(), runs[0][1])
        runs[-1] = (runs[-1][0].rstrip(), runs[-1][1])
    return merged(runs)


# --- tables ------------------------------------------------------------------------------------


def is_separator(line: str) -> bool:
    return "|" in line and bool(_SEPARATOR.match(line))


def cells(row: str) -> list[str]:
    """A table row's cells: the outer pipes are optional, `\\|` is a pipe inside a cell."""
    text = row.strip()
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|") and not text.endswith("\\|"):
        text = text[:-1]
    found: list[str] = []
    current: list[str] = []
    at = 0
    while at < len(text):
        if text[at] == "\\" and text[at + 1 : at + 2] == "|":
            current.append("|")
            at += 2
            continue
        if text[at] == "|":
            found.append("".join(current).strip())
            current = []
        else:
            current.append(text[at])
        at += 1
    found.append("".join(current).strip())
    return found


def unglued(lines: list[str]) -> list[str]:
    """The lines with every table header glued to the text before it on a line of its own: the split is at the first
    ` |` after which the rest has as many cells as the separator row under it (some imported texts glue them)."""
    result: list[str] = []
    for index, line in enumerate(lines):
        following = lines[index + 1] if index + 1 < len(lines) else None
        if following is not None and is_separator(following) and not is_separator(line) and "|" in line:
            count = len(cells(following))
            if len(cells(line)) != count:
                for match in re.finditer(r" \|", line):
                    at = match.start()
                    if line[:at].strip() and len(cells(line[at + 1 :])) == count:
                        result.extend((line[:at], line[at + 1 :]))
                        break
                else:
                    result.append(line)
                continue
        result.append(line)
    return result


def starts_table(lines: list[str], index: int) -> bool:
    """A header row: a line with `|` over a separator row of as many cells."""
    if index + 1 >= len(lines):
        return False
    line, following = lines[index], lines[index + 1]
    if "|" not in line or is_separator(line) or not is_separator(following):
        return False
    return len(cells(line)) == len(cells(following))
