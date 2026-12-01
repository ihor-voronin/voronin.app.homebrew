"""Ukrainian labels of the keys the effects contract names (`contract/effects.schema.json` → `$defs`), for the
editor's pickers. The keys come from the pinned schema (`FormatContract.effect_keys`), so a re-pin changes the lists;
the labels are `effect_labels.uk.json` (dnd-sheet's names: the glossary's where it has the term, a hand-written table
for the rest). A key with no label is shown by its key; `unlabelled` lists them for the test that keeps the table
whole."""

import functools
import json
from collections.abc import Mapping, Sequence
from importlib import resources

#: The lists of the response, each by the table section that labels its keys (`target_*` are composed).
SIMPLE = {
    "abilities": "abilities",
    "skills": "skills",
    "damage_types": "damage_types",
    "conditions": "conditions",
    "senses": "senses",
    "movements": "movements",
    "armor": "armor",
    "weapons": "weapons",
    "tools": "tools",
    "languages": "languages",
    "note_places": "note_places",
}
ITEM_BASE = {"armor": "item_armor", "shield": "item_shield", "weapon": "weapons", "ammunition": "item_ammunition"}
TARGET_LISTS = ("bonus_targets", "advantage_targets")


@functools.cache
def _labels() -> dict:
    return json.loads(resources.files(__package__).joinpath("effect_labels.uk.json").read_text(encoding="utf-8"))


def target_label(key: str) -> str | None:
    """A bonus/advantage target: `saving_throws:str` → «Рятівні кидки: Сила», `skill:stealth` → «Навичка: …»."""
    labels = _labels()
    if key in labels["targets"]:
        return labels["targets"][key]
    head, _, tail = key.partition(":")
    if head in ("saving_throws", "ability_checks") and tail in labels["abilities"]:
        return f"{labels['targets'][head]}: {labels['abilities'][tail]}"
    if head in labels["target_prefixes"] and tail in labels["skills"]:
        return f"{labels['target_prefixes'][head]}: {labels['skills'][tail]}"
    return None


def _label(section: str | None, key: str) -> str | None:
    return target_label(key) if section is None else _labels()[section].get(key)


def _rows(section: str | None, keys: Sequence[str]) -> list[dict]:
    return [{"key": key, "label": _label(section, key) or key} for key in keys]


def reference_keys(keys: Mapping) -> dict:
    """`{list: [{key, label}]}` of the contract's `keys` (`FormatContract.effect_keys`), `item_base` by kind."""
    found: dict = {name: _rows(section, keys[name]) for name, section in SIMPLE.items()}
    found["item_base"] = {kind: _rows(section, keys["item_base"][kind]) for kind, section in ITEM_BASE.items()}
    found.update({name: _rows(None, keys[name]) for name in TARGET_LISTS})
    return found


def unlabelled(keys: Mapping) -> list[str]:
    """`list:key` of every key of `keys` the table has no label for."""
    missing = [
        f"{name}:{key}" for name, section in SIMPLE.items() for key in keys[name] if _label(section, key) is None
    ]
    missing += [
        f"item_base.{kind}:{key}"
        for kind, section in ITEM_BASE.items()
        for key in keys["item_base"][kind]
        if _label(section, key) is None
    ]
    missing += [f"{name}:{key}" for name in TARGET_LISTS for key in keys[name] if target_label(key) is None]
    return missing
