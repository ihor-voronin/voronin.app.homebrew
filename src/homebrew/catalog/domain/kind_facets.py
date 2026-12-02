"""The catalog's facets of a record's kind (spec 2026-12-02-granted-effects §5.1; plan 2026-12-02-catalog-facets,
Tasks 1 and 2): what authoring picks out of the latest version's `data` in SQL for every public entry
(`PublicEntry.facets`), made into the keys the filters match (`facets @>`) and the result line reads. Every reconcile
batch writes them, so a key added here reaches every row on the next reconcile, with no `READ_REVISION` bump.

The keys, by kind (absent when the record has no usable value: such a row matches no filter on it):
  - spell: `level`, `school` (lower case), `classes` (whose lists, lower case, sorted), `ritual`, `concentration`
    (bools: a record without one is neither), `cast` (`cast_of` its casting time, decision D4: always one of `CASTS`);
  - item: `rarity`, `type` (`data.item_type`), lower case;
  - species: `subrace` (`base` | `sub`, from `subrace_of`), `size` (lower case), `speed` (feet, a whole number);
    `subrace_of` and the builder's `format` as authoring picks them;
  - subclass: `class` (dnd's key or `homebrew/class/<id>`, lower case) and `format`;
  - feat: `prerequisite` (a bool: whether it has one, as authoring picks it);
  - optionalfeature: `feature_type` (a list, lower case).

A background's `skills`, a feat's `abilities` and a species' `darkvision` are read from the whole version
(`effect_facets`); their filters are listed here with the kind's own (`KIND_FILTERS`).

Besides, any row has a game system (`system_of`: a user's entry counts as the 2014 rules, homebrew's editor writes
dnd's 2014 format) and a source (`source_of`: the open materials, or the players), from the row's own columns.
Pure: plain values in, plain values out."""

import re
from collections.abc import Mapping
from typing import Any

from homebrew.catalog.domain.effect_facets import COMMON_FILTERS, FILTERS
from homebrew.shared.system_authors import OPEN_MATERIALS_SUB

#: The schools of magic (the card's `facts.SCHOOLS` keys).
SCHOOLS = (
    "abjuration",
    "conjuration",
    "divination",
    "enchantment",
    "evocation",
    "illusion",
    "necromancy",
    "transmutation",
)
#: dnd's classes (`contract/dnd-reference.json` → `classes`): a spell's lists, a subclass's class.
CLASSES = (
    "artificer",
    "barbarian",
    "bard",
    "cleric",
    "druid",
    "fighter",
    "monk",
    "paladin",
    "ranger",
    "rogue",
    "sorcerer",
    "warlock",
    "wizard",
)
#: A homebrew class a subclass belongs to: its compendium id.
HOMEBREW_CLASS = re.compile(r"homebrew/class/hb-[a-z2-7]{10}")
#: An item's types (the card's `facts.ITEM_TYPES` keys; Open5e's are the first eleven).
ITEM_TYPES = (
    "weapon",
    "armor",
    "shield",
    "potion",
    "ring",
    "rod",
    "scroll",
    "staff",
    "wand",
    "wondrous item",
    "adventuring gear",
    "tool",
    "ammunition",
)
#: dnd's sizes and the largest walking speed (`contract/mechanics-format.json` → `rules`).
SIZES = ("tiny", "small", "medium", "large", "huge", "gargantuan")
SPEED_MAX = 120
SUBRACES = ("base", "sub")
#: The kinds of optional class features (the editor's suggestions).
FEATURE_TYPES = (
    "eldritch invocation",
    "fighting style",
    "maneuver",
    "metamagic",
    "infusion",
    "rune",
    "pact boon",
    "elemental discipline",
)
#: Open5e's game systems; a user's entry counts as `USER_SYSTEM` (decision D1).
SYSTEMS = ("5e-2014", "a5e", "5e-2024")
USER_SYSTEM = "5e-2014"
#: The open materials (imported from Open5e by the system author) or the players' own entries (decision D2).
SOURCES = ("open", "players")
#: A spell's casting time (decision D4): an action, a bonus action, a reaction, minutes or hours, anything else.
CASTS = ("action", "bonus", "reaction", "longer", "other")
#: D4's prefixes of the Ukrainian `casting_time` (lower case, single-spaced), in order; none of them: `other`.
CAST_PREFIXES = (
    (re.compile(r"1 дія(?!\w)"), "action"),
    (re.compile(r"1 бонусна дія(?!\w)"), "bonus"),
    (re.compile(r"1 реакція(?!\w)"), "reaction"),
    (re.compile(r"\d+ (?:хвилин[аиу]?|годин[аиу]?)(?!\w)"), "longer"),
)

