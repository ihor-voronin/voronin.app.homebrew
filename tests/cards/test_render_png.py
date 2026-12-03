"""The Pillow card: size, text fitting, glyph coverage, and the key data of each category."""

import io
import time

import pytest
from PIL import Image, ImageDraw

from homebrew.authoring.domain.limits import MAX_NAME, MAX_SHORT, MAX_TEXT
from homebrew.cards.domain.card import CardContent
from homebrew.cards.domain.facts import facts, footer, subtitle
from homebrew.cards.infrastructure.markdown_text import cells, glued_splits, inline_runs, unglued
from homebrew.cards.infrastructure.pillow_renderer import (
    CREDIT_CHARS,
    FACT_CHARS,
    HEIGHT,
    MAX_TEXT_CHARS,
    TITLE_CHARS,
    WIDTH,
    PillowCardRenderer,
    _capped,
    _clean,
    _drawable,
    load_font,
)

SPELL = {
    "level": 2,
    "school": "evocation",
    "casting_time": "1 дія",
    "range": "18 метрів",
    "components": "V, S, M (мідний дріт)",
    "duration": "Миттєва",
}


def card(text: str = "Короткий опис.", category: str = "spell", data: dict | None = None, **changes) -> CardContent:
    base = {
        "entry_id": "hb-aaaaaaaaaa",
        "n": 1,
        "category": category,
        "name": "Іскристий ланцюг",
        "text": text,
        "data": SPELL if data is None else data,
        "mechanics": None,
        "author": "Аліса",
    }
    return CardContent(**{**base, **changes})


def test_png_size_750x1050() -> None:
    png = PillowCardRenderer().render(card())

    image = Image.open(io.BytesIO(png))
    assert image.format == "PNG"
    assert image.size == (750, 1050) == (WIDTH, HEIGHT)


def test_render_is_idempotent() -> None:
    renderer = PillowCardRenderer()

    assert renderer.render(card()) == renderer.render(card())


def test_long_text_is_cut_not_overflowing() -> None:
    renderer = PillowCardRenderer()
    long = card(text=("Ланцюг іскор перескакує між істотами. " * 300)[:10_000])

    layout = renderer.layout(long)
    Image.open(io.BytesIO(renderer.render(long))).load()

    assert layout.text_lines[-1].text.endswith("…")
    assert all(line.bottom <= layout.text_limit for line in layout.text_lines)
    assert all(renderer.width(line.text, line.bold) <= layout.text_width for line in layout.text_lines)


def test_short_text_is_not_cut() -> None:
    layout = PillowCardRenderer().layout(card(text="Один рядок."))

    assert [line.text for line in layout.text_lines] == ["Один рядок."]


def glyph(font, char: str) -> bytes:
    image = Image.new("L", (60, 60))
    ImageDraw.Draw(image).text((5, 5), char, font=font, fill=255)
    return image.tobytes()


def test_cyrillic_and_emoji_render() -> None:
    text = "Є ї і ґ — ʼапостроф, «лапки» 🐉🔥 😀 \u200b\x00 текст"
    png = PillowCardRenderer().render(card(text=text, name="Дракон 🐉 Ґрунт"))

    assert Image.open(io.BytesIO(png)).size == (750, 1050)
    # The bundled fonts have the Ukrainian letters: they draw something other than the missing-glyph box.
    for kind, bold in (("sans", False), ("sans", True), ("title", True)):
        font = load_font(kind, bold, 30)
        missing = glyph(font, "\U0001f409")
        for letter in "єїіґЄЇІҐ":
            assert glyph(font, letter) != missing


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a" + "\u0301" * 20, "a\u0301\u0301"),  # a stack of marks: two stay
        ("за\u0301мок и\u0306", "за\u0301мок и\u0306"),  # the stress mark and a decomposed «й» stay
        ("x\u0301\u0302\u0303y\u0301\u20dd\u20dd", "x\u0301\u0302y\u0301\u20dd"),  # the count starts again at a base
        ("\u0301\u0301\u0301 a", "\u0301\u0301 a"),  # marks with no base
        ("a\u0301\u200b\u0301\u0301", "a\u0301\u0301"),  # an invisible format char between them does not reset
    ],
)
def test_combining_marks_are_capped_at_two_per_character(text: str, expected: str) -> None:
    assert _clean(text) == expected


