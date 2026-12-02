"""What an entry grants a character (`effects`), in dnd's language: `contract/effects.schema.json` says the shape,
`compendium-format.json` → `effects` the rules the schema can't say.

An item, feat, optional feature, background or species has its block in `data.effects` (a species' for traits written
as text with no feature list, as in open materials: dnd 42ce73b); a class, subclass or species feature has its own
(`features[].effects` of the draft, `data.homebrew.features[].effects` of the record). An item also has
`data.item_base` and `data.magic_bonus`. All of them are optional: an entry without them is «лише текст» and builds
as before.

The value objects keep what the author wrote, whatever it is (the contract's schema names what is wrong, with its
path); they only put the keys in the contract's order, so the same effects always build the same record, however a
draft was stored (PostgreSQL's jsonb reorders keys). `effects_problems` are the rules over the whole entry that the
schema can't say, as dnd's `compendium/domain/effects.py` `rule_problems` says them, plus what an effect needs to be
applied at all (homebrew's own, like `completeness`). Pure: no schema here, that is `FormatContract`'s."""

import copy
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from homebrew.authoring.domain.contract import Problem
from homebrew.authoring.domain.dnd_reference import dnd_spell

#: The problem code of everything `effects_problems` finds.
EFFECT_INVALID = "effect_invalid"
#: Where a record has `data.effects`; the feature categories have effects in their features.
RECORD_CATEGORIES = ("item", "feat", "optionalfeature", "background", "species")
FEATURE_CATEGORIES = ("class", "subclass", "species")
#: The `data` keys of an item only (`compendium-format.json` → `effects.where`).
ITEM_KEYS = ("item_base", "magic_bonus")
#: The effects keys of `data`, in the order a record has them after the category's own keys.
DATA_KEYS = ("item_base", "magic_bonus", "effects")
#: When an item's effects apply: each one narrower than the one before.
ACTIVE_ORDER = {"carried": 0, "equipped": 1, "attuned": 2}
#: The item bases a magic bonus may be on (`compendium-format.json` → `effects.rules`; ammunition since dnd 8f15413:
#: +1 arrows add to the attack and damage of the weapon that shoots them).
MAGIC_BASES = ("armor", "shield", "weapon", "ammunition")

#: Key orders, as dnd's schema lists the properties (`effects.schema.json` → `$defs`).
ENVELOPE_KEYS = ("format", "active", "charges", "grants", "coverage")
CHARGES_KEYS = ("max", "recharge", "on_empty")
RECHARGE_KEYS = ("on", "amount")
ITEM_BASE_KEYS = ("kind", "key")
#: Every grant starts with these and ends with `choose` (where a player picks), the type's own keys between.
COMMON_KEYS = ("id", "type", "level", "level_max", "active")
CHOOSE_KEYS = ("count", "from")
#: The type's own keys in the schema's property order, except `choose`: the schema lists it before the key it
#: replaces (`choose, ability, mode…`), but dnd's fixtures (`effects-library.json`, the binding example) write it last,
#: and the fixtures' order wins.
GRANT_KEYS: dict[str, tuple[str, ...]] = {
    "ability": ("ability", "mode", "value", "cap"),
    "armor_class": ("mode", "value", "add", "max_dex", "when"),
    "speed": ("movement", "mode", "value"),
    "sense": ("sense", "range", "mode"),
    "proficiency": ("category", "keys", "degree"),
    "defense": ("mode", "damage", "conditions"),
    "bonus": ("target", "value"),
    "advantage": ("on", "against", "disadvantage"),
    "spell": ("spell", "cast_level", "cost", "uses", "per", "dc", "attack", "always_prepared", "consumes_slot"),
    "spell_list": ("class", "by_level"),
    "action": ("name", "text", "activation", "uses", "per", "cost", "attack", "save", "damage", "range"),
    "feature": ("name", "text", "uses", "per"),
    "note": ("place", "text"),
}
#: The keys of a grant's own objects.
NESTED_KEYS: dict[str, tuple[str, ...]] = {
    "cost": ("charges",),
    "attack": ("ability", "bonus"),
    "save": ("ability", "dc"),
    "damage": ("dice", "type", "add"),
    "spell": ("name_en", "homebrew"),
}
SPELL_REF_KEYS = ("name_en", "homebrew")


