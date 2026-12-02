"""dnd-sheet's own content, pinned (`dnd_reference.json`, written by `tools/dnd_pin.py`): species mechanics, the
shown names of species, subclasses, feats, items and backgrounds, spells and class keys. Wave-2 imports merge
subspecies with dnd's parent species, refuse names dnd already shows, and check spell and parent-class references
against it."""

import copy
import functools
import json
import re
from importlib import resources

_APOSTROPHES = str.maketrans({"’": "'", "ʼ": "'", "‘": "'", "`": "'"})
_SPACES = re.compile(r" +")
SHOWN_CATEGORIES = ("species", "subclass", "background")


def normalise_name(name: str) -> str:
    """Casefolded, apostrophe variants as `'`, runs of spaces as one."""
    return _SPACES.sub(" ", name.translate(_APOSTROPHES).casefold())


def dnd_species(key: str) -> dict | None:
    """dnd's origin-mechanics record of the species (or subspecies) with this key, or None."""
    found = _reference()["species"].get(key)
    return copy.deepcopy(found) if found is not None else None


def dnd_species_keys() -> list[str]:
    """The keys of dnd's species (`dnd_species`), in the pinned order."""
    return list(_reference()["species"])


def dnd_shown_names(category: str) -> frozenset[str]:
    """The normalised names dnd shows for `species` (subspecies included), `subclass` or `background`: `name_uk`,
    else `name_en`."""
    if category not in SHOWN_CATEGORIES:
        raise ValueError(f"unknown category {category!r}: expected one of {', '.join(SHOWN_CATEGORIES)}")
    return frozenset(normalise_name(uk or en) for uk, en in _reference()["names"][category])


#: The categories whose Ukrainian names an Open5e translation must not share with dnd's (`name-clash`): two entries
#: of one category under one name read as one on the sheet.
CLASH_CATEGORIES = (*SHOWN_CATEGORIES, "spell", "item", "feat")


def dnd_clash_names(category: str) -> dict[str, frozenset[str]]:
    """The normalised names dnd shows for a `CLASH_CATEGORIES` category (`name_uk`, else `name_en`), each with the
    normalised English names of dnd's entries that show it: a record of the same English name is dnd's own entry
    under dnd's name, no clash."""
    if category not in CLASH_CATEGORIES:
        raise ValueError(f"unknown category {category!r}: expected one of {', '.join(CLASH_CATEGORIES)}")
    pairs = _reference()["spells"] if category == "spell" else _reference()["names"][category]
    found: dict[str, set[str]] = {}
    for uk, en in pairs:
        found.setdefault(normalise_name(uk or en), set()).add(normalise_name(en))
    return {name: frozenset(english) for name, english in found.items()}


def dnd_names(category: str) -> list[tuple[str | None, str]]:
    """dnd's `(name_uk, name_en)` pairs of `species` (subspecies included), `subclass` or `background`, as pinned:
    the English names the import mapper and the public-name rule compare with."""
    if category not in SHOWN_CATEGORIES:
        raise ValueError(f"unknown category {category!r}: expected one of {', '.join(SHOWN_CATEGORIES)}")
    return [(uk, en) for uk, en in _reference()["names"][category]]


def dnd_spell(name_en: str) -> bool:
    return name_en in _spell_names()


def dnd_spells() -> list[tuple[str | None, str]]:
    return [(uk, en) for uk, en in _reference()["spells"]]


def dnd_labels(section: str) -> dict[str, str]:
    """The Ukrainian labels dnd's editor shows (`labels` of the pin): `abilities`, `skills`, `languages`,
    `proficiency` (armor trainings, simple/martial), `tools`, `damage_types` by key, `items` by the slug of the
    item's id (`longsword`, `crossbow-light`, `arrows-20`)."""
    return _reference()["labels"][section]


def dnd_class(key: str) -> bool:
    return key in _reference()["classes"]


@functools.cache
def _reference() -> dict:
    text = resources.files(__package__).joinpath("dnd_reference.json").read_text(encoding="utf-8")
    return json.loads(text)


@functools.cache
def _spell_names() -> frozenset[str]:
    return frozenset(en for _, en in _reference()["spells"])
