"""`uv run python -m tools.dnd_pin [--dnd-sheet ../dnd-sheet]`: pins dnd-sheet's reference data for wave 2.

Reads a dnd-sheet checkout (read-only) and writes `src/homebrew/authoring/domain/dnd_reference.json`: the species of
`content/index/origin-mechanics.json`, the class keys of `class-mechanics.json`, and the distinct
`[name_uk | null, name_en]` of species, subclasses and spells across `content/compendium/*/`, with the dnd-sheet
commit. Sorted throughout, so the same commit gives the same file. A checkout with uncommitted `content/` changes is
refused (the commit would not say what the data is).
"""

import argparse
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


def compendium_names(compendium: Path, category: str) -> list[list[str | None]]:
    """The distinct `[name_uk | None, name_en]` of the category across every book, sorted (uk-less first)."""
    found: set[tuple[str | None, str]] = set()
    for path in sorted(compendium.glob(f"*/{category}.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            en, uk = record.get("name_en"), record.get("name_uk")
            if isinstance(en, str) and en.strip():
                found.add((uk.strip() if isinstance(uk, str) and uk.strip() else None, en.strip()))
    return [[uk, en] for uk, en in sorted(found, key=lambda pair: (pair[0] or "", pair[1]))]


def read_index(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def build(dnd_sheet: Path, commit: str) -> dict:
    index = dnd_sheet / CONTENT / "index"
    compendium = dnd_sheet / CONTENT / "compendium"
    species = read_index(index / "origin-mechanics.json")["species"]
    return {
        "dnd_sheet_commit": commit,
        "species": {key: species[key] for key in sorted(species)},
        "names": {
            "species": compendium_names(compendium, "species"),
            "subclass": compendium_names(compendium, "subclass"),
        },
        "spells": compendium_names(compendium, "spell"),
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
    logger.info(
        "species %d, spells %d, classes %d",
        len(reference["species"]),
        len(reference["spells"]),
        len(reference["classes"]),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
