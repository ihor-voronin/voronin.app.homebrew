"""`uv run python -m tools.open5e.dnd [--dnd-sheet ../dnd-sheet]`: pins dnd-sheet's English names for the mapper.

Reads `content/compendium/*/<kind>.jsonl` (spell, item, feat) and `content/index/origin-mechanics.json`
(`backgrounds`) of a dnd-sheet checkout (read-only) and writes `tools/open5e/dnd_names/names.json`: the distinct
`name_en` per kind (spell, item, feat, background), sorted, with the dnd-sheet commit they come from, so the mapper
works without the sibling repo. A checkout with uncommitted changes to those files is refused (the commit would not
say what the names are).
"""

import argparse
import json
import logging
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from tools.open5e.common import DND_NAMES, PINNED_NAME_KINDS, REPO, write_json

logger = logging.getLogger("tools.open5e.dnd")
COMPENDIUM = Path("content") / "compendium"
ORIGIN_MECHANICS = Path("content") / "index" / "origin-mechanics.json"
#: The kinds whose names are in the compendium; backgrounds are in the origin mechanics only.
COMPENDIUM_KINDS = tuple(kind for kind in PINNED_NAME_KINDS if kind != "background")


def compendium_names(compendium: Path) -> dict[str, list[str]]:
    """The distinct English names per kind across every source of the compendium, sorted."""
    names: dict[str, set[str]] = {category: set() for category in COMPENDIUM_KINDS}
    for category, found in names.items():
        for path in sorted(compendium.glob(f"*/{category}.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    name = json.loads(line).get("name_en")
                    if isinstance(name, str) and name.strip():
                        found.add(name.strip())
    return {category: sorted(found) for category, found in names.items()}


def background_names(origin_mechanics: Path) -> list[str]:
    """The distinct English names of dnd-sheet's backgrounds (`backgrounds.*.name_en`), sorted."""
    content = json.loads(origin_mechanics.read_text(encoding="utf-8"))
    found = {
        record["name_en"].strip()
        for record in content["backgrounds"].values()
        if isinstance(record.get("name_en"), str) and record["name_en"].strip()
    }
    return sorted(found)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.open5e.dnd", description=__doc__.split("\n")[0])
    parser.add_argument("--dnd-sheet", type=Path, default=REPO.parent / "dnd-sheet", help="a dnd-sheet checkout")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    def git(*command: str) -> str:
        return subprocess.run(
            ["git", "-C", str(args.dnd_sheet), *command], check=True, capture_output=True, text=True
        ).stdout.strip()

    for path in (COMPENDIUM, ORIGIN_MECHANICS):
        if git("status", "--porcelain", "--", path.as_posix()):
            logger.error("%s has uncommitted changes: commit or stash them first", args.dnd_sheet / path)
            return 1
    names = compendium_names(args.dnd_sheet / COMPENDIUM)
    names["background"] = background_names(args.dnd_sheet / ORIGIN_MECHANICS)
    source = f"{COMPENDIUM.as_posix()}, {ORIGIN_MECHANICS.as_posix()} (backgrounds)"
    write_json(DND_NAMES, {"dnd_sheet_commit": git("rev-parse", "HEAD"), "source": source, **names})
    logger.info("%s", ", ".join(f"{category} {len(found)}" for category, found in names.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
