"""The Pillow card: size, text fitting, glyph coverage, and the key data of each category."""

import io

import pytest
from PIL import Image, ImageDraw

from homebrew.cards.domain.card import CardContent
from homebrew.cards.domain.facts import facts, footer, subtitle
from homebrew.cards.infrastructure.pillow_renderer import HEIGHT, WIDTH, PillowCardRenderer, load_font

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


def test_markdown_is_plain_lines_with_bold_headings() -> None:
    layout = PillowCardRenderer().layout(card(text="# Заголовок\n\nЗвичайний **жирний** _курсив_ `код`.\n\n- пункт"))

    assert [(line.text, line.bold) for line in layout.text_lines] == [
        ("Заголовок", True),
        ("Звичайний жирний курсив код.", False),
        ("• пункт", False),
    ]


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
