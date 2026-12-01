"""`uv run python -m tools.open5e.dnd [--dnd-sheet ../dnd-sheet]`: pins dnd-sheet's English names for the mapper.

Reads `content/compendium/*/<kind>.jsonl` of a dnd-sheet checkout (read-only) and writes
`tools/open5e/dnd_names/names.json`: the distinct `name_en` per kind (spell, item, feat), sorted, with the dnd-sheet
commit they come from, so the mapper works without the sibling repo. A checkout with uncommitted compendium changes
is refused (the commit would not say what the names are).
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


def compendium_names(compendium: Path) -> dict[str, list[str]]:
    """The distinct English names per kind across every source of the compendium, sorted."""
    names: dict[str, set[str]] = {category: set() for category in PINNED_NAME_KINDS}
    for category, found in names.items():
        for path in sorted(compendium.glob(f"*/{category}.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    name = json.loads(line).get("name_en")
                    if isinstance(name, str) and name.strip():
                        found.add(name.strip())
    return {category: sorted(found) for category, found in names.items()}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.open5e.dnd", description=__doc__.split("\n")[0])
    parser.add_argument("--dnd-sheet", type=Path, default=REPO.parent / "dnd-sheet", help="a dnd-sheet checkout")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    def git(*command: str) -> str:
        return subprocess.run(
            ["git", "-C", str(args.dnd_sheet), *command], check=True, capture_output=True, text=True
        ).stdout.strip()

    if git("status", "--porcelain", "--", str(COMPENDIUM)):
        logger.error("%s has uncommitted changes: commit or stash them first", args.dnd_sheet / COMPENDIUM)
        return 1
    names = compendium_names(args.dnd_sheet / COMPENDIUM)
    write_json(DND_NAMES, {"dnd_sheet_commit": git("rev-parse", "HEAD"), "source": "content/compendium", **names})
    logger.info("%s", ", ".join(f"{category} {len(found)}" for category, found in names.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
