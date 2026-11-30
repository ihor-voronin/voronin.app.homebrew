"""The card's header and key data per category, in Ukrainian. Values come from the compendium `data` and the
mechanics record; what the author left empty is skipped."""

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
            ]
        case "background":
            rows = [("Особливість", _text(data.get("feature")))]
        case "feat" | "optionalfeature":
            rows = [("Передумова", _text(data.get("prerequisite")))]
        case "subclass":
            rows = [("Клас", _own_class(data.get("class")) or _mapped(data.get("class"), CLASSES))]
            rows.append(("Рівень", _level(data.get("level"))))
        case _:
            rows = []
    return [Fact(label, value) for label, value in rows if value]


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
