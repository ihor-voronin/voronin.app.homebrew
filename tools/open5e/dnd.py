"""`uv run python -m tools.open5e.dnd [--dnd-sheet ../dnd-sheet] [--commit <sha>]`: pins dnd-sheet's English names
for the mapper.

Reads `contract/dnd-reference.json` of a dnd-sheet checkout (read-only; the file `tools.dnd_pin` pins too, not
encrypted) and writes `tools/open5e/dnd_names/names.json`: the distinct `name_en` per kind (spell from `spells`;
item, feat, background from `names`), sorted, with the dnd-sheet commit they come from (the checkout's, or
`--commit`), so the mapper works without the sibling repo. A checkout whose reference has uncommitted changes is
refused (the commit would not say what the names are).
"""

import logging
import sys
from collections.abc import Sequence

from tools.dnd_pin import REFERENCE, arguments, read_reference, reference_commit
from tools.open5e.common import DND_NAMES, PINNED_NAME_KINDS, write_json

logger = logging.getLogger("tools.open5e.dnd")


def mapper_names(reference: dict) -> dict[str, list[str]]:
    """The distinct English names per kind of `PINNED_NAME_KINDS` in dnd's reference, stripped and sorted."""
    pairs = {kind: reference["spells"] if kind == "spell" else reference["names"][kind] for kind in PINNED_NAME_KINDS}
    return {
        kind: sorted({en.strip() for _, en in listed if isinstance(en, str) and en.strip()})
        for kind, listed in pairs.items()
    }


def main(argv: Sequence[str] | None = None) -> int:
    args = arguments("python -m tools.open5e.dnd", __doc__.split("\n")[0], argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    commit = reference_commit(args.dnd_sheet, args.commit)
    if commit is None:
        return 1
    names = mapper_names(read_reference(args.dnd_sheet))
    write_json(DND_NAMES, {"dnd_sheet_commit": commit, "source": REFERENCE.as_posix(), **names})
    logger.info("%s", ", ".join(f"{kind} {len(found)}" for kind, found in names.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
