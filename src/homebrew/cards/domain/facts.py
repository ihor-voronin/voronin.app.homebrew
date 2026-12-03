"""The card's header and key data per category, in Ukrainian. Values come from the compendium `data` and the
mechanics record; what the author left empty is skipped."""

from collections.abc import Mapping
from dataclasses import dataclass

from homebrew.cards.domain.card import CardContent

SITE = "homebrew.voronin.app"

CATEGORY_UK = {
    "class": "Клас",
    "subclass": "Підклас",
    "species": "Вид",
    "background": "Передісторія",
    "feat": "Риса",
    "optionalfeature": "Додаткова риса",
    "spell": "Закляття",
    "item": "Предмет",
}
SCHOOLS = {
    "abjuration": "Захист",
    "conjuration": "Виклик",
    "divination": "Передбачення",
    "enchantment": "Зачарування",
    "evocation": "Втілення",
    "illusion": "Ілюзія",
    "necromancy": "Некромантія",
    "transmutation": "Перетворення",
}
RARITIES = {
    "none": "Звичайний",
    "common": "Звичайний",
    "uncommon": "Незвичайний",
    "rare": "Рідкісний",
    "very rare": "Дуже рідкісний",
    "legendary": "Легендарний",
    "artifact": "Артефакт",
    "varies": "Різна",
    "unknown": "Невідома",
}
ITEM_TYPES = {
    "weapon": "Зброя",
    "armor": "Обладунок",
    "shield": "Щит",
    "potion": "Зілля",
    "ring": "Перстень",
    "rod": "Жезл",
    "scroll": "Сувій",
    "staff": "Посох",
    "wand": "Паличка",
    "wondrous item": "Дивовижний предмет",
    "adventuring gear": "Спорядження",
    "tool": "Інструмент",
    "ammunition": "Боєприпаси",
}
SIZES = {
    "tiny": "Крихітний",
    "small": "Малий",
    "medium": "Середній",
    "large": "Великий",
    "huge": "Величезний",
    "gargantuan": "Гігантський",
}
ABILITIES = {"str": "Сил", "dex": "Спр", "con": "Тіл", "int": "Інт", "wis": "Мдр", "cha": "Хар"}
CASTERS = {
    "none": "Немає",
    "full": "Повний",
    "1/2": "Половинний",
    "1/3": "Третинний",
    "pact": "Пакт",
}
CLASSES = {
    "barbarian": "Варвар",
    "bard": "Бард",
    "cleric": "Жрець",
    "druid": "Друїд",
    "fighter": "Воїн",
    "monk": "Монах",
    "paladin": "Паладин",
    "ranger": "Рейнджер",
    "rogue": "Негідник",
    "sorcerer": "Чародій",
    "warlock": "Чаклун",
    "wizard": "Маг",
}


@dataclass(frozen=True)
class Fact:
    label: str
    value: str


def subtitle(card: CardContent) -> str:
    """The category line: `Закляття · 2-й рівень`, `Предмет · Рідкісний`."""
    parts = [CATEGORY_UK.get(card.category, card.category)]
    data = card.data
    if card.category == "spell" and (level := _level(data.get("level"), cantrip=True)):
        parts.append(level if level == "Замовляння" else f"{level} рівень")
    elif card.category == "item" and (rarity := _mapped(data.get("rarity"), RARITIES)):
        parts.append(rarity)
    elif card.category == "subclass" and (level := _level(data.get("level"))):
        parts.append(f"{level} рівень")
    return " · ".join(parts)


def facts(card: CardContent) -> list[Fact]:
    """The key data of the card's category, in reading order; empty values are left out."""
    data, mechanics = card.data, card.mechanics or {}
    rows: list[tuple[str, str | None]]
    match card.category:
        case "spell":
            rows = [
                ("Рівень", _level(data.get("level"), cantrip=True)),
                ("Школа", _mapped(data.get("school"), SCHOOLS)),
                ("Час накладання", _text(data.get("casting_time"))),
                ("Дистанція", _text(data.get("range"))),
                ("Компоненти", _text(data.get("components"))),
                ("Тривалість", _text(data.get("duration"))),
            ]
        case "item":
            rows = [
                ("Тип", _mapped(data.get("item_type"), ITEM_TYPES)),
                ("Рідкість", _mapped(data.get("rarity"), RARITIES)),
                ("Налаштування", _text(data.get("attunement"))),
                ("Дає", _item_gives(data)),
            ]
        case "class":
            hit_die = mechanics.get("hit_die")
            saves = mechanics.get("saving_throws")
            rows = [
                ("Кістка здоровʼя", None if hit_die is None else f"к{hit_die}"),
                ("Рятівні кидки", _text([ABILITIES.get(a, a) for a in saves]) if saves else None),
                ("Заклинач", _mapped(mechanics.get("caster_progression") or "none", CASTERS) if mechanics else None),
            ]
        case "species":
            speed = data.get("speed")
            rows = [
                ("Розмір", _mapped(data.get("size"), SIZES)),
                ("Швидкість", None if speed is None else f"{speed} фт"),
                ("Мови", _languages(mechanics, card.language_labels)),
            ]
        case "background":
            rows = [
                ("Особливість", _text(data.get("feature"))),
                ("Мови", _languages(mechanics, card.language_labels)),
            ]
        case "feat" | "optionalfeature":
            rows = [("Передумова", _text(data.get("prerequisite")))]
        case "subclass":
            rows = [("Клас", _own_class(data.get("class")) or _mapped(data.get("class"), CLASSES))]
            rows.append(("Рівень", _level(data.get("level"))))
        case _:
            rows = []
    return [Fact(label, value) for label, value in rows if value]