def _ordered(value: Any, keys: Sequence[str]) -> Any:
    """A copy of `value` with the `keys` first, in that order, then any others as they were; anything but an object
    as it is."""
    if not isinstance(value, dict):
        return copy.deepcopy(value)
    return {
        **{key: copy.deepcopy(value[key]) for key in keys if key in value},
        **{key: copy.deepcopy(item) for key, item in value.items() if key not in keys},
    }


def _spell_ref(value: Any) -> Any:
    return _ordered(value, SPELL_REF_KEYS)


def _by_level(value: Any) -> Any:
    """`spell_list.by_level`: the levels from the lowest (as dnd writes `subclass_spells`), each list's refs in
    order."""
    if not isinstance(value, dict):
        return copy.deepcopy(value)
    levels = sorted(value, key=_level_order)
    return {
        level: [_spell_ref(ref) for ref in value[level]] if isinstance(value[level], list) else value[level]
        for level in levels
    }


def _level_order(level: Any) -> tuple[bool, int, str]:
    """Numeric levels from the lowest, anything else after them (for the schema to name)."""
    text = str(level)
    return (not text.isdecimal(), int(text) if text.isdecimal() else 0, text)


def _choose(value: Any) -> Any:
    choose = _ordered(value, CHOOSE_KEYS)
    if isinstance(choose, dict) and isinstance(choose.get("from"), list):
        choose["from"] = [_spell_ref(item) for item in choose["from"]]
    return choose


@dataclass(frozen=True)
class Grant:
    """One effect of a block (`grants[]`), its keys in the contract's order: `COMMON_KEYS`, the type's own
    (`GRANT_KEYS`), `choose`, then whatever else the author wrote (for the schema to refuse)."""

    fields: dict = field(hash=False)

    @classmethod
    def from_json(cls, obj: dict) -> "Grant":
        kind = obj.get("type")
        own = GRANT_KEYS.get(kind, ()) if isinstance(kind, str) else ()
        fields = _ordered(obj, (*COMMON_KEYS, *own, "choose"))
        for key, keys in NESTED_KEYS.items():
            if key in fields and not (key == "spell" and kind != "spell"):
                fields[key] = _ordered(fields[key], keys)
        if "choose" in fields:
            fields["choose"] = _choose(fields["choose"])
        if kind == "spell_list" and "by_level" in fields:
            fields["by_level"] = _by_level(fields["by_level"])
        return cls(fields)

    def get(self, key: str, default: Any = None) -> Any:
        return self.fields.get(key, default)

    @property
    def id(self) -> Any:
        return self.fields.get("id")

    @property
    def type(self) -> Any:
        return self.fields.get("type")

    def to_json(self) -> dict:
        return copy.deepcopy(self.fields)


@dataclass(frozen=True)
class Effects:
    """One `effects` block: `format`, `active` and `charges` (an item's), `grants`, `coverage`, in this order, then
    anything else the author wrote. `grants` holds a `Grant` for each object of the list and any other item as it is;
    a `grants` that is no list stays as it is."""

    fields: dict = field(hash=False)
    grants: tuple = field(default=(), hash=False)

    @classmethod
    def from_json(cls, obj: dict) -> "Effects":
        fields = _ordered(obj, ENVELOPE_KEYS)
        if isinstance(fields.get("charges"), dict):
            fields["charges"] = _ordered(fields["charges"], CHARGES_KEYS)
            if "recharge" in fields["charges"]:
                fields["charges"]["recharge"] = _ordered(fields["charges"]["recharge"], RECHARGE_KEYS)
        raw = fields.get("grants")
        grants: tuple = ()
        if isinstance(raw, list):
            grants = tuple(Grant.from_json(item) if isinstance(item, dict) else copy.deepcopy(item) for item in raw)
        return cls(fields, grants)

    @property
    def active(self) -> Any:
        return self.fields.get("active")

    @property
    def charges(self) -> Any:
        return self.fields.get("charges")

    def granted(self) -> Iterator[tuple[int, Grant]]:
        """`(index, grant)` of every grant that is an object."""
        for index, grant in enumerate(self.grants):
            if isinstance(grant, Grant):
                yield index, grant

    def to_json(self) -> dict:
        result = copy.deepcopy(self.fields)
        if isinstance(self.fields.get("grants"), list):
            result["grants"] = [
                grant.to_json() if isinstance(grant, Grant) else copy.deepcopy(grant) for grant in self.grants
            ]
        return result