def test_a_stack_of_combining_marks_anywhere_on_the_card_draws_no_giant_bitmap() -> None:
    """With libraqm (Linux) a base letter under 20 000 marks lays out as a glyph 70 000 px tall, a bitmap of
    260 megapixels: Pillow refuses it, and in 160 MiB it would not fit anyway."""
    stack = "a" + "\u0301" * 19_990
    content = card(
        text=stack,
        name=stack,
        author=stack,
        credit="OGL-1.0a · " + stack,
        data={**SPELL, "casting_time": stack},
    )

    png = PillowCardRenderer().render(content)

    assert Image.open(io.BytesIO(png)).size == (WIDTH, HEIGHT)


def test_a_string_too_large_to_draw_safely_is_not_drawn() -> None:
    font = load_font("sans", False, 26)

    assert _drawable("Слово з на\u0301голосом", font) == "Слово з на\u0301голосом"
    assert _drawable("x" * 5000, font) is None  # wider than the card: never rendered as one bitmap


#: Every character `str.splitlines` breaks at: with libraqm (Linux) Pillow cannot lay out a string that holds one
#: (`RuntimeError: raqm_layout() failed`), so none may reach a drawn or measured single line.
SEPARATORS = ["\n", "\r", "\r\n", "\v", "\f", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"]
SEPARATOR_NAMES = ["LF", "CR", "CRLF", "VT", "FF", "FS", "GS", "RS", "NEL", "LS", "PS"]


def drawn_strings(layout) -> list[str]:
    return [
        layout.subtitle,
        *layout.title_lines,
        *(fact.text for fact in layout.fact_lines),
        *(fact.label for fact in layout.fact_lines if fact.label),
        *(text for line in layout.text_lines for text, _ in line.runs),
        layout.credit or "",
        layout.footer,
    ]


@pytest.mark.parametrize("separator", SEPARATORS, ids=SEPARATOR_NAMES)
def test_a_line_or_paragraph_separator_anywhere_on_the_card_is_a_space(separator: str) -> None:
    """An item's rarity is any lowercase string (the subtitle), the author's name, the import's credit, a fact value
    and the title may all hold one: the card still draws, each as one line."""
    content = card(
        text=f"Перший{separator}другий",
        category="item",
        data={"rarity": f"рідкісний{separator}x", "attunement": f"так{separator}ні"},
        name=f"Назва{separator}друга",
        author=f"Аліса{separator}Боб",
        credit=f"OGL-1.0a{separator}Джерело",
    )
    renderer = PillowCardRenderer()

    layout = renderer.layout(content)
    png = renderer.render(content)

    assert Image.open(io.BytesIO(png)).size == (WIDTH, HEIGHT)
    for text in drawn_strings(layout):
        assert not any(char in text for char in "".join(SEPARATORS)), repr(text)
    assert layout.subtitle == "Предмет · рідкісний x"
    assert layout.footer == "homebrew.voronin.app · Аліса Боб · v1"
    assert layout.credit == "OGL-1.0a Джерело"


@pytest.mark.parametrize("separator", ["\n", "\r\n", "\r"], ids=["LF", "CRLF", "CR"])
def test_the_body_still_breaks_lines_at_a_newline(separator: str) -> None:
    layout = PillowCardRenderer().layout(card(text=f"Перший{separator}другий{separator}{separator}Новий абзац"))

    assert [line.text for line in layout.text_lines] == ["Перший", "другий", "Новий абзац"]
    assert layout.text_lines[2].y - layout.text_lines[1].bottom > 0  # the blank line is a paragraph gap


@pytest.mark.parametrize("separator", ["\u2028", "\u2029", "\v", "\f", "\x85"], ids=["LS", "PS", "VT", "FF", "NEL"])
def test_another_separator_in_the_body_is_a_space(separator: str) -> None:
    layout = PillowCardRenderer().layout(card(text=f"Перший{separator}другий"))

    assert [line.text for line in layout.text_lines] == ["Перший другий"]


class FailingFont:
    """A font whose layout fails as Pillow's does with libraqm for a string it cannot shape."""

    size = 26

    def __init__(self, error: Exception) -> None:
        self.error = error

    def getbbox(self, text: str) -> tuple[int, int, int, int]:
        raise self.error


@pytest.mark.parametrize("error", [RuntimeError("raqm_layout() failed"), ValueError("bad"), OSError("raster")])
def test_a_string_pillow_cannot_lay_out_is_skipped(error: Exception) -> None:
    assert _drawable("рядок", FailingFont(error)) is None


def test_a_bug_in_measuring_is_not_swallowed() -> None:
    with pytest.raises(TypeError):
        _drawable("рядок", FailingFont(TypeError("a bug")))


def test_a_string_pillow_fails_to_draw_is_skipped_and_the_rest_drawn(monkeypatch: pytest.MonkeyPatch) -> None:
    drawn: list[str] = []
    original = ImageDraw.ImageDraw.text

    def text(self, xy, value, *args, **kwargs):
        if "Аліса" in value:
            raise RuntimeError("raqm_layout() failed")
        drawn.append(value)
        return original(self, xy, value, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", text)

    png = PillowCardRenderer().render(card())

    assert Image.open(io.BytesIO(png)).size == (WIDTH, HEIGHT)
    assert "Іскристий ланцюг" in drawn
    assert not any("Аліса" in value for value in drawn)


def test_markdown_is_plain_lines_with_bold_headings() -> None:
    layout = PillowCardRenderer().layout(card(text="# Заголовок\n\nЗвичайний **жирний** _курсив_ `код`.\n\n- пункт"))

    assert [(line.text, line.bold) for line in layout.text_lines] == [
        ("Заголовок", True),
        ("Звичайний жирний курсив код.", False),
        ("• пункт", False),
    ]
    assert layout.text_lines[1].runs == (("Звичайний ", False), ("жирний", True), (" курсив код.", False))


def runs(text: str) -> list[tuple[tuple[str, bool], ...]]:
    return [line.runs for line in PillowCardRenderer().layout(card(text=text)).text_lines]


def test_bold_runs_within_a_line_with_any_marker() -> None:
    line = (("Сила.", True), (" +1 до ", False), ("Мудрості", True), (" і ", False), ("обох", True))
    line += ((", курсив.", False),)

    assert runs("**Сила.** +1 до __Мудрості__ і ***обох***, *курсив*.") == [line]


@pytest.mark.parametrize("text", ["2 * 3 * 4 і **без пари", "snake_case_name", "a ** b", "кінець*"])
def test_stray_markers_stay_as_typed(text: str) -> None:
    assert runs(text) == [((text, False),)]


def test_links_are_their_text_and_markup_is_text() -> None:
    assert runs("Див. **[тихий спочинок](https://api.open5e.com/spells/gentle-repose)** <b>x</b>") == [
        (("Див. ", False), ("тихий спочинок", True), (" <b>x</b>", False)),
    ]


def test_wrapping_measures_each_run_in_its_own_font() -> None:
    renderer = PillowCardRenderer()
    text = " ".join(f"**жирне{i}** звичайне{i}" for i in range(60))

    layout = renderer.layout(card(text=text))

    assert len(layout.text_lines) > 3
    assert all(renderer.line_width(line) <= layout.text_width for line in layout.text_lines)
    assert all(len(line.runs) > 1 for line in layout.text_lines)
    words = " ".join(line.text for line in layout.text_lines).split()
    assert words[:4] == ["жирне0", "звичайне0", "жирне1", "звичайне1"]
    bold = [word for line in layout.text_lines for text, is_bold in line.runs if is_bold for word in text.split()]
    assert bold and all(word.startswith("жирне") for word in bold)


def test_a_bold_run_draws_bold() -> None:
    renderer = PillowCardRenderer()

    assert renderer.render(card(text="**Слово** далі")) != renderer.render(card(text="Слово далі"))


def test_a_long_bold_text_is_cut_with_an_ellipsis() -> None:
    renderer = PillowCardRenderer()

    layout = renderer.layout(card(text="**" + ("Жирне слово " * 800).strip() + "**"))

    assert layout.text_lines[-1].text.endswith("…")
    assert all(line.bottom <= layout.text_limit for line in layout.text_lines)
    assert all(renderer.line_width(line) <= layout.text_width for line in layout.text_lines)
    assert all(is_bold for line in layout.text_lines for _, is_bold in line.runs)


def test_a_table_is_one_line_per_row_with_a_bold_header() -> None:
    text = "**Зв’язок:**\n\n|К10|Зв’язок|\n|:---|---:|\n|1|**Наставник**.|\n| 2 | |\n| | Сам |\n\nПісля."

    assert runs(text) == [
        (("Зв’язок:", True),),
        (("К10 · Зв’язок", True),),
        (("1 · ", False), ("Наставник", True), (".", False)),
        (("2 · —", False),),  # an empty cell keeps its column
        (("— · Сам", False),),
        (("Після.", False),),
    ]


@pytest.mark.parametrize(
    ("first", "expected"),
    [
        ("# a | b", (("a | b", True),)),
        ("- a | b", (("• a | b", False),)),
        ("1. a | b", (("1. a | b", False),)),
        ("> a | b", (("a | b", False),)),
    ],
)
def test_a_heading_item_or_quote_over_a_separator_is_that_block_not_a_table_header(
    first: str, expected: tuple[tuple[str, bool], ...]
) -> None:
    """As on the card page (`markdown.ts`): the separator line is then a plain line of text."""
    assert runs(f"{first}\n|---|---|") == [expected, (("|---|---|", False),)]


def test_a_real_table_stays_a_table_and_a_quoted_one_too() -> None:
    assert runs("a | b\n|---|---|\n1 | 2") == [(("a · b", True),), (("1 · 2", False),)]
    assert runs("> a | b\n> |---|---|\n> 1 | 2") == [(("a · b", True),), (("1 · 2", False),)]
    assert runs("Рівень жерця | Закляття |\n|---|---|\n| 1 | світло |") == [
        (("Рівень жерця · Закляття", True),),
        (("1 · світло", False),),
    ]


def test_a_later_separator_looking_line_in_a_table_is_a_row_as_on_the_page() -> None:
    assert runs("a | b\n|---|---|\n|---|---|\n1 | 2") == [
        (("a · b", True),),
        (("--- · ---", False),),
        (("1 · 2", False),),
    ]


def test_a_quote_ends_a_table_and_a_glued_header_is_split_within_one_stretch_only() -> None:
    assert runs("a | b\n|---|---|\n> 1 | 2") == [(("a · b", True),), (("1 | 2", False),)]
    assert runs("> text | a | b\n|---|---|\n| 1 | 2 |") == [
        (("text | a | b", False),),
        (("|---|---|", False),),
        (("| 1 | 2 |", False),),
    ]


def test_a_quoted_header_over_an_unquoted_separator_is_no_table() -> None:
    """The quote ends before the separator, as on the page."""
    assert runs("> a | b\n|---|---|") == [(("a | b", False),), (("|---|---|", False),)]
    assert runs("a | b\n> |---|---|") == [(("a | b", False),), (("|---|---|", False),)]


def test_bold_goes_on_over_a_line_break_of_a_paragraph_as_on_the_page() -> None:
    assert runs("**перший\nдругий** і далі\nтретій") == [
        (("перший", True),),
        (("другий", True), (" і далі", False)),
        (("третій", False),),
    ]
    assert runs("рядок **без пари\nдругий") == [(("рядок **без пари", False),), (("другий", False),)]


def test_a_list_item_with_no_text_draws_nothing() -> None:
    assert runs("- \n- пункт\n1. \n2. два") == [(("• пункт", False),), (("2. два", False),)]


def test_nested_quotes_lose_every_marker() -> None:
    assert runs(">> **a**\n> b\n" + ">" * 9000 + " c") == [(("a", True),), (("b", False),), (("c", False),)]


@pytest.mark.parametrize(
    ("text", "expected"), [("## Назва ##", "Назва"), ("# Мова C#", "Мова C#"), ("### ###", ""), ("# a   b  ", "a b")]
)
def test_a_heading_loses_its_closing_hashes_only(text: str, expected: str) -> None:
    assert [line.text for line in PillowCardRenderer().layout(card(text=text + "\n\nТекст")).text_lines][:-1] == (
        [expected] if expected else []
    )


def test_a_long_run_of_markers_nests_deep_without_recursion() -> None:
    assert runs("*" * 9000 + "слово" + "*" * 9000) == [(("слово", True),)]


#: Texts made to be slow (up to MAX_TEXT_CHARS): each took from 1 s to hours with quadratic or cubic parsing and
#: wrapping (the review of the branch `card-markdown`); now each takes about 0.1 s.
ADVERSARIAL = {
    "a header glued after many ` |`": "x |" * 6600 + "\n|---|---|",
    "many cells over a separator": "| a " * 5000 + "\n|---|---|",
    "closers with no opener": "a* " * 6666,
    "underscore closers": "a_ " * 6666,
    "openers with no closer": "*a " * 6666,
    "spaces inside a heading": "# a" + " " * 19990 + "b",
    "one long word": "x" * 19999,
    "link openings": "[a](" * 5000,
    "a bracket and a long word": "[" + "a" * 19990,
    "a separator with spaces": "a|b\n|-" + " " * 19990 + "x",
    "combining marks": "a" + "\u0301" * 19990,
    "a deep quote": ">" * 19990 + " x",
}


@pytest.mark.parametrize("text", ADVERSARIAL.values(), ids=ADVERSARIAL.keys())
def test_a_crafted_text_renders_quickly(text: str) -> None:
    started = time.perf_counter()
    PillowCardRenderer().render(card(text=text))

    assert time.perf_counter() - started < 2.0  # generous: about 0.1 s here


#: 100 000 characters where a card draws one line or two: an entry published before the length limits (or saved any
#: other way) took 15–54 s to draw with them. Words wrap, one long word is broken; both are cut before measuring.
WORDS = "Дуже довга назва " * 6_000
WORD = "я" * 100_000
LONG_STRINGS = {
    "name of words": {"name": WORDS},
    "name of one word": {"name": WORD},
    "author": {"author": WORDS},
    "author of one word": {"author": WORD},
    "credit": {"credit": "OGL-1.0a · Джерело: " + WORDS},
    "fact value": {"data": {**SPELL, "casting_time": WORDS, "range": WORD}},
    "subtitle": {"category": "item", "data": {"item_type": "wondrous item", "rarity": WORD}},
}


@pytest.mark.parametrize("changes", LONG_STRINGS.values(), ids=LONG_STRINGS.keys())
def test_a_long_name_value_or_credit_renders_quickly(changes: dict) -> None:
    started = time.perf_counter()
    png = PillowCardRenderer().render(card(**changes))

    assert time.perf_counter() - started < 1.0  # about 0.05 s here
    assert Image.open(io.BytesIO(png)).size == (WIDTH, HEIGHT)


@pytest.mark.parametrize(
    ("text", "limit", "expected"),
    [
        ("я" * 120, 120, "я" * 120),
        ("я" * 121, 120, "я" * 119 + "…"),
        ("Слово " * 100, 300, ("Слово " * 50).rstrip() + "…"),
        ("", 120, ""),
    ],
)
def test_a_string_is_capped_with_an_ellipsis(text: str, limit: int, expected: str) -> None:
    assert _capped(text, limit) == expected


def test_the_caps_are_the_publishing_limits() -> None:
    assert (TITLE_CHARS, CREDIT_CHARS, FACT_CHARS, MAX_TEXT_CHARS) == (MAX_NAME, MAX_NAME, MAX_SHORT, MAX_TEXT)


def test_title_subtitle_facts_footer_and_credit_are_capped_before_measuring() -> None:
    layout = PillowCardRenderer().layout(
        card(
            category="item",
            name=WORDS,
            author=WORD,
            credit=WORDS,
            data={"item_type": "wondrous item", "rarity": WORD, "attunement": WORDS},
        )
    )

    assert len(" ".join(layout.title_lines)) <= TITLE_CHARS
    assert len(layout.subtitle) <= FACT_CHARS
    assert len(" ".join(line.text for line in layout.fact_lines)) <= 2 * FACT_CHARS
    assert len(layout.footer) <= len("homebrew.voronin.app ·  · v1") + CREDIT_CHARS
    assert len(layout.credit) <= CREDIT_CHARS


@pytest.mark.parametrize("text", ["a* " * 30_000, "a_ " * 30_000, "*a " * 30_000, "*a a* **b " * 9000])
def test_emphasis_matching_is_near_linear(text: str) -> None:
    """90 k characters (past what a card measures): quadratic matching took ~25 s, linear takes ~0.5 s."""
    started = time.perf_counter()
    inline_runs(text)

    assert time.perf_counter() - started < 3.0


def test_the_glued_header_search_is_linear() -> None:
    line = "x |" * 30_000

    started = time.perf_counter()
    result = unglued([line, "|---|---|"])

    assert time.perf_counter() - started < 3.0  # quadratic took minutes, linear ~0.1 s
    assert result[1:] == ["|x |x |", "|---|---|"]
    assert result[0] + " " + result[1] == line


@pytest.mark.parametrize(
    "line",
    ["a | b | c |", "Текст | d6 | Слиз |", "x \\| y | a | b", "| a | b |  ", "a | \\|b | c \\|", "a |", "a | |"],
)
def test_the_counted_splits_agree_with_the_cells(line: str) -> None:
    assert glued_splits(line) == [
        (at, len(cells(line[at + 1 :]))) for at in range(len(line) - 1) if line[at : at + 2] == " |"
    ]


def test_a_table_header_glued_to_the_paragraph_is_split_off() -> None:
    text = "Ціна: 1 | 2 золоті. | d6 | Слиз |\n| --- | --- |\n| 1 | Діпса |"

    assert runs(text) == [
        (("Ціна: 1 | 2 золоті.", False),),
        (("d6 · Слиз", True),),
        (("1 · Діпса", False),),
    ]


def test_lists_keep_their_numbers_and_bullets_and_a_rule_is_a_gap() -> None:
    layout = PillowCardRenderer().layout(card(text="1. раз\n2) **два**\n\n* * *\n\n- пункт\n* інший"))

    assert [line.text for line in layout.text_lines] == ["1. раз", "2) два", "• пункт", "• інший"]
    assert layout.text_lines[1].runs == (("2) ", False), ("два", True))
    assert layout.text_lines[2].y - layout.text_lines[1].bottom > layout.text_lines[3].y - layout.text_lines[2].bottom


def test_long_title_wraps_and_is_cut() -> None:
    layout = PillowCardRenderer().layout(card(name="Дуже довга назва закляття, що не вміщається в рядок " * 6))

    assert 2 <= len(layout.title_lines) <= 3
    assert layout.title_lines[-1].endswith("…")


def test_credit_line_sits_over_the_footer_and_shortens_the_text() -> None:
    renderer = PillowCardRenderer()
    long_text = "Слово " * 2000
    credit = "OGL-1.0a · Джерело: Deep Magic for 5th Edition, Kobold Press"

    plain = renderer.layout(card(text=long_text))
    credited = renderer.layout(card(text=long_text, credit=credit))

    assert plain.credit is None
    assert credited.credit == credit
    assert credited.text_limit < plain.text_limit
    assert all(line.bottom <= credited.text_limit for line in credited.text_lines)
    assert len(credited.text_lines) < len(plain.text_lines)
    assert renderer.render(card(credit=credit)) != renderer.render(card())


def test_a_long_credit_is_cut_to_one_line() -> None:
    layout = PillowCardRenderer().layout(card(credit="На основі: " + "Дуже довга назва книги " * 20 + " · ORC"))

    assert layout.credit.endswith("…")
    assert load_font("sans", False, 22).getlength(layout.credit) <= WIDTH - 160


@pytest.mark.parametrize("label", ["Джерело", "На основі"])
def test_the_longest_included_books_credit_keeps_its_license(label: str) -> None:
    """Tal’Dorei's credit is wider than the card's line: the book's name is cut, the license (first) stays."""
    credit = f"OGL-1.0a · {label}: Critical Role: Tal’Dorei Campaign Setting, Green Ronin Publishing"

    layout = PillowCardRenderer().layout(card(credit=credit))

    assert layout.credit.startswith(f"OGL-1.0a · {label}: Critical Role")
    assert load_font("sans", False, 22).getlength(layout.credit) <= WIDTH - 160


def test_footer_with_and_without_author() -> None:
    assert footer(card()) == "homebrew.voronin.app · Аліса · v1"
    assert footer(card(author=None)) == "homebrew.voronin.app · v1"


@pytest.mark.parametrize(
    ("category", "data", "mechanics", "expected"),
    [
        ("spell", SPELL, None, ["Рівень", "Школа", "Час накладання", "Дистанція", "Компоненти", "Тривалість"]),
        (
            "item",
            {"item_type": "wondrous item", "rarity": "uncommon", "attunement": False},
            None,
            ["Тип", "Рідкість", "Налаштування"],
        ),
        (
            "class",
            {},
            {"hit_die": 10, "saving_throws": ["con", "wis"], "caster_progression": "1/2"},
            ["Кістка здоровʼя", "Рятівні кидки", "Заклинач"],
        ),
        ("species", {"size": "medium", "speed": 30}, None, ["Розмір", "Швидкість"]),
        ("background", {"feature": "Свій у порту"}, None, ["Особливість"]),
        ("feat", {"prerequisite": "Сила 13"}, None, ["Передумова"]),
        ("optionalfeature", {"prerequisite": "Рівень 5"}, None, ["Передумова"]),
        ("subclass", {"class": "fighter", "level": 3}, None, ["Клас", "Рівень"]),
    ],
)
def test_key_data_per_category(category: str, data: dict, mechanics: dict | None, expected: list[str]) -> None:
    labels = [fact.label for fact in facts(card(category=category, data=data, mechanics=mechanics))]

    assert labels == expected


def test_key_data_values_are_ukrainian_and_missing_ones_skipped() -> None:
    values = {fact.label: fact.value for fact in facts(card(data={**SPELL, "range": None, "duration": ""}))}

    assert values["Школа"] == "Втілення"
    assert values["Рівень"] == "2-й"
    assert "Дистанція" not in values
    assert "Тривалість" not in values
    assert subtitle(card(category="spell")) == "Закляття · 2-й рівень"
    assert subtitle(card(category="spell", data={**SPELL, "level": 0})) == "Закляття · Замовляння"


def test_subclass_of_an_own_class_names_no_raw_id() -> None:
    data = {"class": "homebrew/class/hb-k3x9q2m7pa", "level": 3}

    values = {fact.label: fact.value for fact in facts(card(category="subclass", data=data))}

    assert values["Клас"] == "Клас автора (homebrew)"


def test_an_item_with_a_base_and_charges_says_what_it_gives() -> None:
    data = {
        "item_type": "armor",
        "rarity": "rare",
        "item_base": {"kind": "armor", "key": "plate"},
        "magic_bonus": 1,
        "effects": {"format": 1, "charges": {"max": 7, "recharge": {"on": "dawn"}}, "grants": [], "coverage": "full"},
    }

    values = {fact.label: fact.value for fact in facts(card(category="item", data=data))}

    assert values["Дає"] == "Обладунок +1 · 7 зарядів"
    assert PillowCardRenderer().render(card(category="item", data=data)).startswith(bytes([0x89]) + b"PNG")


def test_an_item_without_effects_has_no_gives_line() -> None:
    labels = [fact.label for fact in facts(card(category="item", data={"item_type": "ring"}))]

    assert "Дає" not in labels


LANGUAGE_LABELS = {"common": "спільна", "elvish": "ельфійська"}
LANGUAGES = {
    "languages": ["common", "elvish", "старе наріччя"],
    "languages_custom": [{"name_en": "Auran", "name_uk": "ауранська"}],
    "languages_any_standard": 1,
    "languages_custom_any": [{"count": 2, "text_uk": "мертві мови"}],
}


@pytest.mark.parametrize(
    ("category", "data", "expected"),
    [
        ("species", {"size": "medium", "speed": 30}, ["Розмір", "Швидкість", "Мови"]),
        ("background", {"feature": "Свій у порту"}, ["Особливість", "Мови"]),
    ],
)
def test_species_and_background_say_their_languages(category: str, data: dict, expected: list[str]) -> None:
    content = card(category=category, data=data, mechanics=LANGUAGES, language_labels=LANGUAGE_LABELS)

    rows = facts(content)

    assert [fact.label for fact in rows] == expected
    # dnd's keys by dnd's labels (a stray string as it is), own languages, then the picks.
    assert rows[-1].value == "Спільна, ельфійська, старе наріччя, ауранська, 1 на вибір, 2: мертві мови"


def test_a_subspecies_says_its_languages_too() -> None:
    data = {"size": "small", "speed": 25, "subrace_of": "halfling"}
    mechanics = {"languages": ["common"], "languages_any_standard": 2}

    values = {
        fact.label: fact.value
        for fact in facts(card(category="species", data=data, mechanics=mechanics, language_labels=LANGUAGE_LABELS))
    }

    assert values["Мови"] == "Спільна, 2 на вибір"


@pytest.mark.parametrize(
    "mechanics",
    [
        None,
        {},
        {"languages": [], "languages_any_standard": 0, "languages_custom": [], "languages_custom_any": []},
        # What a stored record should never hold is left out, never a broken card.
        {"languages": [None, ""], "languages_any_standard": True, "languages_custom": ["Auran", {"name_uk": " "}]},
        {"languages": "common", "languages_custom_any": [{"count": 0, "text_uk": "будь-які"}, "дві"]},
    ],
)
def test_no_languages_no_languages_line(mechanics: dict | None) -> None:
    labels = [fact.label for fact in facts(card(category="species", data={"size": "medium"}, mechanics=mechanics))]

    assert "Мови" not in labels


def test_a_pick_without_its_hint_is_a_plain_choice() -> None:
    mechanics = {"languages_custom_any": [{"count": 1, "text_uk": ""}]}

    values = {fact.label: fact.value for fact in facts(card(category="background", data={}, mechanics=mechanics))}

    assert values["Мови"] == "1 на вибір"


def test_other_kinds_never_say_languages() -> None:
    labels = [
        fact.label
        for fact in facts(card(category="feat", data={}, mechanics=LANGUAGES, language_labels=LANGUAGE_LABELS))
    ]

    assert "Мови" not in labels


def test_a_long_languages_line_wraps_on_the_png() -> None:
    mechanics = {"languages_custom": [{"name_en": f"L{i}", "name_uk": f"мова номер {i}"} for i in range(12)]}
    content = card(category="species", data={"size": "medium"}, mechanics=mechanics)

    lines = [line for line in PillowCardRenderer().layout(content).fact_lines if line.label in ("Мови:", None)]

    assert lines[0].label == "Мови:"
    assert len(lines) > 1
