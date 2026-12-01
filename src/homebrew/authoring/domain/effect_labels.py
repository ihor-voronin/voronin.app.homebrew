"""Ukrainian labels of the keys the effects contract names (`contract/effects.schema.json` → `$defs`), for the
editor's pickers. The keys come from the pinned schema (`FormatContract.effect_keys`), so a re-pin changes the lists.
The labels are exactly what dnd shows: its screens' labels and item names (`dnd_reference.json` → `labels`, written by
`tools/dnd_pin.py`); only a key dnd has no label for (conditions, senses, movements, note places, the targets) takes
`effect_labels.uk.json`, the glossary's words. A key with no label at all is shown by its key; `unlabelled` lists them
for the test that keeps the labels whole."""

import functools
import json
import re
from collections.abc import Callable, Mapping, Sequence
from importlib import resources

from homebrew.authoring.domain.dnd_reference import dnd_labels

#: dnd's item slug of a key whose slug is not the key with dashes for spaces.
ITEM_SLUGS = {
    "light crossbow": "crossbow-light",
    "hand crossbow": "crossbow-hand",
    "heavy crossbow": "crossbow-heavy",
    "arrow": "arrows-20",
    "bolt": "crossbow-bolts-20",
    "sling bullet": "sling-bullets-20",
    "blowgun needle": "blowgun-needles-50",
}
_PACK_SIZE = re.compile(r"\s*\(\d+\)$")
TARGET_LISTS = ("bonus_targets", "advantage_targets")

Lookup = Callable[[str], str | None]


@functools.cache
def _hand() -> dict:
    return json.loads(resources.files(__package__).joinpath("effect_labels.uk.json").read_text(encoding="utf-8"))


def _item(key: str) -> str | None:
    """dnd's name of the item (`Стріли (20)` → `Стріли`: the key is one piece, not the pack)."""
    name = dnd_labels("items").get(ITEM_SLUGS.get(key, key.replace(" ", "-")))
    return _PACK_SIZE.sub("", name) if name else None


def _dnd(section: str) -> Lookup:
    return lambda key: dnd_labels(section).get(key)


def _hand_table(section: str) -> Lookup:
    return _hand()[section].get


def _first(*lookups: Lookup) -> Lookup:
    return lambda key: next((found for lookup in lookups if (found := lookup(key))), None)


def target_label(key: str) -> str | None:
    """A bonus/advantage target: `saving_throws:str` → «Рятівні кидки: Сила», `skill:stealth` → «Навичка: …»."""
    hand = _hand()
    if key in hand["targets"]:
        return hand["targets"][key]
    head, _, tail = key.partition(":")
    if head in ("saving_throws", "ability_checks") and tail in dnd_labels("abilities"):
        return f"{hand['targets'][head]}: {dnd_labels('abilities')[tail]}"
    if head in hand["target_prefixes"] and tail in dnd_labels("skills"):
        return f"{hand['target_prefixes'][head]}: {dnd_labels('skills')[tail]}"
    return None


#: Each list of the response with where its keys' labels come from, first found wins.
SIMPLE: dict[str, Lookup] = {
    "abilities": _dnd("abilities"),
    "skills": _dnd("skills"),
    "damage_types": _dnd("damage_types"),
    "conditions": _hand_table("conditions"),
    "senses": _hand_table("senses"),
    "movements": _hand_table("movements"),
    "armor": _dnd("proficiency"),
    "weapons": _first(_dnd("proficiency"), _item),
    "tools": _dnd("tools"),
    "languages": _dnd("languages"),
    "note_places": _hand_table("note_places"),
}
ITEM_BASE: dict[str, Lookup] = {"armor": _item, "shield": _item, "weapon": _item, "ammunition": _item}
TARGETS: dict[str, Lookup] = dict.fromkeys(TARGET_LISTS, target_label)


def _rows(lookup: Lookup, keys: Sequence[str]) -> list[dict]:
    return [{"key": key, "label": lookup(key) or key} for key in keys]


def reference_keys(keys: Mapping) -> dict:
    """`{list: [{key, label}]}` of the contract's `keys` (`FormatContract.effect_keys`), `item_base` by kind."""
    found: dict = {name: _rows(lookup, keys[name]) for name, lookup in SIMPLE.items()}
    found["item_base"] = {kind: _rows(lookup, keys["item_base"][kind]) for kind, lookup in ITEM_BASE.items()}
    found.update({name: _rows(lookup, keys[name]) for name, lookup in TARGETS.items()})
    return found


def unlabelled(keys: Mapping) -> list[str]:
    """`list:key` of every key of `keys` nothing has a label for."""
    missing = [f"{name}:{key}" for name, lookup in SIMPLE.items() for key in keys[name] if lookup(key) is None]
    missing += [
        f"item_base.{kind}:{key}"
        for kind, lookup in ITEM_BASE.items()
        for key in keys["item_base"][kind]
        if lookup(key) is None
    ]
    missing += [f"{name}:{key}" for name, lookup in TARGETS.items() for key in keys[name] if lookup(key) is None]
    return missing