def parse_effects(value: Any) -> Effects:
    """The `effects` block of a draft as a value object (`to_json` gives it back, its keys in the contract's order).
    Anything but an object is no block: `ValueError`."""
    if not isinstance(value, dict):
        raise ValueError("effects: має бути обʼєктом {format, grants, coverage}")
    return Effects.from_json(value)


def item_base(value: Any) -> Any:
    """`data.item_base` in the contract's order (`kind`, `key`)."""
    return _ordered(value, ITEM_BASE_KEYS)


class LeveledEffects(Protocol):
    """A feature as `effects_problems` reads it (`draft.Feature`): its level, its uses (`draft.Uses`: `count`,
    `per`) and its effects, if any."""

    level: int
    uses: Any
    effects: Effects | None


def effects_problems(category: str, data: Mapping, features: Sequence[LeveledEffects] = ()) -> list[Problem]:
    """What the entry's effects break of the rules the schema can't say (`compendium-format.json` →
    `effects.rules`, dnd's `rule_problems`), and what an effect lacks to be applied. Paths are the draft's
    (`data.effects.grants.2.choose`, `features.0.effects.grants.1.level`); every problem is `EFFECT_INVALID`."""
    found = _placement_problems(category, data)
    is_item = category == "item"
    attunes = is_item and data.get("attunement") is True
    default_active = ("attuned" if attunes else "equipped") if is_item else None
    seen: dict[Any, str] = {}
    for path, block, feature_level, feature_uses in _blocks(category, data, features):
        if path != "data.effects" and category not in FEATURE_CATEGORIES:
            found.append(_problem(path, "Ефекти вмінь є лише в класу, підкласу й виду"))
        found += _block_problems(path, block, is_item, data)
        # Strict attunement (owner's decision 8): an item that needs it applies its effects only while attuned, so its
        # block's condition is «attuned» whatever the block says (a weaker one is the block's problem).
        block_active = "attuned" if attunes else block.active if block.active in ACTIVE_ORDER else default_active
        for index, grant in block.granted():
            where = f"{path}.grants.{index}"
            found += _id_problems(where, grant, seen)
            found += _active_problems(where, grant, is_item, block_active, data)
            found += _cost_problems(where, grant, is_item, block)
            found += _level_problems(where, grant, feature_level)
            found += _repeated_uses(where, grant, feature_uses)
            found += _choose_problems(where, grant)
            found += [_problem(ref_path, message) for ref_path, message in _dnd_spell_problems(where, grant)]
    return found


def _problem(path: str, message: str) -> Problem:
    return Problem(path, message, EFFECT_INVALID)


def _blocks(
    category: str, data: Mapping, features: Sequence[LeveledEffects]
) -> Iterator[tuple[str, Effects, int | None, Any]]:
    """`(path, block, the feature's level or None, the feature's uses or None)` of the record's block and every
    feature's."""
    if isinstance(data.get("effects"), dict):
        yield "data.effects", parse_effects(data["effects"]), None, None
    for index, feature in enumerate(features):
        if feature.effects is not None:
            level = feature.level if isinstance(feature.level, int) else None
            yield f"features.{index}.effects", feature.effects, level, getattr(feature, "uses", None)


