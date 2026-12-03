"""`FormatContract` from dnd-sheet's contract files (`<repo>/contract`): the entry JSON schema, the `homebrew` block
(format 1 and 2 of `data.homebrew`, `data.subclass_spells`, parents) and the category `data` types of
`compendium-format.json`, the mechanics fields, skills and `rules` bounds of `mechanics-format.json`, and the effects
(`data.effects`, `data.item_base`, `data.magic_bonus`, the features' `effects`) against `effects.schema.json` where
`compendium-format.json` → `effects.where` allows them, and a background's `starting_equipment`
(`compendium-format.json` → `homebrew.background_mechanics`) and the languages of a species or background
(`compendium-format.json` → `homebrew.languages`) as dnd-sheet reads them. Messages are for the author, in
Ukrainian."""

import copy
import hashlib
import json
import re
from collections.abc import Callable
from importlib.metadata import version
from pathlib import Path
from typing import Any

from jsonschema import Draft7Validator, Draft202012Validator, ValidationError
from jsonschema.exceptions import best_match

from homebrew.authoring.domain.build import CATEGORIES, LANGUAGE_PICKS, MECHANICS_CONSTANTS, OWN_LANGUAGES
from homebrew.authoring.domain.contract import Problem
from homebrew.authoring.domain.draft import USES_SCALING, is_int
from homebrew.authoring.domain.effects import EFFECT_INVALID
from homebrew.authoring.domain.limits import TOO_LONG, too_long

SCHEMA_FILE = "compendium-entry.schema.json"
FORMAT_FILE = "compendium-format.json"
MECHANICS_FILE = "mechanics-format.json"
EFFECTS_FILE = "effects.schema.json"
#: Where `compendium-format.json` → `effects.where` puts the effects of a format-2 feature.
FEATURE_EFFECTS = "data.homebrew.features[].effects"

LONG_ABILITIES = ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")
#: The `data` keys that name a record's parent (`compendium-format.json` → `homebrew.parents`), checked on format 2,
#: with the category a homebrew parent of that key must be (`homebrew/<category>/hb-…`).
PARENT_KEYS = {"class": "class", "subrace_of": "species"}
#: A background's `starting_equipment` (`compendium-format.json` → `homebrew.background_mechanics`), held to the rules
#: of dnd-sheet's `characters/domain/starting_equipment.py` (2a1ff49): dnd drops a background whose equipment it
#: refuses, so it is refused here first. The kinds of an entry; the coins and the quantity bound of its `money`.
EQUIPMENT_ENTRY_KINDS = ("item", "equipment_type", "special", "money")
COINS = ("pp", "gp", "ep", "sp", "cp")
MAX_QUANTITY = 1000
#: The languages of a species' or background's mechanics (`compendium-format.json` → `homebrew.languages`), held to
#: the rules of dnd-sheet's `shared/rules.py` (`custom_languages`, `custom_language_picks`, 528a87b): `languages`
#: dnd's keys only, a record's own language `{name_en, name_uk}`, a hinted pick `{count, text_uk, text_en?}`; every
#: text but `text_en` (dnd ignores it) not blank and at most `MAX_LANGUAGE_TEXT` characters (stripped, as dnd reads
#: it), a count 1..`MAX_LANGUAGE_PICKS`.
OWN_LANGUAGE_KEYS = (("name_en", "name_uk"), ())
LANGUAGE_PICK_KEYS = (("count", "text_uk"), ("text_en",))
MAX_LANGUAGE_TEXT = 60
MAX_LANGUAGE_PICKS = 10
#: Mechanics fields a record may have though `mechanics-format.json` does not require them: every species of dnd's
#: `origin-mechanics.json` has `tools_any` (dnd reads it, 0 when absent), and so do its wave-2 examples; a species and
#: a background may have their own languages (`homebrew.languages`, dnd 528a87b; absent or empty = none).
OPTIONAL_MECHANICS: dict[str, tuple[str, ...]] = {
    "species": ("tools_any", OWN_LANGUAGES, LANGUAGE_PICKS),
    "background": (OWN_LANGUAGES, LANGUAGE_PICKS),
}
_TYPE_NAMES = {
    "string": "рядок",
    "integer": "ціле число",
    "number": "число",
    "boolean": "true або false",
    "object": "обʼєкт",
    "array": "список",
    "null": "null",
}
_FIXED_MESSAGES = {
    "minLength": "Не може бути порожнім",
    "pattern": "Неправильний формат",
    "uniqueItems": "Значення не мають повторюватися",
    "oneOf": "Оберіть щось одне з варіантів, не кілька разом",
    "not": "Таке поєднання полів неможливе",
}
_BOUNDS = {
    "minimum": "Має бути не менше {}",
    "maximum": "Має бути не більше {}",
    "minItems": "Має мати щонайменше {} значення",
    "maxItems": "Має мати не більше {} значень",
    "maxLength": "Має бути не довше {} символів",
    "multipleOf": "Має ділитися на {}",
    "minProperties": "Має мати щонайменше {} значення",
    "maxProperties": "Має мати не більше {} значення",
}

Check = Callable[[str, Any], list[Problem]]