#: What an item made from a book item gives, in a word: «Обладунок +1 · 7 зарядів» (the rest is on the card page).
#: Mirrors `KIND_WORDS` of the card page (`frontend/src/features/card/gives.ts`): change both together.
BASE_KINDS = {"armor": "Обладунок", "shield": "Щит", "weapon": "Зброя", "ammunition": "Боєприпаси"}


def _item_gives(data: dict) -> str | None:
    parts: list[str] = []
    base = data.get("item_base")
    kind = base.get("kind") if isinstance(base, dict) else None
    if isinstance(kind, str) and kind in BASE_KINDS:
        bonus = data.get("magic_bonus")
        has_bonus = isinstance(bonus, int) and not isinstance(bonus, bool) and bonus > 0
        parts.append(f"{BASE_KINDS[kind]} +{bonus}" if has_bonus else BASE_KINDS[kind])
    effects = data.get("effects")
    charges = effects.get("charges") if isinstance(effects, dict) else None
    maximum = charges.get("max") if isinstance(charges, dict) else None
    if isinstance(maximum, int) and not isinstance(maximum, bool):
        parts.append(_charges_word(maximum))
    return " · ".join(parts) or None


def _languages(mechanics: dict, labels: Mapping[str, str]) -> str | None:
    """«Мови» of a species, subspecies or background (`compendium-format.json` → `homebrew.languages`): dnd's keys by
    dnd's labels (a string that is not a key, as an old copy may hold, as it is), the record's own languages, then
    «N на вибір» of any standard language and «N: <підказка>» of each own pick. Mirrors `languagesText` of the card
    page (`frontend/src/features/card/facts.ts`): change both together."""
    parts = [labels.get(key, key).strip() for key in _list(mechanics.get("languages")) if _filled(key)]
    own = [_get(language, "name_uk") for language in _list(mechanics.get("languages_custom"))]
    parts += [name.strip() for name in own if _filled(name)]
    if (count := _count(mechanics.get("languages_any_standard"))) is not None:
        parts.append(f"{count} на вибір")
    for pick in _list(mechanics.get("languages_custom_any")):
        if (count := _count(_get(pick, "count"))) is not None:
            hint = _get(pick, "text_uk")
            parts.append(f"{count}: {hint.strip()}" if _filled(hint) else f"{count} на вибір")
    text = ", ".join(parts)
    return text[:1].upper() + text[1:] or None


def _list(value: object) -> list:
    return value if isinstance(value, list) else []


def _get(value: object, key: str) -> object:
    return value.get(key) if isinstance(value, dict) else None


def _filled(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _count(value: object) -> int | None:
    """A positive whole count; anything else (0, a bool, a string) is none."""
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def _charges_word(n: int) -> str:
    """«1 заряд», «3 заряди», «5 зарядів»."""
    if 11 <= n % 100 <= 14:
        return f"{n} зарядів"
    if n % 10 == 1:
        return f"{n} заряд"
    return f"{n} заряди" if 2 <= n % 10 <= 4 else f"{n} зарядів"


def footer(card: CardContent) -> str:
    parts = [SITE, *([card.author] if card.author else []), f"v{card.n}"]
    return " · ".join(parts)


#: A subclass of the author's own class names it by its compendium id (`homebrew/class/hb-…`); the card says whose
#: class it is instead of printing the id.
OWN_CLASS = "Клас автора (homebrew)"


def _own_class(value: object) -> str | None:
    return OWN_CLASS if isinstance(value, str) and value.startswith("homebrew/class/") else None


def _text(value: object) -> str | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return "Так" if value else "Ні"
    if isinstance(value, list | tuple):
        return ", ".join(str(item) for item in value) or None
    return str(value).strip() or None


def _mapped(value: object, names: dict[str, str]) -> str | None:
    text = _text(value)
    return None if text is None else names.get(text.lower(), text)


def _level(value: object, *, cantrip: bool = False) -> str | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return _text(value)
    return "Замовляння" if cantrip and value == 0 else f"{value}-й"
