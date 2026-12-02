"""`uv run python -m tools.dnd_pin [--dnd-sheet ../dnd-sheet]`: pins dnd-sheet's reference data for wave 2.

Reads a dnd-sheet checkout (read-only) and writes `src/homebrew/authoring/domain/dnd_reference.json`: the species
of `content/index/origin-mechanics.json`, the class keys of `class-mechanics.json`, and the distinct
`[name_uk | null, name_en]` of species, subclasses, feats, items, backgrounds and spells across
`content/compendium/*/` (backgrounds also from `origin-mechanics.json`: the wizard's list). name_uk comes from
`content/translations/`: terms (species), `subclasses/entries.json` and `backgrounds/names.json` (by the sha1 of
name_en), `feats/names.json` (by name_en), `items/names-*.json` (by the record's id) and `spells/names.json`.
`labels` holds the Ukrainian labels dnd's editor shows (`frontend/src/labels.ts`, item names of the PHB/basic rules).
The file carries the dnd-sheet commit and is sorted throughout, so the same commit gives the same file. A checkout
with uncommitted `content/` or `frontend/src/labels.ts` changes is refused (the commit would not say what the data is).
"""

import argparse
import hashlib
import json
import logging
import re
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from tools.open5e.common import REPO, write_json

logger = logging.getLogger("tools.dnd_pin")
OUTPUT = REPO / "src" / "homebrew" / "authoring" / "domain" / "dnd_reference.json"
CONTENT = Path("content")
LABELS_TS = Path("frontend") / "src" / "labels.ts"
#: The `labels.ts` constants the editor's pickers use, by the name they get in `labels`.
LABEL_CONSTANTS = {
    "abilities": "ABILITY_LABELS",
    "skills": "SKILL_LABELS",
    "languages": "LANGUAGE_LABELS",
    "proficiency": "PROFICIENCY_VALUE_LABELS",
    "tools": "TOOL_LABELS",
    "damage_types": "DAMAGE_TYPE_LABELS",
}
#: Item names come from these books' ids (`<book>/item/<slug>`), the later overriding the earlier: the weapons and
#: armor are only in the basic rules, the ammunition and tools in the PHB.
ITEM_BOOKS = ("basic-rules-2014", "phb-2014")
_CONSTANT_START = "export const "
_CONSTANT_END = ": Record<string, string> = {"
_ENTRY = re.compile(r'^\s*(?:"(?P<quoted>[^"]+)"|(?P<bare>[A-Za-z_][A-Za-z0-9_]*)):\s*"(?P<value>[^"]*)",?\s*$')


def translations(path: Path, *, key_of_en=lambda en: en) -> dict[str, str]:
    """`{key: name_uk}` of a translation file (a list of `{id, en, name_uk}`); empty translations are left out."""
    found: dict[str, str] = {}
    for item in json.loads(path.read_text(encoding="utf-8")):
        uk = item.get("name_uk")
        if isinstance(uk, str) and uk.strip() and isinstance(item.get("en"), str):
            found[key_of_en(item["en"])] = uk.strip()
    return found


def term_key(en: str) -> str:
    """A terms key: the last line of `en` (a leading `// comment` block is dropped), stripped."""
    return en.strip().splitlines()[-1].strip()


