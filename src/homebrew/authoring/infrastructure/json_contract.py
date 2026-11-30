"""`FormatContract` from dnd-sheet's contract files (`<repo>/contract`): the entry JSON schema with homebrew's
overlay, the category `data` types of `compendium-format.json`, the mechanics fields and `rules` bounds of
`mechanics-format.json`. Messages are for the author, in Ukrainian."""

import copy
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from jsonschema import Draft7Validator, ValidationError

from homebrew.authoring.domain.build import CATEGORIES, SOURCE_ID
from homebrew.authoring.domain.contract import Problem

SCHEMA_FILE = "compendium-entry.schema.json"
FORMAT_FILE = "compendium-format.json"
MECHANICS_FILE = "mechanics-format.json"
OVERLAY_FILE = "homebrew-overlay.json"

LONG_ABILITIES = ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")
MECHANICS_CONSTANTS = {"source_id": SOURCE_ID, "edition": "classic", "srd": False, "basic_rules": False}
_ENTRY_ID = re.compile(r"homebrew/(?P<category>[a-z]+)/hb-[a-z2-7]{10}")
_TYPE_NAMES = {
    "string": "рядок",
    "integer": "ціле число",
    "number": "число",
    "boolean": "true або false",
    "object": "обʼєкт",
    "array": "список",
    "null": "null",
}

Check = Callable[[str, Any], list[Problem]]


def repo_contract_dir() -> Path:
    """`<repo>/contract` of a source checkout (`src/homebrew/...` lives beside it)."""
    return Path(__file__).resolve().parents[4] / "contract"


class JsonFormatContract:
    def __init__(self, schema: dict, format_spec: dict, mechanics_spec: dict) -> None:
        self._validator = Draft7Validator(schema)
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
        self._rules: dict[str, Any] = mechanics_spec["rules"]
        self._mechanics_checks = _mechanics_checks(self._rules)

    @classmethod
    def load(cls, directory: Path) -> "JsonFormatContract":
        def read(name: str) -> dict:
            return json.loads((directory / name).read_text(encoding="utf-8"))

        schema = apply_overlay(read(SCHEMA_FILE), read(OVERLAY_FILE))
        return cls(schema, read(FORMAT_FILE), read(MECHANICS_FILE))

    def problems(self, category: str, compendium: dict, mechanics: dict | None) -> list[Problem]:
        if category not in CATEGORIES:
            return [Problem("category", f"Категорія «{category}» не підтримується; можна: {', '.join(CATEGORIES)}")]
        found = [problem for error in self._schema_errors(compendium) for problem in _schema_problems(error)]
        if not isinstance(compendium, dict):
            return found
        found += _identity_problems(category, compendium)
        found += self._data_problems(category, compendium)
        found += self._mechanics_problems(category, mechanics, compendium.get("name_en"))
        return found

    # --- compendium record --------------------------------------------------

    def _schema_errors(self, compendium: Any) -> list[ValidationError]:
        return sorted(self._validator.iter_errors(compendium), key=lambda error: [str(p) for p in error.path])

    def _data_problems(self, category: str, compendium: dict) -> list[Problem]:
        if "data" not in compendium:
            return [Problem("data", "Немає поля data")]
        data = compendium["data"]
        if not isinstance(data, dict):
            return []  # the schema already says so
        kinds = self._data_kinds[category]
        found = [
            Problem(f"data.{key}", "Невідоме поле: у форматі категорії його немає")
            for key in data
            if key not in kinds and key != "homebrew"
        ]
        if "homebrew" in data and not isinstance(data["homebrew"], dict):
            found.append(Problem("data.homebrew", "Має бути обʼєктом"))
        for key, kind in kinds.items():
            if key not in data:
                found.append(Problem(f"data.{key}", "Немає поля; невідоме значення пишіть як null"))
                continue
            message = _KIND_CHECKS[kind](data[key]) or self._data_bound(category, key, data[key])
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
        if (category, key) in bounds and _is_int(value):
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
        found += [
            Problem(f"mechanics.{key}", "Невідоме поле: у форматі механік dnd-sheet його немає")
            for key in mechanics
            if key not in expected
        ]
        for key, value in MECHANICS_CONSTANTS.items():
            if key in mechanics and not _same(mechanics[key], value):
                found.append(Problem(f"mechanics.{key}", f"Має бути {json.dumps(value)}"))
        if "name_en" in mechanics and mechanics["name_en"] != name_en:
            found.append(Problem("mechanics.name_en", "Має збігатися з name_en запису довідника"))
        for key, check in self._mechanics_checks.items():
            if key in mechanics and key in expected:
                found += check(f"mechanics.{key}", mechanics[key])
        return found


