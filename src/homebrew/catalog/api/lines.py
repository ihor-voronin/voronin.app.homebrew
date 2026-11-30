"""The line under a catalog result's name: the card's header in Ukrainian (`Закляття, 1-й рівень, втілення`,
`Предмет, рідкісний`; any other kind: its label). The words are the card's (`homebrew.cards.domain.facts`, a test
keeps them equal); this context does not import it."""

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


def line(category: str, facets: dict[str, str | int]) -> str:
    parts = [KIND_UK.get(category, category)]
    if category == "spell":
        level = facets.get("level")
        if isinstance(level, int) and not isinstance(level, bool):
            parts.append("замовляння" if level == 0 else f"{level}-й рівень")
        if school := _word(facets.get("school"), SCHOOLS):
            parts.append(school)
    elif category == "item" and (rarity := _word(facets.get("rarity"), RARITIES)):
        parts.append(rarity)
    return ", ".join(parts)


def _word(value: object, names: dict[str, str]) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return names.get(value.strip().lower(), value.strip()).lower()
