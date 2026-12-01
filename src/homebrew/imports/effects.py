"""The effects overlay of a batch: what each record grants, in `<doc>-NNN.effects.json` next to `<doc>-NNN.uk.json`
(and `<doc>-NNN.en.json`). `tools.effects.parse` writes it from the English batch, agents complete it and
`tools.effects.check` holds it to the English text; the import (`homebrew.imports.open5e`) merges it into the
Ukrainian draft of the same `source_key` before anything else, and the checker merges it the same way (`merge`).

    {"notes": [str]?, "records": [{"source_key", "item_base"?, "magic_bonus"?, "effects"?,
                                   "features"?: [{"name", "level", "index", "effects"}], "coverage", "notes": [str]}]}

- `item_base`, `magic_bonus`, `effects` go to the draft's `data`.
- A feature's `effects` go to the draft's feature at `index` (its position in the record's `features`, from 0), whose
  level must be `level`. The English and the Ukrainian batch have the same features in the same order (the
  translation keeps them; the checker verifies it), but not the same names: `name` is the English one, matched by
  the checker against the English batch, never by the import (which sees only the Ukrainian batch).
- `coverage` and `notes` are for the people completing the overlay: nothing merges them. A record with only those
  merges nothing.
- A wave-1 homebrew spell is `{"open5e": <source_key>}` anywhere in an `effects` (`spell`, `choose.from`,
  `by_level`): `resolve_spells` makes it `{"homebrew": <entry id>}`, as for a subclass's spells.

A record that names a value the draft already has differently (a translator's own `effects`, say) is refused, not
overwritten. Merging the same overlay into the same draft always gives the same draft, so a re-run is `unchanged`
and only a record whose overlay changed gets a new version."""

import copy
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

#: The overlay file of a batch: `<doc>-NNN.effects.json` next to `<doc>-NNN.uk.json` or `<doc>-NNN.en.json`.
OVERLAY_SUFFIX = ".effects.json"
BATCH_SUFFIXES = (".uk.json", ".en.json")
FILE_FIELDS = frozenset({"records", "notes"})
RECORD_FIELDS = frozenset({"source_key", "item_base", "magic_bonus", "effects", "features", "coverage", "notes"})
FEATURE_FIELDS = frozenset({"name", "level", "index", "effects"})
#: What a record puts in the draft's `data`.
DATA_FIELDS = ("item_base", "magic_bonus", "effects")
#: Where a rejection says the reason comes from.
WHERE = "оверлей ефектів"
NOT_IN_BATCH = f"{WHERE}: запису з таким source_key немає в пакеті"


@dataclass(frozen=True)
class Overlay:
    """An overlay file's records by `source_key`; `broken`: the keys it cannot give one record for (a key twice),
    with the reason."""

    records: dict[str, dict] = field(default_factory=dict)
    broken: dict[str, str] = field(default_factory=dict)

    def keys(self) -> set[str]:
        return {*self.records, *self.broken}


def overlay_path(batch: Path) -> Path:
    """`<doc>-NNN.effects.json` of the batch `<doc>-NNN.uk.json` (or `.en.json`)."""
    for suffix in BATCH_SUFFIXES:
        if batch.name.endswith(suffix):
            return batch.with_name(batch.name[: -len(suffix)] + OVERLAY_SUFFIX)
    raise ValueError(f"{batch}: not a batch (*{' or *'.join(BATCH_SUFFIXES)})")


def read_overlay(path: Path) -> Overlay | None:
    """The overlay file at `path` (UTF-8, a BOM is fine), None when there is none; `ValueError` when it is no
    overlay."""
    if not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(str(error)) from None
    return parse_overlay(raw)


def parse_overlay(raw: object) -> Overlay:
    """The overlay of a file's JSON; `ValueError` when the file is not one: not `{"records": [...]}`, an unknown
    field, a record that is no object or has no `source_key`. A key given twice is `broken` (neither is merged)."""
    if not isinstance(raw, dict) or not isinstance(raw.get("records"), list):
        raise ValueError('очікується {"records": [...]}')
    _known(raw, FILE_FIELDS, "файл")
    notes = raw.get("notes", [])
    if not isinstance(notes, list) or not all(isinstance(note, str) for note in notes):
        raise ValueError("notes: має бути списком рядків")
    overlay = Overlay()
    for index, record in enumerate(raw["records"]):
        key = record.get("source_key") if isinstance(record, dict) else None
        if not isinstance(key, str) or not key.strip():
            raise ValueError(f"records.{index}: має бути обʼєктом з непорожнім source_key")
        if key in overlay.records or key in overlay.broken:
            overlay.records.pop(key, None)
            overlay.broken[key] = f"{WHERE}: source_key {key} повторюється"
        else:
            overlay.records[key] = record
    return overlay