def apply_overlay(schema: dict, overlay: dict) -> dict:
    """The entry schema with `homebrew-overlay.json`: one more `license` value, nothing else."""
    extra = sorted(set(overlay) - {"$comment", "license"})
    if extra:
        raise ValueError(f"{OVERLAY_FILE} may add only `license`, found {extra}")
    schema = copy.deepcopy(schema)
    licenses = schema["properties"]["license"]["enum"]
    if overlay["license"] not in licenses:
        licenses.append(overlay["license"])
    return schema


def _identity_problems(category: str, compendium: dict) -> list[Problem]:
    found = []
    if compendium.get("category") != category:
        found.append(Problem("category", f"Категорія запису має бути «{category}»"))
    match = _ENTRY_ID.fullmatch(str(compendium.get("id", "")))
    if not match or match["category"] != category:
        found.append(Problem("id", f"Id має бути homebrew/{category}/hb-… (10 символів a-z, 2-7)"))
    name_uk = compendium.get("name_uk")
    if not isinstance(name_uk, str) or not name_uk.strip():
        found.append(Problem("name_uk", "Назва українською не може бути порожньою"))
    return found


def _schema_problems(error: ValidationError) -> list[Problem]:
    path = ".".join(str(part) for part in error.absolute_path)
    instance = error.instance
    if error.validator == "required":
        return [
            Problem(_join(path, key), "Немає обовʼязкового поля")
            for key in error.validator_value
            if key not in instance
        ]
    if error.validator == "additionalProperties":
        known = error.schema.get("properties", {})
        return [
            Problem(_join(path, key), "Зайве поле: формат dnd-sheet його не знає")
            for key in instance
            if key not in known
        ]
    return [Problem(path, _schema_message(error))]


def _schema_message(error: ValidationError) -> str:
    value = error.validator_value
    if error.validator == "type":
        types = [value] if isinstance(value, str) else value
        return "Неправильний тип: очікується " + " або ".join(_TYPE_NAMES.get(name, name) for name in types)
    if error.validator == "enum":
        return "Недопустиме значення; можна: " + ", ".join(str(item) for item in value)
    if error.validator == "const":
        return f"Має бути «{value}»"
    if error.validator == "minLength":
        return "Не може бути порожнім"
    if error.validator == "pattern":
        return "Неправильний формат"
    return f"Не відповідає формату ({error.validator})"


def _join(path: str, key: str) -> str:
    return f"{path}.{key}" if path else key


# --- data types of compendium-format.json -------------------------------------


def _check_int(value: Any) -> str | None:
    return None if value is None or _is_int(value) else "Має бути цілим числом або null"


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
    if not all(score is None or _is_int(score) for score in value.values()):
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
            if (nullable and value is None) or (_is_int(value) and low <= value <= high):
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
            key in abilities and _is_int(score) and low_score <= score <= high_score for key, score in item.items()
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

    known = f"Має бути порожнім або мати {levels} чисел від 0, по одному на рівень"
    return {
        "hit_die": bounded("Кістка хітів", rules["hit_die"]["min"], rules["hit_die"]["max"]),
        "speed": bounded("Швидкість", rules["speed"]["min"], rules["speed"]["max"]),
        "darkvision": bounded("Темнозір", rules["darkvision"]["min"], rules["darkvision"]["max"]),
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
        "ability_fixed": rule(
            lambda value: isinstance(value, dict) and all(k in abilities and _is_int(v) for k, v in value.items()),
            f"Фіксовані бонуси — обʼєкт {{характеристика: число}}, характеристики з: {ability_list}",
        ),
        "ability_choice": rule(
            lambda value: value is None or (isinstance(value, dict) and _subset(value.get("from"), abilities)),
            f"Вибір бонусу — null або обʼєкт із from: список із {ability_list}",
        ),
    }


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _non_negative(value: Any) -> bool:
    return _is_int(value) and value >= 0


def _pair(value: Any) -> bool:
    return isinstance(value, list) and len(value) == 2 and all(map(_is_int, value))


def _subset(value: Any, allowed: list[str]) -> bool:
    return isinstance(value, list) and all(item in allowed for item in value)


def _same(value: Any, expected: Any) -> bool:
    return type(value) is type(expected) and value == expected
