"""How long what the author types may be before the entry is published: a name, a one-line value, a long text.

A draft is saved whatever its length (autosave never loses the author's text); publishing it is refused with one
problem per field over its limit, at the field's path, so the editor shows it under that field. Characters are code
points (`len`), as the editor counts them (`[...text].length`). The effects (`data.effects`, `item_base`,
`magic_bonus`, a feature's `effects`) are left to the effects contract's own limits, `data.homebrew` is the
builder's.

Mirrored by `frontend/src/features/editor/limits.ts` (the editor's counters): change both together. The card
renderer cuts what it draws to the same limits (`pillow_renderer.py`)."""

from homebrew.authoring.domain.contract import Problem
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.effects import DATA_KEYS as EFFECT_DATA_KEYS

#: `name_uk`, `name_en`, a feature's `name`.
MAX_NAME = 120
#: Every one-line string of `data` or `mechanics`: a top-level value, or a string in a top-level list.
MAX_SHORT = 300
#: `text_uk`, a feature's `text_uk` and the long texts of `data` (`LONG_TEXT_KEYS`).
MAX_TEXT = 20_000
#: The keys of `data` that hold a long text (the editor's multiline fields), not a one-line value.
LONG_TEXT_KEYS = ("at_higher_levels",)
#: What is not the author's typed text to count: the effects (the contract's) and the builder's own block.
SKIPPED_DATA_KEYS = (*EFFECT_DATA_KEYS, "homebrew")


def too_long(length: int, limit: int) -> str:
    """«Не довше 120 символів: зараз 135, скоротіть на 15» (thousands with a no-break space: «20 000»)."""
    return f"Не довше {_number(limit)} символів: зараз {_number(length)}, скоротіть на {_number(length - limit)}"


def length_problems(draft: Draft) -> list[Problem]:
    """One problem per field of the draft over its limit, in the order of the form: the names, the text, `data`,
    `mechanics` (a value that only mirrors `data`'s under the same key, as a background's `feature`, is named once,
    under `data`), then the features by their place in the draft."""
    found = _checked("name_uk", draft.name_uk, MAX_NAME)
    found += _checked("name_en", draft.name_en, MAX_NAME)
    found += _checked("text_uk", draft.text_uk, MAX_TEXT)
    for key, value in draft.data.items():
        if key not in SKIPPED_DATA_KEYS:
            found += _values(f"data.{key}", value, MAX_TEXT if key in LONG_TEXT_KEYS else MAX_SHORT)
    for key, value in (draft.mechanics or {}).items():
        if not (key in draft.data and draft.data[key] == value):
            found += _values(f"mechanics.{key}", value, MAX_SHORT)
    for index, feature in enumerate(draft.features):
        found += _checked(f"features.{index}.name", feature.name, MAX_NAME)
        found += _checked(f"features.{index}.text_uk", feature.text_uk, MAX_TEXT)
    return found


def _values(path: str, value: object, limit: int) -> list[Problem]:
    """A string, or each string of a list (at `<path>.<index>`); any other value is not counted."""
    if isinstance(value, list):
        return [problem for index, item in enumerate(value) for problem in _checked(f"{path}.{index}", item, limit)]
    return _checked(path, value, limit)


def _checked(path: str, value: object, limit: int) -> list[Problem]:
    if isinstance(value, str) and len(value) > limit:
        return [Problem(path, too_long(len(value), limit))]
    return []


def _number(n: int) -> str:
    return f"{n:,}".replace(",", " ")