def _placement_problems(category: str, data: Mapping) -> list[Problem]:
    found = []
    if "effects" in data and category not in RECORD_CATEGORIES:
        where = "у вміннях" if category in FEATURE_CATEGORIES else _RECORD_PLACES
        found.append(_problem("data.effects", f"Ефекти цього запису пишуть {where}"))
    for key in ITEM_KEYS:
        if key in data and category != "item":
            found.append(_problem(f"data.{key}", "Лише в предмета"))
    bonus = data.get("magic_bonus")
    if category == "item" and isinstance(bonus, int) and not isinstance(bonus, bool) and bonus > 0:
        base = data.get("item_base") if isinstance(data.get("item_base"), dict) else {}
        if base.get("kind") not in MAGIC_BASES:
            message = "Магічний бонус дають обладунку, щиту, зброї чи боєприпасам: оберіть базовий предмет"
            found.append(_problem("data.magic_bonus", message))
    return found


_RECORD_PLACES = "лише в предмета, риси, опційного вміння, передісторії й виду"


def _block_problems(path: str, block: Effects, is_item: bool, data: Mapping) -> list[Problem]:
    found = []
    if block.fields.get("grants") == [] and "charges" not in block.fields:
        # Nothing the sheet applies (a condition alone included): the editor drops such a block (`isBlank`).
        return [_problem(path, "Блок ефектів порожній: додайте ефект або заряди, або приберіть його")]
    if not is_item:
        found += [_problem(f"{path}.{key}", "Лише в предмета") for key in ("active", "charges") if key in block.fields]
    elif block.active == "attuned" and data.get("attunement") is not True:
        found.append(_problem(f"{path}.active", _NO_ATTUNEMENT))
    elif block.active in ACTIVE_ORDER and block.active != "attuned" and data.get("attunement") is True:
        found.append(_problem(f"{path}.active", _ONLY_ATTUNED))
    full = block.fields.get("coverage") == "full"
    if is_item and full and isinstance(block.charges, dict) and not any(map(_spends_charges, block.grants)):
        message = (
            "Заряди ніщо не витрачає: додайте закляттю чи дії вартість у зарядах або позначте, що ефекти "
            "виражено частково"
        )
        found.append(_problem(f"{path}.charges", message))
    return found


_NO_ATTUNEMENT = (
    "«Діє, коли налаштовано», але предмет не потребує налаштування: увімкніть налаштування або оберіть іншу умову"
)


def _spends_charges(grant: Any) -> bool:
    cost = grant.get("cost") if isinstance(grant, Grant) else None
    return isinstance(cost, dict) and "charges" in cost


def _id_problems(where: str, grant: Grant, seen: dict[Any, str]) -> list[Problem]:
    grant_id = grant.id
    if not isinstance(grant_id, str):
        return []  # the schema says so
    if grant_id in seen:
        message = f"Id «{grant_id}» уже має інший ефект ({seen[grant_id]}): id мають бути різні"
        return [_problem(f"{where}.id", message)]
    seen[grant_id] = where
    return []


def _active_problems(
    where: str, grant: Grant, is_item: bool, block_active: str | None, data: Mapping
) -> list[Problem]:
    if "active" not in grant.fields:
        return []
    active = grant.get("active")
    if not is_item:
        return [_problem(f"{where}.active", "Лише в предмета")]
    if active not in ACTIVE_ORDER:
        return []  # the schema says so
    message = _active_message(active, block_active, data.get("attunement") is True)
    return [] if message is None else [_problem(f"{where}.active", message)]


def _active_message(active: str, block_active: str | None, attunes: bool) -> str | None:
    """What is wrong with an item's grant's own condition, if anything."""
    if attunes and active != "attuned":
        return _ONLY_ATTUNED
    if block_active is not None and ACTIVE_ORDER[active] < ACTIVE_ORDER[block_active]:
        return f"Ефект може лише звузити умову предмета ({_ACTIVE_LABELS[block_active]}), не розширити"
    if active == "attuned" and not attunes:
        return _NO_ATTUNEMENT
    return None


#: Owner's decision 8 (strict attunement), homebrew's own rule over dnd's «may only narrow»: dnd's fixtures give an
#: item that attunes no weaker condition.
_ONLY_ATTUNED = "Предмет потребує налаштування: його ефекти діють лише налаштованим. Приберіть цю умову"