def fingerprint(specs: tuple[dict, ...], source: bytes) -> str:
    """The contract's content (canonical JSON: neither file formatting nor line endings count), the checking code's
    `source` (CRLF read as LF) and the jsonschema release that runs the schema."""
    digest = hashlib.sha256()
    for spec in specs:
        digest.update(json.dumps(spec, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode() + b"\0")
    digest.update(source.replace(b"\r\n", b"\n") + b"\0")
    digest.update(version("jsonschema").encode())
    return digest.hexdigest()


def repo_contract_dir() -> Path:
    """`<repo>/contract` of a source checkout (`src/homebrew/...` lives beside it)."""
    return Path(__file__).resolve().parents[4] / "contract"


class JsonFormatContract:
    def __init__(self, schema: dict, format_spec: dict, mechanics_spec: dict, effects_schema: dict) -> None:
        specs = (schema, format_spec, mechanics_spec, effects_schema)
        self.fingerprint = fingerprint(specs, Path(__file__).read_bytes())
        self._validator = Draft7Validator(schema)
        self._effects = _Effects(format_spec["effects"], effects_schema)
        self._data_kinds: dict[str, dict[str, str]] = {
            category: format_spec["categories"][category]["data"] for category in CATEGORIES
        }
        unknown = {kind for kinds in self._data_kinds.values() for kind in kinds.values()} - set(_KIND_CHECKS)
        if unknown:
            raise ValueError(f"{FORMAT_FILE}: data types homebrew cannot check: {sorted(unknown)}")
        files = mechanics_spec["files"]
        self._required: dict[str, list[str]] = {
            "class": files["class"]["required"],
            "species": files["origin"]["required_species"],
            "background": files["origin"]["required_background"],
        }
        self._effect_keys = _effect_keys(effects_schema["$defs"])
        self._rules: dict[str, Any] = mechanics_spec["rules"]
        self.skills: tuple[str, ...] = tuple(self._rules["skills"])
        self._mechanics_checks = _mechanics_checks(self._rules)
        self._homebrew = _HomebrewBlock(format_spec["homebrew"], self._rules["levels"])
        self._equipment = _equipment_check(format_spec["homebrew"]["background_mechanics"]["starting_equipment"])
        self._languages = _languages_check(format_spec["homebrew"]["languages"], self._effect_keys["languages"])

    @classmethod
    def load(cls, directory: Path) -> "JsonFormatContract":
        def read(name: str) -> dict:
            return json.loads((directory / name).read_text(encoding="utf-8"))

        return cls(read(SCHEMA_FILE), read(FORMAT_FILE), read(MECHANICS_FILE), read(EFFECTS_FILE))

    def data_keys(self, category: str) -> tuple[str, ...]:
        return tuple(self._data_kinds[category])

    def effect_keys(self) -> dict:
        return copy.deepcopy(self._effect_keys)

    def problems(self, category: str, compendium: dict, mechanics: dict | None) -> list[Problem]:
        if category not in CATEGORIES:
            return [Problem("category", f"Категорія «{category}» не підтримується; можна: {', '.join(CATEGORIES)}")]
        found = [problem for error in self._schema_errors(compendium) for problem in _schema_problems(error)]
        if not isinstance(compendium, dict):
            return found
        found += self._identity_problems(category, compendium, {problem.path for problem in found})
        found += self._data_problems(category, compendium)
        found += self._mechanics_problems(category, mechanics, compendium.get("name_en"))
        return found

    # --- compendium record --------------------------------------------------

    def _schema_errors(self, compendium: Any) -> list[ValidationError]:
        return sorted(self._validator.iter_errors(compendium), key=lambda error: [str(p) for p in error.path])

    def _identity_problems(self, category: str, compendium: dict, reported: set[str]) -> list[Problem]:
        found = []
        if compendium.get("category") != category:
            found.append(Problem("category", f"Категорія запису має бути «{category}»"))
        record_id = str(compendium.get("id", ""))
        # The contract's pattern (`hb-` and 10 of a-z0-9) is dnd-sheet's: what we generate (`ENTRY_ID`, a-z2-7) is a
        # subset of it, and a record from dnd-sheet's own examples must pass.
        wrong_id = not self._homebrew.id_pattern.fullmatch(record_id) or record_id.split("/")[1] != category
        if wrong_id and "id" not in reported:
            found.append(Problem("id", f"Id має бути homebrew/{category}/hb-… (10 символів a-z, 0-9)"))
        for key, expected in self._homebrew.constants.items():
            if key not in reported and key in compendium and compendium[key] != expected:
                found.append(Problem(key, f"Має бути «{expected}»"))
        name_uk = compendium.get("name_uk")
        if not isinstance(name_uk, str) or not name_uk.strip():
            found.append(Problem("name_uk", "Назва українською не може бути порожньою"))
        return found

    def _data_problems(self, category: str, compendium: dict) -> list[Problem]:
        if "data" not in compendium:
            return [Problem("data", "Немає поля data")]
        data = compendium["data"]
        if not isinstance(data, dict):
            return []  # the schema already says so
        kinds = self._data_kinds[category]
        block = self._homebrew
        effects = self._effects
        found = [
            Problem(f"data.{key}", "Невідоме поле: у форматі категорії його немає")
            for key in data
            if key not in kinds and key not in block.extra_keys and key not in effects.data_keys(category)
        ]
        found += effects.data_problems(category, data)
        homebrew = data.get("homebrew")
        format_2 = block.is_format_2(homebrew)
        if "homebrew" in data:
            found += block.problems("data.homebrew", homebrew, category, data.get("subrace_of"))
            if format_2:
                found += effects.feature_problems(category, homebrew.get("features"))
        if "subclass_spells" in data and category == "subclass" and format_2:
            found += block.spells_problems("data.subclass_spells", data["subclass_spells"])
        elif "subclass_spells" in data and not (
            category == "subclass" and isinstance(homebrew, dict) and "format" in homebrew
        ):
            # (a subclass with a wrong `format` has that problem already)
            found.append(Problem("data.subclass_spells", "Закляття підкласу є лише в підкласі формату 2"))
        for key, kind in kinds.items():
            if key not in data:
                found.append(Problem(f"data.{key}", "Немає поля; невідоме значення пишіть як null"))
                continue
            message = _KIND_CHECKS[kind](data[key]) or self._data_bound(category, key, data[key])
            if (
                not message
                and format_2
                and key in PARENT_KEYS
                and data[key] is not None
                and not block.parent(key, data[key])
            ):
                example = "cleric" if PARENT_KEYS[key] == "class" else "halfling"
                message = f"Має бути ключем dnd малими літерами ({example}) або homebrew/{PARENT_KEYS[key]}/hb-…"
            if message:
                found.append(Problem(f"data.{key}", message))
        return found

    def _data_bound(self, category: str, key: str, value: Any) -> str | None:
        rules = self._rules
        bounds = {
            ("spell", "level"): (0, rules["spell_levels"], "Рівень закляття"),
            ("subclass", "level"): (1, rules["levels"], "Рівень підкласу"),
            ("species", "speed"): (rules["speed"]["min"], rules["speed"]["max"], "Швидкість"),
        }
        if (category, key) in bounds and is_int(value):
            low, high, label = bounds[category, key]
            return None if low <= value <= high else f"{label} має бути від {low} до {high}"
        if (category, key) == ("species", "size") and value is not None and value not in rules["sizes"]:
            return f"Розмір має бути одним із: {', '.join(rules['sizes'])}"
        return None

    # --- mechanics record ---------------------------------------------------

    def _mechanics_problems(self, category: str, mechanics: dict | None, name_en: Any) -> list[Problem]:
        required = self._required.get(category)
        if required is None:
            return [] if mechanics is None else [Problem("mechanics", "Ця категорія не має запису механік")]
        if not isinstance(mechanics, dict):
            return [Problem("mechanics", "Немає механік: вони потрібні класу, виду й передісторії")]
        expected = [*required, *(key for key in MECHANICS_CONSTANTS if key not in required)]
        found = [Problem(f"mechanics.{key}", "Немає обовʼязкового поля") for key in expected if key not in mechanics]
        optional = OPTIONAL_MECHANICS.get(category, ())
        found += [
            Problem(f"mechanics.{key}", "Невідоме поле: у форматі механік dnd-sheet його немає")
            for key in mechanics
            if key not in expected and key not in optional
        ]
        for key, value in MECHANICS_CONSTANTS.items():
            if key in mechanics and not _same(mechanics[key], value):
                found.append(Problem(f"mechanics.{key}", f"Має бути {json.dumps(value)}"))
        if "name_en" in mechanics and mechanics["name_en"] != name_en:
            found.append(Problem("mechanics.name_en", "Має збігатися з name_en запису довідника"))
        for key, check in self._mechanics_checks.items():
            if key in mechanics and key in expected:
                found += check(f"mechanics.{key}", mechanics[key])
        if category == "background" and "starting_equipment" in mechanics:
            found += self._equipment("mechanics.starting_equipment", mechanics["starting_equipment"])
        if category in ("species", "background"):
            found += self._languages(mechanics)
        return found


def _schema_problems(error: ValidationError, prefix: str = "", code: str | None = None) -> list[Problem]:
    """The author's problems of one schema error, at its path (after `prefix`), with `code`. A `oneOf` / `anyOf` that
    no option fits says what is wrong with the option that came closest. A text over its `maxLength` is said and coded
    as homebrew's own limits (`limits.too_long`, `TOO_LONG`), whatever `code` is."""
    if error.validator in ("oneOf", "anyOf") and error.context:
        return _schema_problems(best_match(error.context), prefix, code)
    path = _join(prefix, ".".join(str(part) for part in error.absolute_path))
    instance = error.instance
    if error.validator == "required":
        return [
            Problem(_join(path, key), "Немає обовʼязкового поля", code)
            for key in error.validator_value
            if key not in instance
        ]
    if error.validator == "additionalProperties":
        known = error.schema.get("properties", {})
        return [
            Problem(_join(path, key), "Зайве поле: формат dnd-sheet його не знає", code)
            for key in instance
            if key not in known
        ]
    if error.validator == "maxLength" and isinstance(instance, str):
        # Said and coded as homebrew's own limits (`limits.py`): the editor drops it once the field is edited.
        return [Problem(path, too_long(len(instance), error.validator_value), TOO_LONG)]
    return [Problem(path, _schema_message(error), code)]


def _schema_message(error: ValidationError) -> str:
    value = error.validator_value
    if error.validator == "type":
        types = [value] if isinstance(value, str) else value
        return "Неправильний тип: очікується " + " або ".join(_TYPE_NAMES.get(name, name) for name in types)
    if error.validator == "enum":
        return "Недопустиме значення; можна: " + ", ".join(str(item) for item in value)
    if error.validator == "const":
        return f"Має бути «{value}»"
    if error.validator in _BOUNDS:
        return _BOUNDS[error.validator].format(value)
    if error.validator == "dependentRequired":
        return "Ці поля пишуть разом: " + "; ".join(" і ".join([key, *needs]) for key, needs in value.items())
    return _FIXED_MESSAGES.get(error.validator, f"Не відповідає формату ({error.validator})")


def _join(path: str, key: str) -> str:
    return f"{path}.{key}" if path and key else path or key


# --- the `homebrew` block of compendium-format.json -----------------------------


class _HomebrewBlock:
    """What `compendium-format.json` → `homebrew` says: the id pattern, the constants of a record, what `data.homebrew`
    may hold, `data.subclass_spells` and the parents of a record.

    `data.homebrew` holds `features`, `format` and `parent_version` only. Format 1 (no `format`): a non-empty list of
    the features with uses, each exactly `{name, level, uses: {count, per}}`. Format 2 (`format: 2`, what our builder
    writes for class, subclass and species): every feature, `{name, level, text, uses?, per?}` with `uses` and `per`
    together or neither, `uses` an int from 1 or a scaling (`USES_SCALING`); the list may be empty; `parent_version`
    (from 1) only on a species whose `subrace_of` is a homebrew species. `data.subclass_spells` only on a format-2
    subclass, and a format-2 record's `data.class` / `data.subrace_of` is a dnd key or a homebrew class/species id."""

    def __init__(self, spec: dict, levels: int) -> None:
        if set(spec["categories"]) != set(CATEGORIES):
            raise ValueError(f"{FORMAT_FILE}: homebrew categories {spec['categories']} are not ours {CATEGORIES}")
        self.id_pattern = re.compile(spec["id"])
        self.constants = {key: spec[key] for key in ("source_id", "license", "edition", "status")}
        self._levels = levels
        extra = spec["data_extra"]
        #: The `data` keys a record may have besides its category's own: `homebrew`, `subclass_spells`.
        self.extra_keys = tuple(key for key in extra if not key.startswith("$"))
        block = extra["homebrew"]
        self._keys = [key for key in block if not key.startswith("$")]
        self._formats: list[int] = block["format"]["values"]
        item = block["features"]["item"]
        self._item_keys = [key for key in item if not key.endswith("?")]
        self._item_optional = [key.removesuffix("?") for key in item if key.endswith("?")]
        self._rests: list[str] = item["per?"]
        item_v1 = block["features"]["item_v1"]
        self._item_v1_keys = list(item_v1)
        self._uses_keys = list(item_v1["uses"])
        self._rests_v1: list[str] = item_v1["uses"]["per"]
        self._modes: list[str] = extra["subclass_spells"]["mode"]
        self._dnd_parent = re.compile(spec["parents"]["dnd"])
        self._homebrew_parent = re.compile(spec["parents"]["homebrew"])

    def is_format_2(self, block: Any) -> bool:
        version = block.get("format") if isinstance(block, dict) else None
        return is_int(version) and version in self._formats

    def problems(self, path: str, block: Any, category: str, subrace_of: Any) -> list[Problem]:
        if not isinstance(block, dict):
            return [Problem(path, "Має бути обʼєктом")]
        found = [
            Problem(_join(path, key), f"Зайве поле: у data.homebrew дозволено лише {', '.join(self._keys)}")
            for key in block
            if key not in self._keys
        ]
        if "format" in block and not self.is_format_2(block):
            formats = ", ".join(str(value) for value in self._formats)
            return [*found, Problem(f"{path}.format", f"Формат має бути одним із: {formats} (або без format)")]
        format_2 = self.is_format_2(block)
        if "parent_version" in block:
            found += self._parent_version_problems(f"{path}.parent_version", block, category, subrace_of)
        items = block.get("features")
        where = f"{path}.features"
        if format_2 and not isinstance(items, list):
            return [*found, Problem(where, "Має бути списком вмінь")]
        if not format_2 and (not isinstance(items, list) or not items):
            return [*found, Problem(where, "Має бути непорожнім списком вмінь (без вмінь — без data.homebrew)")]
        check = self._item_problems if format_2 else self._item_v1_problems
        for i, item in enumerate(items):
            found += check(f"{where}.{i}", item)
        return found

    def _parent_version_problems(self, path: str, block: dict, category: str, subrace_of: Any) -> list[Problem]:
        on_homebrew = isinstance(subrace_of, str) and subrace_of.startswith("homebrew/species/")
        if not (self.is_format_2(block) and category == "species" and on_homebrew):
            return [Problem(path, "Версія основного виду є лише в підвиду формату 2 на виді з homebrew")]
        version = block["parent_version"]
        return [] if is_int(version) and version >= 1 else [Problem(path, "Версія основного виду — ціле від 1")]

    def _name_level_problems(self, path: str, item: dict) -> list[Problem]:
        found = []
        if not isinstance(item["name"], str) or not item["name"].strip():
            found.append(Problem(f"{path}.name", "Назва вміння не може бути порожньою"))
        if not is_int(item["level"]) or not 1 <= item["level"] <= self._levels:
            found.append(Problem(f"{path}.level", f"Рівень вміння має бути цілим від 1 до {self._levels}"))
        return found

    def _item_problems(self, path: str, item: Any) -> list[Problem]:
        allowed = {*self._item_keys, *self._item_optional}
        if not isinstance(item, dict) or not set(self._item_keys) <= set(item) <= allowed:
            together = " та ".join(key for key in self._item_optional if key != "effects")
            return [
                Problem(
                    path, f"Має мати {', '.join(self._item_keys)}, можна effects і, разом, {together} (або жодного)"
                )
            ]
        found = self._name_level_problems(path, item)
        if not isinstance(item["text"], str):
            found.append(Problem(f"{path}.text", "Текст уміння має бути рядком"))
        if ("uses" in item) != ("per" in item):
            found.append(Problem(path, "uses і per — разом або жодного"))
        elif "uses" in item:
            uses = item["uses"]
            if not ((is_int(uses) and uses >= 1) or (isinstance(uses, str) and uses in USES_SCALING)):
                scaling = ", ".join(USES_SCALING)
                found.append(Problem(f"{path}.uses", f"Кількість використань — ціле від 1 або одне з: {scaling}"))
            if item["per"] not in self._rests:
                found.append(Problem(f"{path}.per", f"Відпочинок має бути одним із: {', '.join(self._rests)}"))
        return found

    def _item_v1_problems(self, path: str, item: Any) -> list[Problem]:
        if not isinstance(item, dict) or set(item) != set(self._item_v1_keys):
            return [Problem(path, f"Має бути рівно {', '.join(self._item_v1_keys)}")]
        found = self._name_level_problems(path, item)
        uses = item["uses"]
        if not isinstance(uses, dict) or set(uses) != set(self._uses_keys):
            found.append(Problem(f"{path}.uses", f"Має бути рівно {', '.join(self._uses_keys)}"))
            return found
        if not is_int(uses["count"]) or uses["count"] < 1:
            found.append(Problem(f"{path}.uses.count", "Кількість використань має бути цілим від 1"))
        if uses["per"] not in self._rests_v1:
            found.append(Problem(f"{path}.uses.per", f"Відпочинок має бути одним із: {', '.join(self._rests_v1)}"))
        return found

    def spells_problems(self, path: str, block: Any) -> list[Problem]:
        """`data.subclass_spells`: exactly `{mode, by_level}`, levels `"1"`..`"20"` with non-empty lists of refs."""
        if not isinstance(block, dict) or set(block) != {"mode", "by_level"}:
            return [Problem(path, "Має бути рівно mode і by_level")]
        found = []
        if not isinstance(block["mode"], str) or block["mode"] not in self._modes:
            found.append(Problem(f"{path}.mode", f"Має бути одним із: {', '.join(self._modes)}"))
        levels = block["by_level"]
        if not isinstance(levels, dict):
            return [*found, Problem(f"{path}.by_level", "Має бути обʼєктом {рівень: [закляття, …]}")]
        known = {str(level) for level in range(1, self._levels + 1)}
        for level, refs in levels.items():
            where = f"{path}.by_level.{level}"
            if level not in known:
                found.append(Problem(where, f"Рівень має бути від 1 до {self._levels}"))
            elif not isinstance(refs, list) or not refs:
                found.append(Problem(where, "Має бути непорожнім списком заклять"))
            elif not all(map(self._spell_ref, refs)):
                found.append(Problem(where, "Кожне закляття — {name_en: англійська назва} або {homebrew: hb-…}"))
        return found

    def _spell_ref(self, ref: Any) -> bool:
        if not isinstance(ref, dict) or len(ref) != 1:
            return False
        if "name_en" in ref:
            return isinstance(ref["name_en"], str) and bool(ref["name_en"].strip())
        return self.spell_id(ref.get("homebrew"))

    def spell_id(self, value: Any) -> bool:
        """A homebrew spell's entry id in a subclass spell ref: an id that makes `homebrew/spell/<value>` a homebrew
        record id (the contract's `id` pattern), with no `/` of its own."""
        return (
            isinstance(value, str) and "/" not in value and bool(self.id_pattern.fullmatch(f"homebrew/spell/{value}"))
        )

    def parent(self, key: str, value: Any) -> bool:
        """A format-2 record's parent in `data.<key>`: a dnd key in lowercase, or the id of a homebrew record of the
        key's category (`PARENT_KEYS`: a class in `class`, a species in `subrace_of`)."""
        if not isinstance(value, str):
            return False
        if self._dnd_parent.fullmatch(value):
            return True
        return bool(self._homebrew_parent.fullmatch(value)) and value.split("/")[1] == PARENT_KEYS[key]


def _effect_keys(defs: dict) -> dict:
    """The closed key lists of `effects.schema.json` → `$defs`, found by what they constrain (the proficiency
    category, the item kind), so a re-pin that adds a key adds it here."""

    def then_enum(schema: dict, field: str, value: str, *path: str) -> list[str]:
        for branch in schema["allOf"]:
            if branch["if"]["properties"][field]["const"] == value:
                found: Any = branch["then"]["properties"]
                for step in path:
                    found = found[step]
                if "oneOf" in found:  # dnd's keys or an own `{"custom": …}` (a language, since 528a87b)
                    found = next(option for option in found["oneOf"] if "enum" in option)
                return list(found.get("enum", [found["const"]] if "const" in found else []))
        raise ValueError(f"{EFFECTS_FILE}: no branch for {field} {value!r}")

    proficiency, item = defs["grant_proficiency"], defs["item_base"]
    return {
        "abilities": list(defs["ability"]["enum"]),
        "skills": then_enum(proficiency, "category", "skill", "keys", "items"),
        "damage_types": list(defs["damage"]["enum"]),
        "conditions": list(defs["condition"]["enum"]),
        "senses": list(defs["grant_sense"]["properties"]["sense"]["enum"]),
        "movements": list(defs["grant_speed"]["properties"]["movement"]["enum"]),
        "armor": then_enum(proficiency, "category", "armor", "keys", "items"),
        "weapons": then_enum(proficiency, "category", "weapon", "keys", "items"),
        "tools": then_enum(proficiency, "category", "tool", "keys", "items"),
        "languages": then_enum(proficiency, "category", "language", "keys", "items"),
        "item_base": {
            kind: then_enum(item, "kind", kind, "key") for kind in ("armor", "shield", "weapon", "ammunition")
        },
        "note_places": list(defs["grant_note"]["properties"]["place"]["enum"]),
        "bonus_targets": list(defs["grant_bonus"]["properties"]["target"]["enum"]),
        "advantage_targets": list(defs["grant_advantage"]["properties"]["on"]["enum"]),
    }


# --- effects: compendium-format.json → effects, effects.schema.json ------------


class _Effects:
    """Where `compendium-format.json` → `effects.where` allows the effects keys (`data.effects`, `data.item_base`,
    `data.magic_bonus` by category, a format-2 feature's `effects`), each checked against its `$defs` of
    `effects.schema.json` (JSON Schema 2020-12). Their problems are `EFFECT_INVALID`, but a text over its `maxLength`,
    which is `TOO_LONG` and said as homebrew's own limits (`_schema_problems`); the rules the schema can't say are the
    domain's (`effects.effects_problems`)."""

    def __init__(self, spec: dict, schema: dict) -> None:
        where: dict[str, list[str]] = spec["where"]
        self._data_keys = {
            category: tuple(
                path.removeprefix("data.") for path in where if path != FEATURE_EFFECTS and category in where[path]
            )
            for category in CATEGORIES
        }
        self._feature_categories = tuple(where[FEATURE_EFFECTS])
        unknown = {path for path in where if path != FEATURE_EFFECTS and not re.fullmatch(r"data\.[a-z_]+", path)}
        if unknown:
            raise ValueError(f"{FORMAT_FILE}: effects in places homebrew cannot check: {sorted(unknown)}")
        Draft202012Validator.check_schema(schema)
        self._validators = {
            key: Draft202012Validator({**schema, "$ref": f"#/$defs/{key}"})
            for key in {key for keys in self._data_keys.values() for key in keys}
        }

    def data_keys(self, category: str) -> tuple[str, ...]:
        return self._data_keys.get(category, ())

    def data_problems(self, category: str, data: dict) -> list[Problem]:
        return [
            problem
            for key in self.data_keys(category)
            if key in data
            for problem in self._problems(key, f"data.{key}", data[key])
        ]

    def feature_problems(self, category: str, features: Any) -> list[Problem]:
        """The `effects` of a format-2 record's features (`data.homebrew.features.<i>.effects`)."""
        found = []
        for index, feature in enumerate(features if isinstance(features, list) else ()):
            if not isinstance(feature, dict) or "effects" not in feature:
                continue
            path = f"data.homebrew.features.{index}.effects"
            if category not in self._feature_categories:
                found.append(Problem(path, "Ефекти вмінь є лише в класу, підкласу й виду", EFFECT_INVALID))
            else:
                found += self._problems("effects", path, feature["effects"])
        return found

    def _problems(self, key: str, path: str, value: Any) -> list[Problem]:
        # by path, the indexes as numbers: grants.2 before grants.10
        errors = sorted(
            self._validators[key].iter_errors(value),
            key=lambda error: [(isinstance(part, str), part) for part in error.path],
        )
        found: list[Problem] = []
        for error in errors:
            for problem in _schema_problems(error, path, EFFECT_INVALID):
                if problem not in found:
                    found.append(problem)
        return found


# --- data types of compendium-format.json -------------------------------------


def _check_int(value: Any) -> str | None:
    return None if value is None or is_int(value) else "Має бути цілим числом або null"


def _check_str(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        return "Має бути рядком або null"
    return None if value.strip() else "Порожнє значення пишіть як null"


def _check_str_lower(value: Any) -> str | None:
    message = _check_str(value)
    if message or value is None:
        return message
    return None if value == value.lower() else "Має бути малими літерами"


def _check_bool(value: Any) -> str | None:
    return None if isinstance(value, bool) else "Має бути true або false (не null)"


def _check_lower(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        return "Має бути списком рядків або null"
    if not value:
        return "Порожній список пишіть як null"
    if any(item != item.lower() for item in value):
        return "Значення мають бути малими літерами"
    return None if value == sorted(set(value)) else "Значення мають іти за абеткою й без повторів"


def _check_ability_increases(value: Any) -> str | None:
    if not isinstance(value, dict) or list(value) != list(LONG_ABILITIES):
        return "Має мати шість ключів по порядку: " + ", ".join(LONG_ABILITIES)
    if not all(score is None or is_int(score) for score in value.values()):
        return "Значення — ціле число або null"
    return None


_KIND_CHECKS: dict[str, Callable[[Any], str | None]] = {
    "int": _check_int,
    "str": _check_str,
    "str_lower": _check_str_lower,
    "bool": _check_bool,
    "lower": _check_lower,
    "ability_increases": _check_ability_increases,
}


# --- rules of mechanics-format.json -------------------------------------------


def _mechanics_checks(rules: dict) -> dict[str, Check]:
    """Checks by mechanics field, in the order their problems are listed."""
    levels, spell_levels = rules["levels"], rules["spell_levels"]
    abilities, sizes, progressions = rules["abilities"], rules["sizes"], rules["caster_progressions"]
    low_score, high_score = rules["ability_score_requirement"]["min"], rules["ability_score_requirement"]["max"]
    ability_list = ", ".join(abilities)

    def bounded(label: str, low: int, high: int, *, nullable: bool = False) -> Check:
        def check(path: str, value: Any) -> list[Problem]:
            if (nullable and value is None) or (is_int(value) and low <= value <= high):
                return []
            return [Problem(path, f"{label} має бути від {low} до {high}")]

        return check

    def rule(ok: Callable[[Any], bool], message: str) -> Check:
        return lambda path, value: [] if ok(value) else [Problem(path, message)]

    def per_level(row_ok: Callable[[Any], bool]) -> Callable[[Any], bool]:
        """Empty, or one row per class level."""
        return lambda rows: rows == [] or (isinstance(rows, list) and len(rows) == levels and all(map(row_ok, rows)))

    def slot_row(row: Any) -> bool:
        return isinstance(row, list) and len(row) == spell_levels and all(map(_non_negative, row))

    def pact_row(row: Any) -> bool:
        return _pair(row) and row[0] >= 0 and 1 <= row[1] <= spell_levels

    def optional_step(step: Any) -> bool:
        return _pair(step) and 1 <= step[0] <= levels and step[1] >= 0

    def requirement(item: Any) -> bool:
        return isinstance(item, dict) and all(
            key in abilities and is_int(score) and low_score <= score <= high_score for key, score in item.items()
        )

    def features(path: str, value: Any) -> list[Problem]:
        if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
            return [Problem(path, "Має бути списком {name, level}")]
        level = bounded("Рівень уміння", 1, levels)
        return [problem for i, item in enumerate(value) for problem in level(f"{path}.{i}.level", item.get("level"))]

    def optional_features(path: str, value: Any) -> list[Problem]:
        if not isinstance(value, dict):
            return [Problem(path, "Має бути обʼєктом {назва: [[рівень, кількість], …]}")]
        return [
            Problem(f"{path}.{name}.{i}", f"Має бути [рівень від 1 до {levels}, кількість]")
            for name, steps in value.items()
            for i, step in enumerate(steps if isinstance(steps, list) else [None])
            if not optional_step(step)
        ]

    skills = rules["skills"]

    def known_skills(path: str, names: Any) -> list[Problem]:
        if not isinstance(names, list):
            return []  # the list's shape is not this rule's
        return [
            Problem(f"{path}.{i}", f"Невідома навичка «{name}»; можна: {', '.join(skills)}")
            for i, name in enumerate(names)
            if name not in skills
        ]

    def skill_choices(path: str, value: Any) -> list[Problem]:
        if not isinstance(value, list):
            return []
        return [
            problem
            for i, choice in enumerate(value)
            if isinstance(choice, dict)
            for problem in known_skills(f"{path}.{i}.from", choice.get("from"))
        ]

    def fixed_bonuses(value: Any) -> bool:
        return isinstance(value, dict) and all(k in abilities and is_int(v) for k, v in value.items())

    fixed_message = f"Фіксовані бонуси — обʼєкт {{характеристика: число}}, характеристики з: {ability_list}"
    known = f"Має бути порожнім або мати {levels} чисел від 0, по одному на рівень"
    return {
        "hit_die": bounded("Кістка хітів", rules["hit_die"]["min"], rules["hit_die"]["max"]),
        "speed": bounded("Швидкість", rules["speed"]["min"], rules["speed"]["max"]),
        "darkvision": bounded("Темнозір", rules["darkvision"]["min"], rules["darkvision"]["max"]),
        "skill_choices": skill_choices,
        "skill_proficiencies": known_skills,
        "subclass_level": bounded("Рівень підкласу", 1, levels, nullable=True),
        "features": features,
        "optional_features": optional_features,
        "spell_slots": rule(per_level(slot_row), f"Комірки заклять: {levels} рядків по {spell_levels} чисел від 0"),
        "pact_slots": rule(
            per_level(pact_row),
            f"Комірки договору: {levels} рядків [кількість, рівень комірки від 1 до {spell_levels}]",
        ),
        "cantrips_known": rule(per_level(_non_negative), known),
        "spells_known": rule(per_level(_non_negative), known),
        "saving_throws": rule(
            lambda value: _subset(value, abilities) and bool(value),
            f"Рятівні кидки — непорожній список із: {ability_list}",
        ),
        "spellcasting_ability": rule(
            lambda value: value is None or value in abilities,
            f"Характеристика заклять — одна з: {ability_list} або null",
        ),
        "multiclass_requirements": rule(
            lambda value: isinstance(value, list) and all(map(requirement, value)),
            f"Вимоги мультикласу: характеристики з {ability_list}, значення від {low_score} до {high_score}",
        ),
        "caster_progression": rule(
            lambda value: value is None or value in progressions,
            "Тип заклинателя — один із: " + ", ".join(progressions) + " або null",
        ),
        "size": rule(
            lambda value: _subset(value, sizes) and bool(value),
            f"Розмір — непорожній список із: {', '.join(sizes)}",
        ),
        "ability_fixed": rule(fixed_bonuses, fixed_message),
        "own_ability_fixed": rule(fixed_bonuses, fixed_message),
        "ability_choice": rule(
            lambda value: value is None or (isinstance(value, dict) and _subset(value.get("from"), abilities)),
            f"Вибір бонусу — null або обʼєкт із from: список із {ability_list}",
        ),
    }


def _equipment_check(spec: dict) -> Check:
    """`starting_equipment` as dnd-sheet's `starting_equipment.parse` reads it: null or a list of groups, `{"_": […]}`
    (given) or `{"a": […], "b": […], …}` (a pick, letters in a row, at least two); every list not empty; each entry
    as `_equipment_entry` says. One problem per wrong group or entry."""
    unknown = set(EQUIPMENT_ENTRY_KINDS) - set(spec)
    if unknown:
        raise ValueError(f"{FORMAT_FILE}: background_mechanics.starting_equipment has no {sorted(unknown)}")
    kinds_of_equipment = tuple(spec["equipment_type"]["equipment_type"])

    def entries(path: str, value: Any, *, money_allowed: bool) -> list[Problem]:
        if not isinstance(value, list) or not value:
            return [Problem(path, "Має бути непорожнім списком предметів")]
        messages = [_equipment_entry(item, kinds_of_equipment, money_allowed=money_allowed) for item in value]
        return [Problem(f"{path}.{index}", message) for index, message in enumerate(messages) if message]

    def check(path: str, value: Any) -> list[Problem]:
        if value is None:
            return []
        if not isinstance(value, list):
            return [Problem(path, "Стартове спорядження — список груп")]
        found = []
        for index, group in enumerate(value):
            where = f"{path}.{index}"
            if not isinstance(group, dict) or not group:
                found.append(Problem(where, "Група — обʼєкт з «_» (без вибору) або з варіантами a, b, …"))
                continue
            keys = list(group)
            if keys == ["_"]:
                found += entries(f"{where}._", group["_"], money_allowed=True)
                continue
            expected = [chr(ord("a") + offset) for offset in range(len(keys))]
            if sorted(keys) != expected or len(keys) < 2:  # a pick is of two at least
                found.append(Problem(where, "Варіанти вибору — a, b, c… поспіль (щонайменше два), або лише «_»"))
                continue
            for key in expected:
                found += entries(f"{where}.{key}", group[key], money_allowed=False)
        return found

    return check


def _equipment_entry(item: Any, kinds_of_equipment: tuple[str, ...], *, money_allowed: bool) -> str | None:
    """What is wrong with one entry, in dnd's order, or None: exactly one of `item` (dnd's item name in lower case),
    `equipment_type` (one of `kinds_of_equipment`, `except` a list of item names), `special` (with `text_uk`: dnd
    translates no homebrew line) and `money` (only in `_`, coins ≥ 1, no other key); `quantity` 1..1000 and `text_uk`
    not blank where they are."""
    if not isinstance(item, dict):
        return "Предмет — обʼєкт {item, quantity}"
    kinds = [kind for kind in EQUIPMENT_ENTRY_KINDS if kind in item]
    if len(kinds) != 1:
        return "Має бути рівно одне з: " + ", ".join(EQUIPMENT_ENTRY_KINDS)
    kind = kinds[0]
    extra = set(item) - {kind, "quantity", "except", "text_uk"}
    if extra:
        return f"Зайві поля: {', '.join(sorted(extra))}"
    if kind == "money":
        return _money_message(item, money_allowed=money_allowed)
    quantity = item.get("quantity", 1)
    if isinstance(quantity, bool) or not isinstance(quantity, int) or not 1 <= quantity <= MAX_QUANTITY:
        return f"Кількість — ціле число від 1 до {MAX_QUANTITY}"
    return _line_message(kind, item, kinds_of_equipment)


def _money_message(item: dict, *, money_allowed: bool) -> str | None:
    coins = item["money"]
    if not money_allowed:
        return "Гроші — лише серед того, що дається без вибору («_»), не у варіанті"
    if (
        not isinstance(coins, dict)
        or not coins
        or set(coins) - set(COINS)
        or any(isinstance(n, bool) or not isinstance(n, int) or n < 1 for n in coins.values())
    ):
        return f"Гроші — {{gp: число, …}} з монет {', '.join(COINS)}, кожне число від 1"
    if set(item) != {"money"}:
        return "У грошей немає quantity, except і text_uk"
    return None


def _line_message(kind: str, item: dict, kinds_of_equipment: tuple[str, ...]) -> str | None:  # noqa: PLR0911
    text = item[kind]
    if not isinstance(text, str) or not text.strip():
        return "Не може бути порожнім"
    if kind == "item" and text != text.strip().casefold():
        return "Назва предмета — як у довіднику dnd: малими літерами, без пробілів по краях (common clothes)"
    if kind == "equipment_type" and text not in kinds_of_equipment:
        return f"Вид спорядження — один із: {', '.join(kinds_of_equipment)}"
    if "except" in item:
        names = item["except"]
        if kind != "equipment_type":
            return "Виняток (except) буває лише у виду спорядження"
        if not isinstance(names, list) or not names or not all(isinstance(n, str) and n.strip() for n in names):
            return "Виняток (except) — непорожній список назв предметів"
    if "text_uk" in item:
        if not isinstance(item["text_uk"], str) or not item["text_uk"].strip():
            return "Українська назва (text_uk) не може бути порожньою"
    elif kind == "special":
        return "Особливий предмет потребує text_uk: dnd-sheet не перекладає рядки homebrew"
    return None


def _languages_check(spec: dict, keys: list[str]) -> Callable[[dict], list[Problem]]:
    """A species' or background's languages as dnd-sheet reads them: `languages` a list of dnd's `keys` (or null);
    `languages_custom` and `languages_custom_any` null or lists of objects of exactly their keys (`OWN_LANGUAGE_KEYS`,
    `LANGUAGE_PICK_KEYS`), each field as `_language_field` says. One problem per wrong key, object or field."""
    unknown = {OWN_LANGUAGES, LANGUAGE_PICKS, "limits"} - set(spec)
    if unknown:
        raise ValueError(f"{FORMAT_FILE}: homebrew.languages has no {sorted(unknown)}")
    if not keys:
        raise ValueError(f"{EFFECTS_FILE}: no language keys")
    listed = ", ".join(keys)

    def known(path: str, value: Any) -> list[Problem]:
        if value is None:
            return []
        if not isinstance(value, list):
            return [Problem(path, "Мови — список ключів dnd (common, elvish)")]
        message = "Невідома мова «{}»: тут лише мови dnd ({}); іншу запишіть як свою мову (languages_custom)"
        return [
            Problem(f"{path}.{index}", message.format(name, listed))
            for index, name in enumerate(value)
            if name not in keys
        ]

    def objects(path: str, value: Any, shape: tuple[tuple[str, ...], tuple[str, ...]]) -> list[Problem]:
        if value is None:
            return []
        if not isinstance(value, list):
            return [Problem(path, "Має бути списком")]
        required, optional = shape
        allowed = ", ".join([*required, *(f"{key} (необовʼязково)" for key in optional)])
        found = []
        for index, item in enumerate(value):
            where = f"{path}.{index}"
            if not isinstance(item, dict) or set(item) - {*required, *optional}:
                found.append(Problem(where, f"Має бути обʼєктом лише з полями {allowed}"))
                continue
            for key in (*required, *(key for key in optional if key in item)):
                message = _language_field(key, item.get(key))
                if message:
                    code = TOO_LONG if _language_too_long(key, item.get(key)) else None
                    found.append(Problem(f"{where}.{key}", message, code))
        return found

    def check(mechanics: dict) -> list[Problem]:
        return [
            *known("mechanics.languages", mechanics.get("languages")),
            *objects(f"mechanics.{OWN_LANGUAGES}", mechanics.get(OWN_LANGUAGES), OWN_LANGUAGE_KEYS),
            *objects(f"mechanics.{LANGUAGE_PICKS}", mechanics.get(LANGUAGE_PICKS), LANGUAGE_PICK_KEYS),
        ]

    return check


def _language_field(key: str, value: Any) -> str | None:
    """What is wrong with one field of an own language or a hinted pick, or None: `count` a whole number
    1..`MAX_LANGUAGE_PICKS`; `text_en` any string (dnd never reads it, and `limits` does not name it: the book's
    English hint may be long); every other text not blank and at most `MAX_LANGUAGE_TEXT` characters once stripped."""
    if key == "text_en":
        return None if isinstance(value, str) else "Має бути рядком"
    if key == "count":
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_LANGUAGE_PICKS:
            return f"Скільки мов — ціле число від 1 до {MAX_LANGUAGE_PICKS}"
        return None
    if not isinstance(value, str) or not value.strip():
        return "Не може бути порожнім"
    if _language_too_long(key, value):
        return too_long(len(value.strip()), MAX_LANGUAGE_TEXT)
    return None


def _language_too_long(key: str, value: Any) -> bool:
    """A text of an own language or a pick (not `text_en`) past `MAX_LANGUAGE_TEXT` once stripped: a length problem,
    said and coded as homebrew's own (`limits.py`)."""
    return key not in ("text_en", "count") and isinstance(value, str) and len(value.strip()) > MAX_LANGUAGE_TEXT


def _non_negative(value: Any) -> bool:
    return is_int(value) and value >= 0


def _pair(value: Any) -> bool:
    return isinstance(value, list) and len(value) == 2 and all(map(is_int, value))


def _subset(value: Any, allowed: list[str]) -> bool:
    return isinstance(value, list) and all(item in allowed for item in value)


def _same(value: Any, expected: Any) -> bool:
    return type(value) is type(expected) and value == expected
