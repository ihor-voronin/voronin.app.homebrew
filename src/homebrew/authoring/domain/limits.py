"""How long what the author types may be before the entry is published: a name, a one-line value, a long text.

A draft is saved whatever its length (autosave never loses the author's text); publishing it is refused with one
problem per field over its limit (code `TOO_LONG`), at the field's path, so the editor shows it under that field
(and drops it once the author edits that field: the editor's counter says the rest). Characters are code points
(`len`), as the editor counts them (`[...text].length`). The effects (`data.effects`, `item_base`, `magic_bonus`, a
feature's `effects`) are left to the effects contract's own limits, `data.homebrew` is the builder's.

The sum of the limits is more than a draft may weigh (`MAX_DRAFT_BYTES` of the service, 256 KB): a draft that long
is refused on save with its own message, «Чернетка завелика».

Mirrored by `frontend/src/features/editor/limits.ts` (the editor's counters; `test_limits.py` compares the two):
change both together. The card renderer cuts what it draws to the same limits (`pillow_renderer.py`)."""

from homebrew.authoring.domain.contract import Problem
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.effects import DATA_KEYS as EFFECT_DATA_KEYS

#: `name_uk`, `name_en`, a feature's `name`.
MAX_NAME = 120
#: Every other string of `data` or `mechanics`: a top-level value, a string of a list, a string nested in an object
#: (a starting-equipment item's name, a multiclass proficiency).
MAX_SHORT = 300
#: `text_uk`, a feature's `text_uk` and the long texts of `data` (`LONG_TEXT_KEYS`).
MAX_TEXT = 20_000
#: The keys of `data` that hold a long text (the editor's multiline fields), not a one-line value.
LONG_TEXT_KEYS = ("at_higher_levels",)
#: What is not the author's typed text to count: the effects (the contract's) and the builder's own block.
SKIPPED_DATA_KEYS = (*EFFECT_DATA_KEYS, "homebrew")
#: The texts of a record's own languages (`build.OWN_LANGUAGES`, `build.LANGUAGE_PICKS`), by list and key: dnd's own
#: rule limits them (60 characters without the spaces at their ends), the contract checks it and the editor counts it
#: so, as with the effects. Not counted here, so the author is never told two numbers for one field.
CONTRACT_TEXTS = {"languages_custom": ("name_uk", "name_en"), "languages_custom_any": ("text_uk",)}

#: The code of a length problem: the editor drops it once the field it names is edited.
TOO_LONG = "too_long"
#: How much of an item a message quotes to say which one it is.
EXCERPT = 24


def too_long(length: int, limit: int) -> str:
    """«Не довше 120 символів: зараз 135, скоротіть на 15» (thousands with a no-break space: «20 000»)."""
    return f"Не довше {_number(limit)} символів: зараз {_number(length)}, скоротіть на {_number(length - limit)}"


def excerpt(value: object, limit: int = EXCERPT) -> str:
    """`value` as text of at most `limit` characters: its start and «…» when it is longer (a message quotes it)."""
    text = str(value)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def length_problems(draft: Draft) -> list[Problem]:
    """One problem per string of the draft over its limit, in the order of the form: the names, the text, `data`,
    `mechanics` (a value that only mirrors `data`'s under the same key, as a background's `feature`, is named once,
    under `data`; an own language's texts are left to their own rule, `CONTRACT_TEXTS`), then the features by their
    place in the draft. A string of a list is named by its place and start («Пункт 2 («…»): …»): the editor shows a
    list's problems under the whole list."""
    found = _checked("name_uk", draft.name_uk, MAX_NAME)
    found += _checked("name_en", draft.name_en, MAX_NAME)
    found += _checked("text_uk", draft.text_uk, MAX_TEXT)
    for key, value in draft.data.items():
        if key not in SKIPPED_DATA_KEYS:
            found += _values(f"data.{key}", value, MAX_TEXT if key in LONG_TEXT_KEYS else MAX_SHORT)
    for key, value in (draft.mechanics or {}).items():
        counted = (
            [_without(item, CONTRACT_TEXTS[key]) for item in value]
            if key in CONTRACT_TEXTS and isinstance(value, list)
            else value
        )
        if not (key in draft.data and draft.data[key] == value):
            found += _values(f"mechanics.{key}", counted, MAX_SHORT)
    for index, feature in enumerate(draft.features):
        found += _checked(f"features.{index}.name", feature.name, MAX_NAME)
        found += _checked(f"features.{index}.text_uk", feature.text_uk, MAX_TEXT)
    return found


def _without(item: object, keys: tuple[str, ...]) -> object:
    """An own language without the texts its own rule limits (`CONTRACT_TEXTS`): the rest of it is still counted."""
    return {key: value for key, value in item.items() if key not in keys} if isinstance(item, dict) else item


def _values(path: str, value: object, limit: int) -> list[Problem]:
    """A string; each string of a list (at `<path>.<index>`, named by its place); every string of an object, and of
    its lists and objects, at its own path. Anything else is not counted."""
    if isinstance(value, list):
        found = []
        for index, item in enumerate(value):
            if isinstance(item, str):
                found += _checked(f"{path}.{index}", item, limit, f"Пункт {index + 1} («{excerpt(item)}»)")
            else:
                found += _values(f"{path}.{index}", item, limit)
        return found
    if isinstance(value, dict):
        return [problem for key, item in value.items() for problem in _values(f"{path}.{key}", item, limit)]
    return _checked(path, value, limit)


def _checked(path: str, value: object, limit: int, which: str | None = None) -> list[Problem]:
    """The problem of `value` over `limit`; `which` names an item of a list before the message."""
    if not isinstance(value, str) or len(value) <= limit:
        return []
    message = too_long(len(value), limit)
    if which is not None:
        message = f"{which}: {message[0].lower()}{message[1:]}"
    return [Problem(path, message, TOO_LONG)]


def _number(n: int) -> str:
    return f"{n:,}".replace(",", "\u00a0")
