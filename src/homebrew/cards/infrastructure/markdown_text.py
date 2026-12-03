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
_SEPARATOR_CELL = re.compile(r":?-+:?")


class _Link:
    """A link of the inline pieces' list: emphasis wraps a stretch of it in a node without moving the rest."""

    __slots__ = ("next", "piece", "prev")

    def __init__(self, piece: "_Piece") -> None:
        self.piece = piece
        self.prev: _Link = self
        self.next: _Link = self

    def unlink(self) -> None:
        self.prev.next = self.next
        self.next.prev = self.prev


@dataclass(eq=False)
class _Delimiter:
    marker: str
    count: int
    length: int
    open: bool
    close: bool
    #: Its place among the delimiters, its link and its neighbours in the delimiter stack.
    order: int = 0
    link: _Link | None = None
    before: "_Delimiter | None" = None
    after: "_Delimiter | None" = None

    def drop(self) -> None:
        """Out of the delimiter stack (its text stays, as typed)."""
        if self.before is not None:
            self.before.after = self.after
        if self.after is not None:
            self.after.before = self.before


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


def _matches(opener: _Delimiter, closer: _Delimiter) -> bool:
    """Whether `opener` may close with `closer` (same marker, CommonMark's rule of three)."""
    if opener.marker != closer.marker or not opener.open:
        return False
    both = opener.close or closer.open
    of_three = (opener.length + closer.length) % 3 == 0 and not (opener.length % 3 == 0 and closer.length % 3 == 0)
    return not (both and of_three)


def _linked(pieces: list[_Piece]) -> tuple[_Link, _Delimiter | None]:
    """The pieces as a ring of links after a head link, and the first of their delimiters (each knows its neighbours
    in the delimiter stack)."""
    head = _Link("")
    first: _Delimiter | None = None
    last: _Delimiter | None = None
    for order, piece in enumerate(pieces):
        link = _Link(piece)
        link.prev, link.next = head.prev, head
        head.prev.next = link
        head.prev = link
        if isinstance(piece, _Delimiter):
            piece.order, piece.link, piece.before = order, link, last
            if last is None:
                first = piece
            else:
                last.after = piece
            last = piece
    return head, first


def _wrap(opener: _Delimiter, closer: _Delimiter) -> None:
    """Everything between the two runs into a `strong` (two markers of each) or `em` node; the delimiters between them
    stay as typed."""
    assert opener.link is not None and closer.link is not None
    use = 2 if opener.count >= 2 and closer.count >= 2 else 1
    children: list[_Piece] = []
    link = opener.link.next
    while link is not closer.link:
        children.append(_literal(link.piece))
        link = link.next
    between = opener.after
    while between is not None and between is not closer:
        between.drop()
        between = between.after
    node = _Link(_Node(use == 2, children))
    node.prev, node.next = opener.link, closer.link
    opener.link.next = closer.link.prev = node
    opener.count -= use
    closer.count -= use
    if not opener.count:
        opener.link.unlink()
        opener.drop()


def _emphasis(pieces: list[_Piece]) -> list[_Piece]:
    """CommonMark's matching of the delimiter runs: each closer takes the nearest opener of its marker. As in
    CommonMark, a closer that finds no opener sets the floor the next closers of its kind search down to, so the
    matching stays near linear in the number of runs."""
    head, closer = _linked(pieces)
    floors: dict[tuple[str, bool, int], int] = {}
    while closer is not None:
        if not closer.close:
            closer = closer.after
            continue
        kind = (closer.marker, closer.open, closer.length % 3)
        floor = floors.get(kind, -1)
        opener = closer.before
        while opener is not None and opener.order > floor and not _matches(opener, closer):
            opener = opener.before
        if opener is not None and opener.order > floor:
            _wrap(opener, closer)
            if closer.count:
                continue
            closer.link.unlink()  # type: ignore[union-attr]  # every delimiter has its link
        else:
            floors[kind] = closer.before.order if closer.before is not None else -1
            if closer.open:
                closer = closer.after
                continue
        following = closer.after
        closer.drop()
        closer = following
    result: list[_Piece] = []
    link = head.next
    while link is not head:
        result.append(link.piece)
        link = link.next
    return result


def _flatten(pieces: list[_Piece], into: list[Run]) -> None:
    """The pieces as runs, nodes opened without recursion (a long run of markers nests deep)."""
    stack: list[tuple[list[_Piece], int, bool]] = [(pieces, 0, False)]
    while stack:
        items, index, bold = stack.pop()
        while index < len(items):
            piece = items[index]
            index += 1
            if isinstance(piece, _Node):
                stack.append((items, index, bold))
                items, index, bold = piece.children, 0, bold or piece.strong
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


def stripped(runs: list[Run]) -> list[Run]:
    """The runs without the outer whitespace."""
    runs = merged(runs)
    if runs:
        runs[0] = (runs[0][0].lstrip(), runs[0][1])
        runs[-1] = (runs[-1][0].rstrip(), runs[-1][1])
    return merged(runs)


def inline_runs(text: str) -> list[Run]:
    """The author's text as runs of (text, bold), without the outer whitespace; its line breaks stay in the runs."""
    runs: list[Run] = []
    _flatten(_pieces(text), runs)
    return stripped(runs)


def split_lines(runs: list[Run]) -> list[list[Run]]:
    """Runs that hold line breaks as the runs of each line, each without its outer whitespace."""
    lines: list[list[Run]] = [[]]
    for text, bold in runs:
        for index, part in enumerate(text.split("\n")):
            if index:
                lines.append([])
            lines[-1].append((part, bold))
    return [stripped(line) for line in lines]


# --- tables ------------------------------------------------------------------------------------


def is_separator(line: str) -> bool:
    """A table's separator row (`|---|:--:|`): cells of dashes with optional colons, with at least one pipe."""
    text = line.strip()
    if "|" not in text:
        return False
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|"):
        text = text[:-1]
    return all(_SEPARATOR_CELL.fullmatch(cell.strip()) for cell in text.split("|"))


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


def glued_splits(line: str) -> list[tuple[int, int]]:
    """Each ` |` of the line as (where the space is, how many cells the rest from its `|` has), in one pass: a pipe
    after a backslash is part of a cell, the outer pipes of the rest are not separators (as `cells` counts them)."""
    end = len(line.rstrip())
    unescaped = [char == "|" and (at == 0 or line[at - 1] != "\\") for at, char in enumerate(line[:end])]
    trailing = end - 1 if end and unescaped[end - 1] else -1
    after = [0] * (end + 1)  # unescaped pipes from each position on
    for at in range(end - 1, -1, -1):
        after[at] = after[at + 1] + unescaped[at]
    return [
        (match.start(), 1 + after[match.start() + 2] - (trailing > match.start() + 1))
        for match in re.finditer(r" \|", line[:end])
    ]


def unglued(lines: list[str]) -> list[str]:
    """The lines with every table header glued to the text before it on a line of its own: the split is at the first
    ` |` after which the rest has as many cells as the separator row under it (some imported texts glue them)."""
    result: list[str] = []
    for index, line in enumerate(lines):
        following = lines[index + 1] if index + 1 < len(lines) else None
        if following is not None and is_separator(following) and not is_separator(line) and "|" in line:
            count = len(cells(following))
            if len(cells(line)) != count:
                for at, found in glued_splits(line):
                    if found == count and line[:at].strip():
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