_ACTIVE_LABELS = {"carried": "при собі", "equipped": "споряджено", "attuned": "налаштовано"}


def _cost_problems(where: str, grant: Grant, is_item: bool, block: Effects) -> list[Problem]:
    cost = grant.get("cost")
    if not isinstance(cost, dict) or "charges" not in cost:
        return []
    if not is_item:
        return [_problem(f"{where}.cost", "Заряди є лише в предмета")]
    charges = block.charges
    if not isinstance(charges, dict):
        return [_problem(f"{where}.cost", "У предмета немає зарядів: додайте їх або приберіть вартість")]
    spent, most = cost["charges"], charges.get("max")
    if _is_int(spent) and _is_int(most) and spent > most:
        return [_problem(f"{where}.cost", f"Коштує більше зарядів, ніж предмет має ({most})")]
    return []


#: The grants the sheet gives a counter of their own (`uses` + `per`).
COUNTED_TYPES = ("action", "feature", "spell")


def _repeated_uses(where: str, grant: Grant, feature_uses: Any) -> list[Problem]:
    """One counter per limit: a feature's `uses` is its counter on the sheet (dnd counts it), so an effect of the
    feature with the same `count` and `per` would be a second one."""
    if feature_uses is None or grant.get("type") not in COUNTED_TYPES:
        return []
    if grant.get("uses") != getattr(feature_uses, "count", None) or grant.get("per") != getattr(
        feature_uses, "per", None
    ):
        return []
    message = "Ці використання вже є в самого вміння, і лист рахує їх там: приберіть їх з ефекту"
    return [_problem(f"{where}.uses", message)]


def _level_problems(where: str, grant: Grant, feature_level: int | None) -> list[Problem]:
    found = []
    level, level_max = grant.get("level"), grant.get("level_max")
    if feature_level is not None and _is_int(level) and level < feature_level:
        found.append(_problem(f"{where}.level", f"Нижче за рівень уміння ({feature_level})"))
    floor = level if _is_int(level) else feature_level or 1
    if _is_int(level_max) and level_max < floor:
        found.append(_problem(f"{where}.level_max", f"Нижче за рівень, з якого ефект діє ({floor})"))
    return found


def _choose_problems(where: str, grant: Grant) -> list[Problem]:
    choose = grant.get("choose")
    if not isinstance(choose, dict):
        return []
    count, options = choose.get("count"), choose.get("from")
    if _is_int(count) and isinstance(options, list) and count > len(options):
        return [_problem(f"{where}.choose.count", f"Обрати можна не більше, ніж є варіантів ({len(options)})")]
    return []


def spell_refs(where: str, grant: Grant) -> Iterator[tuple[str, Any]]:
    """`(path, ref)` of every spell a grant names: a `spell`'s `spell` and `choose.from`, a `spell_list`'s
    `by_level` lists."""
    if grant.type == "spell":
        if "spell" in grant.fields:
            yield f"{where}.spell", grant.get("spell")
        choose = grant.get("choose")
        options = choose.get("from") if isinstance(choose, dict) else None
        for index, ref in enumerate(options if isinstance(options, list) else ()):
            yield f"{where}.choose.from.{index}", ref
    elif grant.type == "spell_list" and isinstance(grant.get("by_level"), dict):
        for level, refs in grant.get("by_level").items():
            for index, ref in enumerate(refs if isinstance(refs, list) else ()):
                yield f"{where}.by_level.{level}.{index}", ref


def _dnd_spell_problems(where: str, grant: Grant) -> Iterator[tuple[str, str]]:
    for path, ref in spell_refs(where, grant):
        name = ref.get("name_en") if isinstance(ref, dict) else None
        if isinstance(name, str) and name.strip() and not dnd_spell(name):
            yield (
                path,
                f"Закляття «{name}» немає в книзі гравця: вкажіть англійську назву, як у книзі, або ваше закляття",
            )


