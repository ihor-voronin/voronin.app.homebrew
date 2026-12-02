"""The line under a catalog result's name: the card's header in Ukrainian (`Закляття, 1-й рівень, втілення`; an item
«рідкість · тип · база», `Предмет, рідкісний, дивовижний предмет, зброя`; any other kind: its label). The words are
the card's (`homebrew.cards.domain.facts`, a test keeps them equal); this context does not import it."""

KIND_UK = {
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
#: An item's base (`effect_facets.BASE_KINDS`; `other` has no word).
BASE_KINDS = {"armor": "Обладунок", "shield": "Щит", "weapon": "Зброя", "ammunition": "Боєприпаси"}


def line(category: str, facets: dict[str, object]) -> str:
    parts = [KIND_UK.get(category, category)]
    if category == "spell":
        level = facets.get("level")
        if isinstance(level, int) and not isinstance(level, bool):
            parts.append("замовляння" if level == 0 else f"{level}-й рівень")
        if school := _word(facets.get("school"), SCHOOLS):
            parts.append(school)
    elif category == "item":
        words = [
            _word(facets.get("rarity"), RARITIES),
            _word(facets.get("type"), ITEM_TYPES),
            _known(facets.get("base"), BASE_KINDS),
        ]
        for word in words:
            if word and word not in parts:  # a base that says what the type says: once
                parts.append(word)
    return ", ".join(parts)


def _known(value: object, names: dict[str, str]) -> str | None:
    """A value's word, only when it has one."""
    return names[value].lower() if isinstance(value, str) and value in names else None


def _word(value: object, names: dict[str, str]) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return names.get(value.strip().lower(), value.strip()).lower()
