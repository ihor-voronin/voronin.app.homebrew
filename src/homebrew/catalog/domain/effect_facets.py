"""The effect facets of a catalog row (spec 2026-12-02-granted-effects §5.1, §5.3, §5.5; owner decision 6: tags only
automatic). Made when a row's latest version is read whole (one entry: `PublicEntrySource.entry`), from the grants
`record_effects` lists and a few `data` keys; the reconcile's batches never have them (they load no bodies), so a row
keeps them for its version (see `CatalogStore.upsert`).

Kept in `facets` with the category's own keys (spell `level`, item `rarity`…), for the filters (`facets @>`) and the
result row's chips:
  - `coverage`: `full` | `partial` | `none` («лише текст»: nothing the sheet applies) — every kind in `EFFECT_KINDS`;
    a class, subclass or species is `full` only when every feature with text has a full block;
  - `effects`: the grant types, sorted; `tags`: `TAGS`, sorted; `spells`: the spells it names (a book spell's English
    name lowercased, a homebrew spell's id);
  - an item's `attunement`, `charges` (bools), `magic_bonus` (1–3, when it has one), `base` (`BASE_KINDS`) and
    `base_key` (dnd's key, display only);
  - `gives`: what the result row shows (`{"grants": [≤ MAX_CHIPS short grants], "more": n, "charges"?: {max, on}}`),
    when the sheet applies anything;
  - a background's `skills` (decision D5: its mechanics' fixed `skill_proficiencies` and every skill a skill
    proficiency names, in `keys` or a `choose.from` list), a feat's `abilities` (D6: an `ability` grant's `ability`
    and `choose.from`, «any» is all six) and a species' `darkvision` (D7: `mechanics.darkvision > 0` or a darkvision
    `sense` grant) — sorted lists of `SKILLS` and `ABILITIES` keys, a bool (plan 2026-12-02-catalog-facets, Task 2).
Pure: plain dicts in, plain dicts out."""

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

#: The kinds that can grant anything (spells never do: decision 2).
EFFECT_KINDS = ("item", "feat", "optionalfeature", "background", "class", "subclass", "species")
#: The kinds whose effects are their features' (`data.homebrew.features[].effects`).
FEATURE_KINDS = ("class", "subclass", "species")
#: dnd's grant types (`effects.schema.json` → `grant`).
GRANT_TYPES = (
    "ability",
    "armor_class",
    "speed",
    "sense",
    "proficiency",
    "defense",
    "bonus",
    "advantage",
    "spell",
    "spell_list",
    "action",
    "feature",
    "note",
)
COVERAGES = ("full", "partial", "none")
#: `data.item_base.kind`.
BASE_KINDS = ("armor", "shield", "weapon", "ammunition", "other")
MAGIC_BONUSES = (1, 2, 3)
#: dnd's skills and abilities (`contract/mechanics-format.json` → `rules`): its 18 skills and culture, engineering.
SKILLS = (
    "athletics",
    "acrobatics",
    "sleight_of_hand",
    "stealth",
    "arcana",
    "history",
    "investigation",
    "nature",
    "religion",
    "culture",
    "engineering",
    "animal_handling",
    "insight",
    "medicine",
    "perception",
    "survival",
    "deception",
    "intimidation",
    "performance",
    "persuasion",
)
ABILITIES = ("str", "dex", "con", "int", "wis", "cha")
#: The automatic tags: «рух», «чуття», «заряди», «закляття», «захист», «витратний». No «прокляття»: no record says
#: it in data (only in prose).
TAGS = ("movement", "senses", "charges", "spells", "protection", "consumable")
#: Item types used up when used (`data.item_type`): «витратний» even without charges.
CONSUMABLE_TYPES = ("potion", "scroll", "ammunition")

#: The filters (`?<name>=`) every effect kind takes, and an item's besides; a kind not in `FILTERS` (a spell) takes
#: none, and without a kind only `COMMON_FILTERS` (a spell's row has none of these facets, so it never matches).
COMMON_FILTERS = ("effect", "coverage", "tag", "spell")
ITEM_FILTERS = ("attunement", "magic_bonus", "charges", "base")
FILTERS: dict[str, tuple[str, ...]] = {
    kind: (*COMMON_FILTERS, *ITEM_FILTERS) if kind == "item" else COMMON_FILTERS for kind in EFFECT_KINDS
}

#: Every key `effect_facets` writes: what a row keeps of its read for the same version when a batch (the category's
#: own keys only) is written over it (`CatalogStore.upsert`).
READ_KEYS = (
    "coverage",
    "effects",
    "tags",
    "spells",
    "attunement",
    "charges",
    "magic_bonus",
    "base",
    "base_key",
    "gives",
    "skills",
    "abilities",
    "darkvision",
)