def compendium_records(compendium: Path, category: str) -> list[dict]:
    """The category's records across every book (`content/compendium/*/<category>.jsonl`)."""
    return [
        json.loads(line)
        for path in sorted(compendium.glob(f"*/{category}.jsonl"))
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def name_pairs(records: list[dict], uk_names: dict[str, str], key_of) -> list[list[str | None]]:
    """The distinct `[name_uk | None, name_en]` of `records`, sorted (uk-less first).

    `name_uk` comes from dnd's translation files (the compendium's own `name_uk` is null), looked up by
    `key_of(record)`; None where there is no translation."""
    found: set[tuple[str | None, str]] = set()
    for record in records:
        en = record.get("name_en")
        if isinstance(en, str) and en.strip():
            found.add((uk_names.get(key_of(record)), en.strip()))
    return [[uk, en] for uk, en in sorted(found, key=lambda pair: (pair[0] or "", pair[1]))]


def compendium_names(compendium: Path, category: str, uk_names: dict[str, str], key_of) -> list[list[str | None]]:
    """`name_pairs` of the category across every book."""
    return name_pairs(compendium_records(compendium, category), uk_names, key_of)


def names_by_id(path: Path) -> dict[str, str]:
    """`{id: name_uk}` of a translation file of `{id, name_uk}` rows; empty translations are left out."""
    return {
        item["id"]: item["name_uk"].strip()
        for item in json.loads(path.read_text(encoding="utf-8"))
        if isinstance(item.get("name_uk"), str) and item["name_uk"].strip()
    }


def ts_labels(text: str, name: str) -> dict[str, str]:
    """`{key: label}` of `export const <name>: Record<string, string> = {…};` in a TypeScript file (one entry per line,
    string literals only); a constant that is not there, or has a line it cannot read, is an error."""
    start = text.find(_CONSTANT_START + name + _CONSTANT_END)
    end = text.find("\n};", start)
    found = text[start:end] if start >= 0 and end > start else None
    if found is None:
        raise ValueError(f"labels.ts: no constant {name}")
    labels: dict[str, str] = {}
    for line in found.splitlines()[1:]:
        entry = _ENTRY.match(line)
        if entry is None:
            raise ValueError(f"labels.ts {name}: cannot read {line!r}")
        labels[entry["quoted"] or entry["bare"]] = entry["value"]
    return labels


def item_names(items: Path) -> dict[str, str]:
    """`{slug: name_uk}` of the items of `ITEM_BOOKS` in `translations/items/names-*.json`."""
    found: dict[str, str] = {}
    rows = [row for path in sorted(items.glob("names-*.json")) for row in json.loads(path.read_text("utf-8"))["items"]]
    for book in ITEM_BOOKS:
        for row in rows:
            row_book, _, slug = row["id"].partition("/item/")
            if row_book == book and isinstance(row.get("name_uk"), str) and row["name_uk"].strip():
                found[slug] = row["name_uk"].strip()
    return dict(sorted(found.items()))


def labels(dnd_sheet: Path) -> dict:
    """What dnd's screens call things: the `labels.ts` constants (`LABEL_CONSTANTS`) and the item names."""
    text = (dnd_sheet / LABELS_TS).read_text(encoding="utf-8")
    found: dict = {name: ts_labels(text, constant) for name, constant in LABEL_CONSTANTS.items()}
    found["items"] = item_names(dnd_sheet / CONTENT / "translations" / "items")
    return found


def read_index(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def build(dnd_sheet: Path, commit: str) -> dict:
    index = dnd_sheet / CONTENT / "index"
    compendium = dnd_sheet / CONTENT / "compendium"
    origin = read_index(index / "origin-mechanics.json")
    species = origin["species"]
    terms = translations(dnd_sheet / CONTENT / "translations" / "terms" / "names.json", key_of_en=term_key)
    spell_names = translations(dnd_sheet / CONTENT / "translations" / "spells" / "names.json")
    by_name = lambda record: str(record.get("name_en", "")).strip().lower()  # noqa: E731
    by_en = lambda record: str(record.get("name_en", "")).strip()  # noqa: E731
    subclass_names = names_by_id(dnd_sheet / CONTENT / "translations" / "subclasses" / "entries.json")
    background_names = names_by_id(dnd_sheet / CONTENT / "translations" / "backgrounds" / "names.json")
    backgrounds = [*compendium_records(compendium, "background"), *origin["backgrounds"].values()]
    by_hash = lambda record: hashlib.sha1(str(record.get("name_en", "")).encode("utf-8")).hexdigest()[:10]  # noqa: E731
    feat_names = translations(dnd_sheet / CONTENT / "translations" / "feats" / "names.json")
    item_uk = {
        row["id"]: row["name_uk"].strip()
        for path in sorted((dnd_sheet / CONTENT / "translations" / "items").glob("names-*.json"))
        for row in json.loads(path.read_text("utf-8"))["items"]
        if isinstance(row.get("name_uk"), str) and row["name_uk"].strip()
    }
    by_id = lambda record: str(record.get("id", ""))  # noqa: E731
    return {
        "dnd_sheet_commit": commit,
        "species": {key: species[key] for key in sorted(species)},
        "names": {
            "species": compendium_names(compendium, "species", terms, by_name),
            "subclass": compendium_names(compendium, "subclass", subclass_names, by_hash),
            "feat": compendium_names(compendium, "feat", feat_names, by_en),
            "item": compendium_names(compendium, "item", item_uk, by_id),
            "background": name_pairs(backgrounds, background_names, by_hash),
        },
        "spells": compendium_names(compendium, "spell", spell_names, by_en),
        "classes": sorted(key.lower() for key in read_index(index / "class-mechanics.json")["classes"]),
        "labels": labels(dnd_sheet),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.dnd_pin", description=__doc__.split("\n")[0])
    parser.add_argument("--dnd-sheet", type=Path, default=REPO.parent / "dnd-sheet", help="a dnd-sheet checkout")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    def git(*command: str) -> str:
        return subprocess.run(
            ["git", "-C", str(args.dnd_sheet), *command], check=True, capture_output=True, text=True
        ).stdout.strip()

    if git("status", "--porcelain", "--", str(CONTENT), str(LABELS_TS)):
        logger.error("%s or %s has uncommitted changes: commit or stash them first", CONTENT, LABELS_TS)
        return 1
    reference = build(args.dnd_sheet, git("rev-parse", "HEAD"))
    write_json(OUTPUT, reference)
    logger.info("species %d, classes %d", len(reference["species"]), len(reference["classes"]))
    for kind, pairs in (
        ("species names", reference["names"]["species"]),
        ("subclass names", reference["names"]["subclass"]),
        ("background names", reference["names"]["background"]),
        ("spells", reference["spells"]),
    ):
        logger.info("%s: %d, untranslated %d", kind, len(pairs), sum(1 for uk, _ in pairs if uk is None))
    return 0


if __name__ == "__main__":
    sys.exit(main())