#: The filters every kind takes, and without a kind too (`author`: an author's public handle, `authors`).
ANY_FILTERS = ("source", "system", "author")
#: The filters of a kind's own facets (`?<name>=`). `class` is a spell's lists and a subclass's class; `skill`,
#: `ability` and `darkvision` match the facets a read writes (`effect_facets`: `skills`, `abilities`, `darkvision`).
KIND_FILTERS: dict[str, tuple[str, ...]] = {
    "spell": ("school", "class", "ritual", "concentration", "cast"),
    "item": ("type",),
    "subclass": ("class",),
    "species": ("subrace", "size", "speed", "darkvision"),
    "feat": ("prerequisite", "ability"),
    "optionalfeature": ("feature_type",),
    "background": ("skill",),
}


def filters_of(kind: str | None) -> tuple[str, ...]:
    """Every filter a search of `kind` takes: the effect filters (`effect_facets.FILTERS`; without a kind the common
    ones), the kind's own and `ANY_FILTERS`."""
    if not kind:
        return (*COMMON_FILTERS, *ANY_FILTERS)
    return (*FILTERS.get(kind, ()), *KIND_FILTERS.get(kind, ()), *ANY_FILTERS)


def kind_facets(category: str, picked: Mapping[str, Any]) -> dict[str, Any]:
    """The catalog's facets of a record of `category` from what authoring picked (`PublicEntry.facets`)."""
    facets: dict[str, Any] = {}
    if category == "spell":
        facets |= _kept(picked, "level")
        facets |= _word(picked, "school")
        facets |= _words(picked, "classes")
        facets["ritual"] = picked.get("ritual") is True
        facets["concentration"] = picked.get("concentration") is True
        facets["cast"] = cast_of(picked.get("casting_time"))
    elif category == "item":
        facets |= _word(picked, "rarity") | _word(picked, "type")
    elif category == "species":
        parent = _text(picked.get("subrace_of"))
        facets |= ({"subrace_of": picked["subrace_of"]} if parent else {}) | _kept(picked, "format")
        facets["subrace"] = "sub" if parent else "base"
        facets |= _word(picked, "size") | _whole(picked, "speed")
    elif category == "subclass":
        facets |= _word(picked, "class") | _kept(picked, "format")
    elif category == "feat":
        facets["prerequisite"] = picked.get("prerequisite") is True
    elif category == "optionalfeature":
        facets |= _words(picked, "feature_type")
    return facets


def cast_of(casting_time: object) -> str:
    """A spell's cast (decision D4) from its Ukrainian casting time, by prefix: «1 дія», «1 бонусна дія», «1 реакція»
    (with what triggers it), a number of minutes or hours; `other` for anything else, none included."""
    text = _text(casting_time).lower()
    return next((cast for prefix, cast in CAST_PREFIXES if prefix.match(text)), "other")


def system_of(game_system: str | None) -> str:
    """A row's game system: an open material's own, a user's entry `USER_SYSTEM`."""
    return game_system if game_system is not None else USER_SYSTEM


def source_of(author_sub: str, game_system: str | None) -> str:
    """`open` for what the import brought (its system author, or a game system only an import sets), else
    `players`."""
    return "open" if author_sub == OPEN_MATERIALS_SUB or game_system is not None else "players"


def _text(value: object) -> str:
    """A string's words, single-spaced; `""` for a blank string or any other value."""
    return " ".join(value.split()) if isinstance(value, str) else ""


def _kept(picked: Mapping[str, Any], *keys: str) -> dict[str, Any]:
    return {key: picked[key] for key in keys if picked.get(key) is not None}


def _word(picked: Mapping[str, Any], key: str) -> dict[str, str]:
    word = _text(picked.get(key)).lower()
    return {key: word} if word else {}


def _words(picked: Mapping[str, Any], key: str) -> dict[str, list[str]]:
    """A list of words (one word counts as a list of it), lower case, unique and sorted; none when it has none."""
    found = picked.get(key)
    items = [found] if isinstance(found, str) else found if isinstance(found, list) else []
    words = sorted({word for item in items if (word := _text(item).lower())})
    return {key: words} if words else {}


def _whole(picked: Mapping[str, Any], key: str) -> dict[str, int]:
    value = picked.get(key)
    return {key: value} if isinstance(value, int) and not isinstance(value, bool) else {}
