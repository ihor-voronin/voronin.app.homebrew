"""R19, homebrew's own minimum: what an entry must say before it can be published.

dnd-sheet's contract allows `null` for an unknown value; a card or a character cannot be made of nothing, so
the fields below must be filled. A feat or an optional feature needs only its name and text (checked by the
contract). Pure rules over the draft; the format's own checks stay in `FormatContract`."""

from typing import Any

from homebrew.authoring.domain.contract import Problem
from homebrew.authoring.domain.draft import Draft

#: Per category: (where the field lives in the draft, key, the author's name for it), in the order listed.
REQUIRED_FIELDS: dict[str, tuple[tuple[str, str, str], ...]] = {
    "spell": (("data", "level", "Рівень"), ("data", "school", "Школа")),
    "item": (("data", "item_type", "Тип предмета"),),
    "class": (("mechanics", "hit_die", "Кістка хітів"), ("mechanics", "saving_throws", "Рятівні кидки")),
    "species": (("data", "size", "Розмір"), ("data", "speed", "Швидкість")),
    "background": (("data", "feature", "Особливість"),),
    "subclass": (("data", "class", "Клас"), ("data", "level", "Рівень")),
    "feat": (),
    "optionalfeature": (),
}


def completeness_problems(category: str, draft: Draft) -> list[Problem]:
    """`Заповніть поле «…»` for every required field of the category that is missing, null or blank."""
    found = []
    for part, key, label in REQUIRED_FIELDS.get(category, ()):
        source = getattr(draft, part) or {}
        if _blank(source.get(key)):
            found.append(Problem(f"{part}.{key}", f"Заповніть поле «{label}»"))
    return found


def _blank(value: Any) -> bool:
    """Nothing said: null, an empty or whitespace string, an empty list. `0` is a value (a cantrip, no speed)."""
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    return isinstance(value, list | tuple | dict) and not value