#: How many grants the result row shows («+N» for the rest).
MAX_CHIPS = 4
#: The keys of a grant a chip reads (the rest, texts and dice included, stays on the card).
CHIP_KEYS = (
    "type",
    "ability",
    "mode",
    "value",
    "add",
    "movement",
    "sense",
    "range",
    "category",
    "keys",
    "degree",
    "damage",
    "conditions",
    "target",
    "on",
    "disadvantage",
    "spell",
    "class",
    "name",
)
#: A chip's lists and names are cut to this.
CHIP_LIST = 3
CHIP_NAME = 60


def effect_facets(
    category: str,
    item_type: object,
    data: Mapping,
    grants: Sequence[Mapping],
    mechanics: Mapping | None = None,
) -> dict[str, Any]:
    """The effect facets of a record: `data` is its `data` (the `effects_slice` keys suffice), `grants` what
    `record_effects` gives for it, `item_type` an item's `data.item_type`, `mechanics` its mechanics record's keys
    (the slice's `mechanics`: a background's `skill_proficiencies`, a species' `darkvision`). Nothing for a kind
    outside `EFFECT_KINDS`."""
    if category not in EFFECT_KINDS:
        return {}
    shown = [found["grant"] for found in grants if isinstance(found.get("grant"), Mapping)]
    types = sorted({grant.get("type") for grant in shown} & set(GRANT_TYPES))
    blocks = list(_blocks(data))
    charges = next((block["charges"] for block in blocks if isinstance(block.get("charges"), Mapping)), None)
    is_item = category == "item"
    base = _base(data) if is_item else None
    magic_bonus = data.get("magic_bonus") if is_item else None
    if magic_bonus not in MAGIC_BONUSES or isinstance(magic_bonus, bool):
        magic_bonus = None

    applies = bool(types) or charges is not None or (base is not None and base[0] != "other")
    partial = any(block.get("coverage") != "full" for block in blocks) or _text_left(category, data)
    facets: dict[str, Any] = {
        "coverage": ("partial" if partial else "full") if applies else "none",
        "effects": types,
        "tags": _tags(types, charges, base, item_type if is_item else None),
        "spells": sorted(set(_spells(shown))),
    }
    if is_item:
        facets |= {"attunement": data.get("attunement") is True, "charges": charges is not None}
        if magic_bonus is not None:
            facets["magic_bonus"] = magic_bonus
        if base is not None:
            facets["base"] = base[0]
            if base[1]:
                facets["base_key"] = base[1]
    if applies:
        chips = [_chip(grant) for grant in shown if grant.get("type") in GRANT_TYPES and grant.get("type") != "note"]
        gives: dict[str, Any] = {"grants": chips[:MAX_CHIPS], "more": max(0, len(chips) - MAX_CHIPS)}
        if charges is not None:
            recharge = charges.get("recharge")
            gives["charges"] = {
                "max": charges.get("max"),
                "on": recharge.get("on") if isinstance(recharge, Mapping) else None,
            }
        facets["gives"] = gives
    mechanics = mechanics or {}
    if category == "background":
        facets["skills"] = _skills(mechanics.get("skill_proficiencies"), shown)
    elif category == "feat":
        facets["abilities"] = _abilities(shown)
    elif category == "species":
        facets["darkvision"] = _darkvision(mechanics.get("darkvision"), shown)
    return facets


def _darkvision(feet: object, grants: Iterable[Mapping]) -> bool:
    """D7: the mechanics' darkvision is more than 0 feet, or a `sense` grant gives darkvision."""
    if isinstance(feet, int) and not isinstance(feet, bool) and feet > 0:
        return True
    return any(grant.get("type") == "sense" and grant.get("sense") == "darkvision" for grant in grants)


def _skills(fixed: object, grants: Iterable[Mapping]) -> list[str]:
    """D5: the fixed skills and every skill a skill proficiency names (`keys`, a `choose.from` list; «any» names
    none), `SKILLS` only, sorted."""
    named = list(fixed) if isinstance(fixed, list) else []
    for grant in grants:
        if grant.get("type") != "proficiency" or grant.get("category") != "skill":
            continue
        choose = grant.get("choose")
        for listed in (grant.get("keys"), choose.get("from") if isinstance(choose, Mapping) else None):
            named += listed if isinstance(listed, list) else []
    return sorted({skill for skill in named if isinstance(skill, str) and skill in SKILLS})


def _abilities(grants: Iterable[Mapping]) -> list[str]:
    """D6: every ability an `ability` grant raises or sets, or offers to choose («any»: all six), sorted."""
    named: list[object] = []
    for grant in grants:
        if grant.get("type") != "ability":
            continue
        named.append(grant.get("ability"))
        choose = grant.get("choose")
        options = choose.get("from") if isinstance(choose, Mapping) else None
        named += list(ABILITIES) if options == "any" else options if isinstance(options, list) else []
    return sorted({ability for ability in named if isinstance(ability, str) and ability in ABILITIES})


def _blocks(data: Mapping) -> Iterable[Mapping]:
    """The record's block and its features' blocks."""
    if isinstance(data.get("effects"), Mapping):
        yield data["effects"]
    homebrew = data.get("homebrew")
    features = homebrew.get("features") if isinstance(homebrew, Mapping) else None
    for feature in features if isinstance(features, list) else ():
        if isinstance(feature, Mapping) and isinstance(feature.get("effects"), Mapping):
            yield feature["effects"]


