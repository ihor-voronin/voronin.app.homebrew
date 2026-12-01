"""`uv run python -m tools.dnd_pin [--dnd-sheet ../dnd-sheet]`: pins dnd-sheet's reference data for wave 2.

Reads a dnd-sheet checkout (read-only) and writes `src/homebrew/authoring/domain/dnd_reference.json`: the species
of `content/index/origin-mechanics.json`, the class keys of `class-mechanics.json`, and the distinct
`[name_uk | null, name_en]` of species, subclasses and spells across `content/compendium/*/`. name_uk comes from
`content/translations/`: terms (species), `subclasses/entries.json` (by the sha1 of name_en) and `spells/names.json`.
The file carries the dnd-sheet commit and is sorted throughout, so the same commit gives the same file. A checkout
with uncommitted `content/` changes is refused (the commit would not say what the data is).
"""

import argparse
import hashlib
import json
import logging
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from tools.open5e.common import REPO, write_json

logger = logging.getLogger("tools.dnd_pin")
OUTPUT = REPO / "src" / "homebrew" / "authoring" / "domain" / "dnd_reference.json"
CONTENT = Path("content")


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


def compendium_names(compendium: Path, category: str, uk_names: dict[str, str], key_of) -> list[list[str | None]]:
    """The distinct `[name_uk | None, name_en]` of the category across every book, sorted (uk-less first).

    `name_uk` comes from dnd's translation files (the compendium's own `name_uk` is null), looked up by
    `key_of(record)`; None where there is no translation."""
    found: set[tuple[str | None, str]] = set()
    for path in sorted(compendium.glob(f"*/{category}.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            en = record.get("name_en")
            if isinstance(en, str) and en.strip():
                found.add((uk_names.get(key_of(record)), en.strip()))
    return [[uk, en] for uk, en in sorted(found, key=lambda pair: (pair[0] or "", pair[1]))]


def read_index(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def build(dnd_sheet: Path, commit: str) -> dict:
    index = dnd_sheet / CONTENT / "index"
    compendium = dnd_sheet / CONTENT / "compendium"
    species = read_index(index / "origin-mechanics.json")["species"]
    terms = translations(dnd_sheet / CONTENT / "translations" / "terms" / "names.json", key_of_en=term_key)
    spell_names = translations(dnd_sheet / CONTENT / "translations" / "spells" / "names.json")
    by_name = lambda record: str(record.get("name_en", "")).strip().lower()  # noqa: E731
    by_en = lambda record: str(record.get("name_en", "")).strip()  # noqa: E731
    subclass_names = {
        item["id"]: item["name_uk"].strip()
        for item in read_index(dnd_sheet / CONTENT / "translations" / "subclasses" / "entries.json")
        if isinstance(item.get("name_uk"), str) and item["name_uk"].strip()
    }
    by_hash = lambda record: hashlib.sha1(str(record.get("name_en", "")).encode("utf-8")).hexdigest()[:10]  # noqa: E731
    return {
        "dnd_sheet_commit": commit,
        "species": {key: species[key] for key in sorted(species)},
        "names": {
            "species": compendium_names(compendium, "species", terms, by_name),
            "subclass": compendium_names(compendium, "subclass", subclass_names, by_hash),
        },
        "spells": compendium_names(compendium, "spell", spell_names, by_en),
        "classes": sorted(key.lower() for key in read_index(index / "class-mechanics.json")["classes"]),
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

    if git("status", "--porcelain", "--", str(CONTENT)):
        logger.error("%s has uncommitted changes: commit or stash them first", args.dnd_sheet / CONTENT)
        return 1
    reference = build(args.dnd_sheet, git("rev-parse", "HEAD"))
    write_json(OUTPUT, reference)
    logger.info("species %d, classes %d", len(reference["species"]), len(reference["classes"]))
    for kind, pairs in (
        ("species names", reference["names"]["species"]),
        ("subclass names", reference["names"]["subclass"]),
        ("spells", reference["spells"]),
    ):
        logger.info("%s: %d, untranslated %d", kind, len(pairs), sum(1 for uk, _ in pairs if uk is None))
    return 0


if __name__ == "__main__":
    sys.exit(main())
