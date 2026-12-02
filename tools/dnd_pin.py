"""`uv run python -m tools.dnd_pin [--dnd-sheet ../dnd-sheet] [--commit <sha>]`: pins dnd-sheet's reference data.

Reads `contract/dnd-reference.json` of a dnd-sheet checkout (read-only; dnd generates it from its own content and a
dnd test keeps it current on every main commit, so it needs no git-crypt key) and writes
`src/homebrew/authoring/domain/dnd_reference.json`: the same data (`species` of the origin mechanics, `names`
{species, subclass, feat, item, background} as `[name_uk | null, name_en]`, `spells`, `classes`, `labels`) with
`dnd_sheet_commit` first: the commit of the checkout, or `--commit` (then the path need not be a git checkout).
A checkout whose `contract/dnd-reference.json` has uncommitted changes is refused (the commit would not say what
the data is).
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
#: dnd's reference data, in the shape of `OUTPUT` without the commit (dnd-sheet 30fd265).
REFERENCE = Path("contract") / "dnd-reference.json"
#: The parts of the reference, in the order the pin writes them.
PARTS = ("species", "names", "spells", "classes", "labels")


def read_reference(dnd_sheet: Path) -> dict:
    """dnd's `contract/dnd-reference.json`; one without a part of `PARTS` is an error."""
    reference = json.loads((dnd_sheet / REFERENCE).read_text(encoding="utf-8"))
    missing = [part for part in PARTS if part not in reference]
    if missing:
        raise ValueError(f"{REFERENCE.as_posix()}: no {', '.join(missing)}")
    return reference


def build(dnd_sheet: Path, commit: str) -> dict:
    """The pin: the commit, then dnd's reference as it is."""
    reference = read_reference(dnd_sheet)
    return {"dnd_sheet_commit": commit, **{part: reference[part] for part in PARTS}}


def reference_commit(dnd_sheet: Path, commit: str | None) -> str | None:
    """`commit` when given; else the checkout's HEAD, or None (logged) when its reference has uncommitted changes."""
    if commit is not None:
        return commit

    def git(*command: str) -> str:
        return subprocess.run(
            ["git", "-C", str(dnd_sheet), *command], check=True, capture_output=True, text=True
        ).stdout.strip()

    if git("status", "--porcelain", "--", REFERENCE.as_posix()):
        logger.error("%s has uncommitted changes: commit or stash them first", dnd_sheet / REFERENCE)
        return None
    return git("rev-parse", "HEAD")


def arguments(prog: str, description: str, argv: Sequence[str] | None) -> argparse.Namespace:
    """`--dnd-sheet` (a checkout, default `../dnd-sheet`) and `--commit`."""
    parser = argparse.ArgumentParser(prog=prog, description=description)
    parser.add_argument("--dnd-sheet", type=Path, default=REPO.parent / "dnd-sheet", help="a dnd-sheet checkout")
    parser.add_argument("--commit", help="the dnd-sheet commit the reference is from (default: the checkout's HEAD)")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = arguments("python -m tools.dnd_pin", __doc__.split("\n")[0], argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    commit = reference_commit(args.dnd_sheet, args.commit)
    if commit is None:
        return 1
    reference = build(args.dnd_sheet, commit)
    write_json(OUTPUT, reference)
    logger.info("species %d, classes %d", len(reference["species"]), len(reference["classes"]))
    for kind, pairs in (*reference["names"].items(), ("spell", reference["spells"])):
        logger.info("%s names: %d, untranslated %d", kind, len(pairs), sum(1 for uk, _ in pairs if uk is None))
    return 0


if __name__ == "__main__":
    sys.exit(main())