def homebrew_spell_refs(
    category: str, data: Mapping, features: Sequence[LeveledEffects] = ()
) -> list[tuple[str, str]]:
    """`(path, entry id)` of every homebrew spell the entry's effects name (`{homebrew: hb-…}`): the service checks
    that each is a published, public, live spell, as dnd fetches it."""
    found = []
    for path, block, _, _ in _blocks(category, data, features):
        for index, grant in block.granted():
            for ref_path, ref in spell_refs(f"{path}.grants.{index}", grant):
                spell_id = ref.get("homebrew") if isinstance(ref, dict) else None
                if isinstance(spell_id, str):
                    found.append((ref_path, spell_id))
    return found


def record_effects(compendium: Mapping) -> list[dict]:
    """Every grant of a built record, the record's own (`data.effects`) and its features'
    (`data.homebrew.features[].effects`), in order: `{"grant": {...}, "feature": None | {"name", "level"}, "block":
    {"active", "coverage", "charges": bool, "attunement"?}}` (the block's condition, coverage and whether it has
    charges; `attunement` when the record's `data` says it, an item's). What the catalog makes its facets of."""
    data = compendium.get("data") if isinstance(compendium.get("data"), dict) else {}
    blocks: list[tuple[Any, dict | None]] = [(data.get("effects"), None)]
    homebrew = data.get("homebrew")
    items = homebrew.get("features") if isinstance(homebrew, dict) else None
    for item in items if isinstance(items, list) else ():
        if isinstance(item, dict):
            blocks.append((item.get("effects"), {"name": item.get("name"), "level": item.get("level")}))
    found = []
    for block, feature in blocks:
        if not isinstance(block, dict):
            continue
        about = {
            "active": block.get("active"),
            "coverage": block.get("coverage"),
            "charges": isinstance(block.get("charges"), dict),
        }
        if "attunement" in data:
            about["attunement"] = data["attunement"]
        grants = block.get("grants")
        for grant in grants if isinstance(grants, list) else ():
            if isinstance(grant, dict):
                found.append({"grant": copy.deepcopy(grant), "feature": copy.deepcopy(feature), "block": dict(about)})
    return found


#: The `data` keys of a record the catalog's effect facets read besides the features' blocks (`effects_slice`).
SLICE_KEYS = ("effects", "item_base", "magic_bonus", "attunement")
#: The keys of a version's mechanics record the catalog's derived facets read (a background's fixed skills, a
#: species' darkvision: plan 2026-12-02-catalog-facets, Task 2).
MECHANICS_SLICE_KEYS = ("skill_proficiencies", "darkvision")


def effects_slice(compendium: Mapping, mechanics: Mapping | None = None) -> dict:
    """The record cut down to what the catalog's effect facets read: `{"data": {...}}` with the `SLICE_KEYS` its `data`
    has (not null) and `homebrew.features` as `[{"has_text": bool, "effects"?: …}]`, one per feature in order: whether
    its text is not blank (a feature with text and no full block leaves the entry «частково») and its block when it
    has one; and `mechanics` with the `MECHANICS_SLICE_KEYS` the version's mechanics record has (not null), when it
    has any. `record_effects` of the slice gives the same grants, without the features' names and levels.
    PostgreSQL's `public_entry` builds the same in SQL (`PUBLIC_ONE`), so a refresh never loads the features' texts."""
    data = compendium.get("data") if isinstance(compendium.get("data"), dict) else {}
    sliced = {key: copy.deepcopy(data[key]) for key in SLICE_KEYS if data.get(key) is not None}
    homebrew = data.get("homebrew")
    features = homebrew.get("features") if isinstance(homebrew, dict) else None
    found = []
    for item in features if isinstance(features, list) else ():
        raw = item if isinstance(item, dict) else {}
        text = raw.get("text")
        feature: dict = {"has_text": isinstance(text, str) and bool(text.strip())}
        if raw.get("effects") is not None:
            feature["effects"] = copy.deepcopy(raw["effects"])
        found.append(feature)
    if found:
        sliced["homebrew"] = {"features": found}
    record: dict = {"data": sliced}
    picked = {
        key: copy.deepcopy(mechanics[key]) for key in MECHANICS_SLICE_KEYS if (mechanics or {}).get(key) is not None
    }
    if picked:
        record["mechanics"] = picked
    return record


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)