def merge(raw: object, overlay: dict) -> object:
    """A copy of the batch record `raw` with the overlay record merged into its draft (see the module); `ValueError`
    says what does not fit: an unknown field, a feature that is not the draft's (`index` out of range or another
    level), a value the draft already has differently. A record with nothing to merge gives `raw` back."""
    _known(overlay, RECORD_FIELDS, WHERE)
    features = overlay.get("features", [])
    if not isinstance(features, list):
        raise ValueError(f"{WHERE}: features має бути списком")
    if not features and not any(name in overlay for name in DATA_FIELDS):
        return raw
    record = copy.deepcopy(raw)
    draft = record.get("draft") if isinstance(record, dict) else None
    if not isinstance(draft, dict):
        raise ValueError(f"{WHERE}: у запису немає чернетки, куди його записати")
    for name in DATA_FIELDS:
        if name in overlay:
            data = draft.get("data")
            if not isinstance(data, dict):
                raise ValueError(f"{WHERE}: у чернетки немає data, куди записати {name}")
            _put(data, name, overlay[name], f"data.{name}")
    if features:
        _merge_features(draft, features)
    return record


def resolve_spells(
    draft: object, entry_of: Callable[[str], str | None], kind_of: Callable[[str], str | None] | None = None
) -> None:
    """Makes every wave-1 spell `{"open5e": key}` of the draft's effects (`data.effects`, `features.<i>.effects`)
    `{"homebrew": <id>}`, in place, by `entry_of` (a source key → its entry's id, None when there is none);
    `ValueError` naming the place for a key it does not know or, with `kind_of` (a source key → its entry's
    category), for a key whose entry is no spell."""
    if not isinstance(draft, dict):
        return
    data = draft.get("data")
    if isinstance(data, dict) and "effects" in data:
        data["effects"] = _resolved(data["effects"], entry_of, kind_of, "data.effects")
    features = draft.get("features")
    for index, feature in enumerate(features if isinstance(features, list) else ()):
        if isinstance(feature, dict) and "effects" in feature:
            feature["effects"] = _resolved(feature["effects"], entry_of, kind_of, f"features.{index}.effects")


def is_open5e_ref(value: object) -> bool:
    """A wave-1 spell named by its Open5e key: `{"open5e": "<source_key>"}`."""
    return isinstance(value, dict) and set(value) == {"open5e"} and isinstance(value["open5e"], str)


def require_entry(entry_of: Callable[[str], str | None], key: str, where: str) -> str:
    """The id of the entry of `key`; `ValueError` at `where` when there is none."""
    found = entry_of(key)
    if found is None:
        raise ValueError(f"{where}: запису {key} немає ні на сайті, ні серед прийнятих записів цього запуску")
    return found


def _merge_features(draft: dict, features: list) -> None:
    targets = draft.get("features")
    if not isinstance(targets, list):
        raise ValueError(f"{WHERE}: у чернетки немає features")
    taken: set[int] = set()
    for n, feature in enumerate(features):
        where = f"{WHERE}: features.{n}"
        if not isinstance(feature, dict):
            raise ValueError(f"{where}: має бути обʼєктом {{name, level, index, effects}}")
        missing = sorted(FEATURE_FIELDS - set(feature))
        if missing:
            raise ValueError(f"{where}: бракує полів {', '.join(missing)}")
        _known(feature, FEATURE_FIELDS, where)
        index, level = feature["index"], feature["level"]
        if not _is_int(index) or not _is_int(level):
            raise ValueError(f"{where}: index і level мають бути цілими числами")
        if index in taken:
            raise ValueError(f"{where}: риса #{index} уже має ефекти цього запису")
        taken.add(index)
        if not 0 <= index < len(targets) or not isinstance(targets[index], dict):
            raise ValueError(f"{where}: у чернетки немає риси #{index} ({feature['name']!r}, рівень {level})")
        target = targets[index]
        if target.get("level") != level:
            raise ValueError(
                f"{where}: риса #{index} ({feature['name']!r}) має рівень {level}, а в чернетці {target.get('level')}"
            )
        _put(target, "effects", feature["effects"], f"features.{index}.effects")


def _put(target: dict, name: str, value: object, where: str) -> None:
    if target.get(name) not in (None, value):
        raise ValueError(f"{WHERE}: {where}: чернетка вже має інше значення")
    target[name] = copy.deepcopy(value)


def _resolved(
    value: object, entry_of: Callable[[str], str | None], kind_of: Callable[[str], str | None] | None, where: str
) -> object:
    if is_open5e_ref(value):
        key = value["open5e"]  # type: ignore[index]
        found = require_entry(entry_of, key, where)
        kind = None if kind_of is None else kind_of(key)
        if kind_of is not None and kind != "spell":
            raise ValueError(f"{where}: запис {key} не заклинання, а {kind}")
        return {"homebrew": found}
    if isinstance(value, dict):
        return {key: _resolved(item, entry_of, kind_of, f"{where}.{key}") for key, item in value.items()}
    if isinstance(value, list):
        return [_resolved(item, entry_of, kind_of, f"{where}.{index}") for index, item in enumerate(value)]
    return value


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _known(obj: dict, allowed: frozenset[str], where: str) -> None:
    unknown = sorted(str(key) for key in obj if key not in allowed)
    if unknown:
        raise ValueError(f"{where}: невідомі поля {', '.join(unknown)}")
