"""R19, homebrew's own minimum: what an entry must say before it can be published.

dnd-sheet's contract allows `null` for an unknown value; a card or a character cannot be made of nothing, so
the fields below must be filled. A feat or an optional feature needs only its name and text (checked by the
contract), and so does a background: dnd allows it no feature (`feature: null`), as the open A5E Acolyte has
none. A subclass names a class dnd has (or a homebrew class), a subspecies a species dnd has (or a homebrew
species), and a subclass's spells are dnd's spells or homebrew ids
(whether such a homebrew spell may be named is the service's: it depends on what is published). The entry's effects
follow the rules the schema can't say and have what they need to be applied (`effects.effects_problems`). Pure rules
over the draft and dnd's pinned reference; the format's own checks stay in `FormatContract`."""

import re
from typing import Any

from homebrew.authoring.domain.contract import Problem
from homebrew.authoring.domain.dnd_reference import dnd_class, dnd_species, dnd_spell
from homebrew.authoring.domain.draft import MAX_LEVEL, Draft
from homebrew.authoring.domain.effects import effects_problems
from homebrew.authoring.domain.limits import excerpt

#: Per category: (where the field lives in the draft, key, the author's name for it), in the order listed.
REQUIRED_FIELDS: dict[str, tuple[tuple[str, str, str], ...]] = {
    "spell": (("data", "level", "Рівень"), ("data", "school", "Школа")),
    "item": (("data", "item_type", "Тип предмета"),),
    "class": (("mechanics", "hit_die", "Кістка хітів"), ("mechanics", "saving_throws", "Рятівні кидки")),
    "species": (("data", "size", "Розмір"), ("data", "speed", "Швидкість")),
    "background": (),
    "subclass": (("data", "class", "Клас"), ("data", "level", "Рівень")),
    "feat": (),
    "optionalfeature": (),
}
#: How a subclass gives its spells: always prepared (a domain, an oath) or added to the class's list (a patron).
SPELL_MODES = ("prepared", "expanded")
#: The levels of `subclass_spells.by_level`, as dnd writes them: "1" to "20".
SPELL_LEVELS = tuple(str(level) for level in range(1, MAX_LEVEL + 1))
#: A homebrew spell in a subclass spell ref, by its entry id (`build.ENTRY_ID`).
HOMEBREW_SPELL = re.compile(r"hb-[a-z2-7]{10}")
#: A subclass of one of the author's classes: the class's compendium id (`build.ENTRY_ID` in it).
HOMEBREW_CLASS = re.compile(r"homebrew/class/hb-[a-z2-7]{10}")
#: A subspecies of one of the homebrew species: the parent's compendium id (`build.ENTRY_ID` in it, as group 1).
HOMEBREW_SPECIES = re.compile(r"homebrew/species/(hb-[a-z2-7]{10})")
SPELLS = "data.subclass_spells"
#: How much of a value a message quotes when it names what dnd does not have (the value may be any length).
NAMED = 60


def completeness_problems(category: str, draft: Draft) -> list[Problem]:
    """`Заповніть поле «…»` for every required field of the category that is missing, null or blank; then what a
    subclass's class and spells, or a subspecies' parent, name that dnd does not have; then what the effects break."""
    found = []
    for part, key, label in REQUIRED_FIELDS.get(category, ()):
        source = getattr(draft, part) or {}
        if blank(source.get(key)):
            found.append(Problem(f"{part}.{key}", f"Заповніть поле «{label}»"))
    if category == "subclass":
        found += _class_problems(draft.data.get("class"))
        if "subclass_spells" in draft.data:
            found += subclass_spells_problems(draft.data["subclass_spells"])
    if category == "species":
        found += _species_parent_problems(draft.data.get("subrace_of"))
    found += effects_problems(category, draft.data, draft.features)
    return found


def subclass_spells_problems(value: Any) -> list[Problem]:
    """What is wrong in a subclass's `subclass_spells`: `{mode, by_level}`, `mode` one of `SPELL_MODES`, levels
    `"1"`..`"20"` each with a non-empty list of refs, each ref exactly `{"name_en": <a dnd spell>}` or
    `{"homebrew": <an entry id>}`. One problem per wrong ref, at its level."""
    if not isinstance(value, dict) or set(value) != {"mode", "by_level"}:
        return [Problem(SPELLS, "Закляття підкласу — це спосіб (mode) і закляття за рівнями (by_level)")]
    found = []
    if value["mode"] not in SPELL_MODES:
        how = "prepared (завжди підготовлені) чи expanded (додані до списку класу)"
        found.append(Problem(f"{SPELLS}.mode", f"Оберіть, як підклас дає закляття: {how}"))
    levels = value["by_level"]
    if not isinstance(levels, dict) or not levels:
        return [*found, Problem(f"{SPELLS}.by_level", "Додайте закляття хоча б одного рівня")]
    for level, refs in levels.items():
        where = f"{SPELLS}.by_level.{level}"
        if level not in SPELL_LEVELS:
            found.append(Problem(where, f"Рівень заклять має бути від 1 до {MAX_LEVEL}"))
        elif not isinstance(refs, list) or not refs:
            found.append(Problem(where, f"Додайте закляття {level}-го рівня або приберіть цей рівень"))
        else:
            found += [Problem(where, message) for message in map(_ref_problem, refs) if message]
    return found


def _ref_problem(ref: Any) -> str | None:
    if not isinstance(ref, dict) or len(ref) != 1 or not {"name_en", "homebrew"} & set(ref):
        return "Закляття — це англійська назва закляття з книги (name_en) або ваше закляття (homebrew)"
    if "name_en" in ref:
        name = ref["name_en"]
        if isinstance(name, str) and dnd_spell(name):
            return None
        how = "вкажіть його англійську назву, як у книзі, або ваше закляття"
        return f"Закляття «{excerpt(name, NAMED)}» немає в книзі гравця: {how}"
    if isinstance(ref["homebrew"], str) and HOMEBREW_SPELL.fullmatch(ref["homebrew"]):
        return None
    return f"«{excerpt(ref['homebrew'], NAMED)}» — не id закляття homebrew (hb-…)"


def _class_problems(value: Any) -> list[Problem]:
    """A subclass's class: a dnd class by its key (`fighter`) or one of the author's classes (`homebrew/class/hb-…`).
    A blank one is already `Заповніть`."""
    if blank(value) or (isinstance(value, str) and (dnd_class(value) or HOMEBREW_CLASS.fullmatch(value))):
        return []
    message = f"Класу «{excerpt(value, NAMED)}» немає в книзі гравця: вкажіть його ключ (fighter) або ваш клас"
    return [Problem("data.class", message)]


def _species_parent_problems(value: Any) -> list[Problem]:
    """A subspecies' parent: a dnd species by its key (`halfling`) or one of the homebrew species
    (`homebrew/species/hb-…`). None for a species that is no subspecies."""
    if blank(value) or (isinstance(value, str) and (dnd_species(value) or HOMEBREW_SPECIES.fullmatch(value))):
        return []
    message = f"Виду «{excerpt(value, NAMED)}» немає в книзі гравця: вкажіть його ключ (halfling) або ваш вид"
    return [Problem("data.subrace_of", message)]


def blank(value: Any) -> bool:
    """Nothing said: null, an empty or whitespace string, an empty list. `0` is a value (a cantrip, no speed)."""
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    return isinstance(value, list | tuple | dict) and not value