def _text_left(category: str, data: Mapping) -> bool:
    """A class, subclass or species with a feature whose text is not blank and that has no block: that text stays
    text, so the entry is «частково» (owner's ruling). `has_text` is the slice's (`effects_slice`); a whole record's
    `text` counts too."""
    if category not in FEATURE_KINDS:
        return False
    homebrew = data.get("homebrew")
    features = homebrew.get("features") if isinstance(homebrew, Mapping) else None
    for feature in features if isinstance(features, list) else ():
        if not isinstance(feature, Mapping) or isinstance(feature.get("effects"), Mapping):
            continue
        text = feature.get("text")
        if feature.get("has_text") is True or (isinstance(text, str) and text.strip()):
            return True
    return False


def _base(data: Mapping) -> tuple[str, str | None] | None:
    found = data.get("item_base")
    if not isinstance(found, Mapping) or found.get("kind") not in BASE_KINDS:
        return None
    key = found.get("key")
    return found["kind"], key if isinstance(key, str) and key.strip() else None


def _tags(
    types: Sequence[str], charges: Mapping | None, base: tuple[str, str | None] | None, item_type: object
) -> list[str]:
    recharge = charges.get("recharge") if charges is not None else None
    armored = base is not None and base[0] in {"armor", "shield"}
    found = {
        "movement": "speed" in types,
        "senses": "sense" in types,
        "charges": charges is not None,
        "spells": "spell" in types or "spell_list" in types,
        "protection": "armor_class" in types or "defense" in types or armored,
        "consumable": (isinstance(recharge, Mapping) and recharge.get("on") == "never")
        or (isinstance(item_type, str) and item_type.strip().lower() in CONSUMABLE_TYPES),
    }
    return [tag for tag in TAGS if found[tag]]


def spell_key(ref: object) -> str | None:
    """A spell reference as the `spell` filter names it: a book spell's English name lowercased, a homebrew spell's
    id."""
    if not isinstance(ref, Mapping):
        return None
    name, entry_id = ref.get("name_en"), ref.get("homebrew")
    if isinstance(name, str) and name.strip():
        return " ".join(name.split()).lower()
    if isinstance(entry_id, str) and entry_id.strip():
        return entry_id.strip()
    return None


def _spells(grants: Iterable[Mapping]) -> Iterable[str]:
    """Every spell a `spell` grant gives (or offers to choose from) and a `spell_list` adds."""
    for grant in grants:
        refs: list[object] = []
        if grant.get("type") == "spell":
            refs.append(grant.get("spell"))
            choose = grant.get("choose")
            options = choose.get("from") if isinstance(choose, Mapping) else None
            refs += options if isinstance(options, list) else []
        elif grant.get("type") == "spell_list" and isinstance(grant.get("by_level"), Mapping):
            for listed in grant["by_level"].values():
                refs += listed if isinstance(listed, list) else []
        for ref in refs:
            if (key := spell_key(ref)) is not None:
                yield key


def _chip(grant: Mapping) -> dict[str, Any]:
    """A grant cut down to what its chip says: no texts, short lists and names; `choose` as its count only, but a
    bonus's (dnd e78fb62) with its targets too, cut like a list: they stand for the bonus's `target`. A language
    grant's own language (`{"custom": {name_en, name_uk}}`, dnd 528a87b) stays in its list as the sheet names it,
    `{"custom": {"name_uk": …}}`."""
    chip: dict[str, Any] = {}
    for key in CHIP_KEYS:
        value = grant.get(key)
        if value is None:
            continue
        if isinstance(value, list):
            value = [found for item in value if (found := _chip_item(item)) is not None][:CHIP_LIST]
        elif isinstance(value, str):
            value = value[:CHIP_NAME]
        elif isinstance(value, Mapping):
            if key != "spell":
                continue  # an action's damage object: not on a chip
            value = {name: value[name] for name in ("name_en", "homebrew") if isinstance(value.get(name), str)}
        chip[key] = value
    choose = grant.get("choose")
    if isinstance(choose, Mapping):
        chip["choose"] = {"count": choose.get("count") if isinstance(choose.get("count"), int) else 1}
        targets = choose.get("from")
        if grant.get("type") == "bonus" and isinstance(targets, list):
            chip["choose"]["from"] = [target for target in targets if isinstance(target, str)][:CHIP_LIST]
    return chip


def _chip_item(item: object) -> str | dict | None:
    """A list item of a chip: a key, or an own language by its Ukrainian name (cut like a name); None for any other."""
    if isinstance(item, str):
        return item
    custom = item.get("custom") if isinstance(item, Mapping) else None
    name = custom.get("name_uk") if isinstance(custom, Mapping) else None
    if isinstance(name, str) and name.strip():
        return {"custom": {"name_uk": name.strip()[:CHIP_NAME]}}
    return None
