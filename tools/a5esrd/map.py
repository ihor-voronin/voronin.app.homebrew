"""`uv run python -m tools.a5esrd.map`: the A5E SRD's magic items chapter → `content/open5e/item/a5e-tt-NNN.en.json`.

Reads the cached PDF (`var/a5esrd/raw/a5e_srd_18_enchanted_items.pdf`, git-ignored; fetch it from `PDF` when it is
missing), parses it (`tools.a5esrd.pdf`, `tools.a5esrd.parse`) and maps every item into the Open5e item draft
(`tools.open5e.map.map_item`'s shape): `item_type`, `rarity`, `magical`, `attunement`, `base_item` (the type line's
parenthesis), `cost` (the book's words), the rest null. An attunement condition is appended to the text as the Open5e
mapper appends it; a type line naming several rarities keeps its words as the text's first (italic) line; the
«Crafting Component(s)» line closes the text (crafting meta after the rules; the PDF has it first). The source is
document `a5e-tt` «Trials & Treasures» (EN Publishing, system `a5e`, CC-BY-4.0, `translation/licenses/a5e-tt.md`),
its url the PDF's.

Same-name items (the owner's rule, `tools.a5esrd.dedupe`): an item whose name (`name_keys`) is a dnd-sheet item's
(the pinned `tools/open5e/dnd_names/names.json`) or an open item's already in the batches is compared with that
item's English text (dnd-sheet's from `../dnd-sheet/content/compendium/*/item.jsonl`, read-only and in memory only;
the open item's from its batch): the same mechanics → not taken; other mechanics → taken as «<Name> (A5E)»
(`name_en`, `name_uk`; the `source_key` stays the plain slug). Every decision is listed, names and reasons only, in
`content/open5e/item/a5e-tt-dedupe.md`, with what could not be read.

Batches of 40 sorted by `source_key`, written by `tools.open5e.map.write_batches` (a record stays in its batch on a
re-run, a new one goes to a new batch after the last); the Open5e mapper's runs never touch them (`PARSED_DOCUMENTS`).
"""

import argparse
import json
import logging
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path

from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.imports.open5e import SOURCE_FIELDS
from tools.a5esrd.dedupe import REVIEWED, Compared, Decision, attunement_by, decide
from tools.a5esrd.parse import Parsed, RawItem, TypeLineError, parse, parse_type_line
from tools.a5esrd.pdf import read_blocks
from tools.open5e.common import A5E_RENAMED_SUFFIX, DND_NAMES, OUT_DIR, REPO, normalise_name, read_json
from tools.open5e.map import Outcome, check_record, write_batches

logger = logging.getLogger("tools.a5esrd.map")

DOCUMENT = "a5e-tt"
PDF = "https://a5esrd.com/s/a5e_srd_18_enchanted_items.pdf"
LEGAL = "https://a5esrd.com/s/Legal-Information.pdf"
RAW_PDF = REPO / "var" / "a5esrd" / "raw" / "a5e_srd_18_enchanted_items.pdf"
DND_SHEET = REPO.parent / "dnd-sheet"
SOURCE = {
    "document_key": DOCUMENT,
    "document_title": "Trials & Treasures",
    "publisher": "EN Publishing",
    "authors": "EN Publishing",
    "game_system": "a5e",
    "license": "CC-BY-4.0",
    "url": PDF,
}
assert tuple(SOURCE) == SOURCE_FIELDS
REPORT_NAME = f"{DOCUMENT}-dedupe.md"


def slug(name: str) -> str:
    """`Assassin’s Ring` → `assassins-ring` (`normalise_name`, spaces as hyphens)."""
    return normalise_name(name).replace(" ", "-")


def name_keys(name: str) -> set[str]:
    """The keys a name is compared by: `normalise_name`, without its spaces, with each word's plural `s` dropped
    (`Potions of Healing` = `Potion of Healing`; not after `s` or `u`: `Glass`, `Nimbus`) and without «or»
    (`Weapon, +1, +2, +3` = `Weapon, +1, +2, or +3`)."""
    normal = normalise_name(name)
    singular = " ".join(
        word[:-1] if len(word) > 3 and word.endswith("s") and word[-2] not in "su" else word for word in normal.split()
    )
    return {normal, normal.replace(" ", ""), singular, " ".join(w for w in singular.split() if w != "or")}


#: The SRD's weapons and armor by Open5e's `group` (`tools.open5e.map`: «simple weapon», «light armor» …); A5E's
#: «padded leather» is padded armor, its «full plate» plate.
GROUPS = {
    "simple weapon": (
        "club dagger greatclub handaxe javelin light hammer mace quarterstaff sickle spear light crossbow dart "
        "shortbow sling"
    ),
    "martial weapon": (
        "battleaxe flail glaive greataxe greatsword halberd lance longsword maul morningstar pike rapier scimitar "
        "shortsword trident war pick warhammer whip blowgun hand crossbow heavy crossbow longbow net"
    ),
    "light armor": "padded padded leather leather studded leather",
    "medium armor": "hide chain shirt scale mail breastplate half plate",
    "heavy armor": "ring mail chain mail splint plate full plate",
}
_TWO_WORDS = {"light hammer", "light crossbow", "war pick", "hand crossbow", "heavy crossbow", "padded leather"}
_TWO_WORDS |= {"studded leather", "chain shirt", "scale mail", "half plate", "ring mail", "chain mail", "full plate"}


def _group_names(words: str) -> list[str]:
    tokens, names = words.split(), []
    while tokens:
        pair = " ".join(tokens[:2])
        names.append(pair if pair in _TWO_WORDS else tokens[0])
        tokens = tokens[2:] if pair in _TWO_WORDS else tokens[1:]
    return names


_GROUP_OF = {name: group for group, words in GROUPS.items() for name in _group_names(words)}


def base_item_group(item_type: str, base_item: str | None) -> str | None:
    """A weapon's or armor's `group` from its base item, as Open5e's items have it; None for a base item of several
    kinds («any sword», «axe») or none."""
    if item_type not in ("weapon", "armor") or not base_item:
        return None
    group = _GROUP_OF.get(base_item.casefold().strip())
    return group if group and group.endswith(item_type) else None


def item_draft(item: RawItem, *, renamed: bool = False) -> dict:
    """The item's editor draft in English (`name_uk`, `text_uk` hold the English), or `TypeLineError`."""
    kind = parse_type_line(item.type_line)
    paragraphs = []
    if kind.note:
        paragraphs.append(f"*{kind.note}*")
    paragraphs += item.paragraphs
    if kind.attunement_detail:
        paragraphs.append(f"*Requires attunement {kind.attunement_detail.rstrip('.')}.*")
    if item.crafting:  # crafting meta after the rules: the player reads the rule first (coordinator, 2026-12-04)
        paragraphs.append(item.crafting)
    name = item.name + (A5E_RENAMED_SUFFIX if renamed else "")
    data = {
        "item_type": kind.item_type,
        "rarity": kind.rarity,
        "magical": True,
        "attunement": kind.attunement,
        "base_item": kind.base_item,
        "group": base_item_group(kind.item_type, kind.base_item),
        "cost": kind.cost,
        "weight": None,
        "armor_class": None,
        "damage": None,
        "properties": None,
        "stealth": None,
        "strength": None,
    }
    text = "\n\n".join(paragraphs)
    return {"name_uk": name, "name_en": name, "text_uk": text, "data": data, "mechanics": None, "features": []}


def batch_record(item: RawItem, *, renamed: bool = False) -> dict:
    return {
        "source_key": f"{DOCUMENT}_{slug(item.name)}",
        "kind": "item",
        "draft": item_draft(item, renamed=renamed),
        "source": dict(SOURCE),
    }


# --- the names and texts compared ---------------------------------------------------------------------------------


def dnd_texts(dnd_sheet: Path) -> dict[str, list[Compared]]:
    """dnd-sheet's English item texts (and whether each requires attunement) by name key (`name_keys`), from its
    compendium (read-only; kept in memory only)."""
    found: dict[str, list[Compared]] = {}
    for path in sorted((dnd_sheet / "content" / "compendium").glob("*/item.jsonl")):
        for raw in path.read_text(encoding="utf-8").splitlines():
            if not raw.strip():
                continue
            entry = json.loads(raw)
            name, text = entry.get("name_en"), entry.get("text_en")
            attunement = (entry.get("data") or {}).get("attunement")
            if isinstance(name, str) and isinstance(text, str):
                compared = Compared(text, attunement if isinstance(attunement, bool) else None, attunement_by(text))
                for key in name_keys(name):
                    found.setdefault(key, []).append(compared)
    return found


def dnd_item_names(path: Path = DND_NAMES) -> set[str]:
    """The name keys of dnd-sheet's item names as pinned (`tools.open5e.dnd`)."""
    content = read_json(path)
    assert isinstance(content, dict)
    return {key for name in content.get("item", []) for key in name_keys(name)}


def open_texts(out_dir: Path) -> dict[str, list[Compared]]:
    """The English texts of the open items already in the batches (not this document's), by name key."""
    found: dict[str, list[Compared]] = {}
    for path in sorted((out_dir / "item").glob("*.en.json")):
        if path.name.startswith(f"{DOCUMENT}-"):
            continue
        for record in read_json(path)["records"]:
            draft = record["draft"]
            text = draft["text_uk"]
            compared = Compared(text, draft["data"].get("attunement"), attunement_by(text))
            for key in name_keys(draft["name_en"]):
                found.setdefault(key, []).append(compared)
    return found


def ours(item: RawItem) -> Compared:
    """The item's rules text with its tables (not the crafting components) and its attunement, as compared."""
    text = "\n\n".join(item.paragraphs)
    try:
        kind = parse_type_line(item.type_line)
    except TypeLineError:
        return Compared(text)
    return Compared(text, kind.attunement, kind.attunement_detail)


def decision(
    item: RawItem, dnd_names: set[str], dnd: dict[str, list[Compared]], opened: dict[str, list[Compared]]
) -> Decision:
    """The item's same-name decision: `REVIEWED`'s where the comparison was checked by hand, else `decide`'s against
    dnd-sheet's texts of the name and the open items' (the same as any of them: a near-duplicate)."""
    keys = name_keys(item.name)
    dnd_found = _texts(keys, dnd)
    open_found = _texts(keys, opened)
    if item.name in REVIEWED:
        kind, reason = REVIEWED[item.name]
        return Decision(item.name, kind, kind != "near-duplicate", f"{reason} (checked by hand)")
    if keys & dnd_names and not dnd_found:
        return Decision(item.name, "a5e", True, "dnd-sheet has the name but its compendium no English text of it")
    if not dnd_found and not open_found:
        return decide(ours(item), [], name=item.name, against="dnd-sheet or open")
    found = decide(ours(item), dnd_found, name=item.name) if dnd_found else None
    if found is not None and not found.taken:
        return found
    if open_found:
        against_open = decide(ours(item), open_found, name=item.name, against="the open item")
        if not against_open.taken or found is None:
            return against_open
    assert found is not None
    return found


def _texts(keys: set[str], texts: dict[str, list[Compared]]) -> list[Compared]:
    found: list[Compared] = []
    for key in sorted(keys):
        for text in texts.get(key, []):
            if text not in found:
                found.append(text)
    return found


# --- the run --------------------------------------------------------------------------------------------------------


def outcomes_of(
    parsed: Parsed, decisions: dict[str, Decision], contract: JsonFormatContract
) -> tuple[list[Outcome], list[str]]:
    """The mapped items as the Open5e mapper's outcomes (for `write_batches`) and what could not be mapped."""
    outcomes: list[Outcome] = []
    unmapped: list[tuple[str, str]] = []
    seen: dict[str, str] = {}
    for item in parsed.items:
        found = decisions[item.name]
        if not found.taken:
            continue
        try:
            record = batch_record(item, renamed=found.kind == "a5e")
        except TypeLineError as error:
            unmapped.append((item.name, f"(p. {item.page}): {error}"))
            continue
        key = record["source_key"]
        if key in seen:
            unmapped.append((item.name, f"(p. {item.page}): its key `{key}` is also «{seen[key]}»'s"))
            continue
        if problems := check_record(record, contract):
            unmapped.append((item.name, f"(p. {item.page}): {'; '.join(problems)}"))
            continue
        seen[key] = item.name
        outcomes.append(Outcome("item", DOCUMENT, key, record["draft"]["name_en"], record=record))
    return outcomes, unmapped


def dedupe_report(
    decisions: Iterable[Decision],
    unmapped: Sequence[tuple[str, str]] = (),
    parsed: Parsed | None = None,
) -> str:
    """`a5e-tt-dedupe.md`: every same-name decision (names and reasons only: no text of dnd-sheet's), what could not
    be mapped (`unmapped`: name, why; not counted as taken) and what the parser could not read cleanly."""
    found = sorted(decisions, key=lambda d: d.name.casefold())
    left_out = {name for name, _ in unmapped}
    new = [d for d in found if d.kind == "new" and d.name not in left_out]
    a5e = [d for d in found if d.kind == "a5e" and d.name not in left_out]
    skipped = [d for d in found if d.kind == "near-duplicate"]
    lines = [
        "# A5E magic items (Trials & Treasures): same-name decisions",
        "",
        "Written by `uv run python -m tools.a5esrd.map` from the A5E SRD's chapter «Enchanted Gear»",
        f"({PDF}).",
        "Do not edit: run it again. The owner's rule (2026-12-04): an item whose English name dnd-sheet or an open",
        "item already has is compared with that item's English text by its mechanics (bonuses, dice, charges, DCs,",
        "AC, distances, durations, uses, table values, damage types, conditions, effects; not price or wording):",
        "the same → not taken (a near-duplicate); different → taken as «<Name> (A5E)». A difference only in",
        "attunement (required or not, by whom) or in A5E's names for exhaustion (fatigue, strife) is a minor edit:",
        "a near-duplicate too (owner's «дуплікати з незначними правками — не додаємо»), its reason naming it.",
        "Reasons list the mechanics only in A5E's text and only in the other one (`tools/a5esrd/dedupe.py`);",
        "«checked by hand» marks a decision made reading both texts where those tokens mislead (`REVIEWED`).",
        "",
        f"Items read: {len(found)}; taken as new: {len(new)}; taken as «(A5E)»: {len(a5e)}; skipped: {len(skipped)};",
        f"could not be mapped: {len(unmapped)}.",
        "",
        f"## Taken as new ({len(new)})",
        "",
        *[f"- {d.name}" for d in new],
        "",
        f"## Taken as «(A5E)» ({len(a5e)})",
        "",
        *[f"- {d.name}{A5E_RENAMED_SUFFIX}: {d.reason}" for d in a5e],
        "",
        f"## Skipped as near-duplicates ({len(skipped)})",
        "",
        *[f"- {d.name}: {d.reason}" for d in skipped],
    ]
    lines += ["", f"## Not taken: could not be mapped ({len(unmapped)})", ""]
    lines += [f"- {name} {why}" for name, why in unmapped] or ["None."]
    if parsed is not None:
        lines += ["", f"## Read with a remark ({len(parsed.problems)})", ""]
        lines += [f"- {p.name} (p. {p.page}): {p.what}" for p in parsed.problems] or ["None."]
        lines += ["", f"## Chapter sections that are no items ({len(parsed.sections)})", ""]
        lines += [f"- {section}" for section in parsed.sections] or ["None."]
    return "\n".join(lines) + "\n"


def run(
    pdf: Path, out_dir: Path, dnd_sheet: Path, dnd_names_path: Path = DND_NAMES
) -> tuple[list[Decision], list[tuple[str, str]]]:
    """Parses `pdf`, decides every same-name item, writes the batches and `a5e-tt-dedupe.md` under `out_dir`; the
    decisions and what could not be mapped."""
    parsed = parse(read_blocks(pdf))
    names = dnd_item_names(dnd_names_path)
    dnd = dnd_texts(dnd_sheet)
    opened = open_texts(out_dir)
    decisions = {item.name: decision(item, names, dnd, opened) for item in parsed.items}
    contract = JsonFormatContract.load(repo_contract_dir())
    outcomes, unmapped = outcomes_of(parsed, decisions, contract)
    write_batches(out_dir, outcomes, documents=(DOCUMENT,))
    found = list(decisions.values())
    (out_dir / "item").mkdir(parents=True, exist_ok=True)
    (out_dir / "item" / REPORT_NAME).write_bytes(dedupe_report(found, unmapped, parsed).encode("utf-8"))
    return found, unmapped


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.a5esrd.map", description=__doc__.split("\n")[0])
    parser.add_argument("--pdf", type=Path, default=RAW_PDF, help="the chapter's PDF (default: var/a5esrd/raw/)")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR, help="where to write (default: content/open5e)")
    parser.add_argument("--dnd-sheet", type=Path, default=DND_SHEET, help="a dnd-sheet checkout (read-only)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if not args.pdf.exists():
        logger.error("%s is missing: download %s there first", args.pdf, PDF)
        return 1
    if not (args.dnd_sheet / "content" / "compendium").is_dir():
        logger.error("%s has no content/compendium: same-name items need dnd-sheet's English texts", args.dnd_sheet)
        return 1
    found, unmapped = run(args.pdf, args.out_dir, args.dnd_sheet)
    left_out = {name for name, _ in unmapped}
    kinds = {kind: sum(d.kind == kind and d.name not in left_out for d in found) for kind in ("new", "a5e")}
    skipped = sum(d.kind == "near-duplicate" for d in found)
    logger.info(
        "items %d: new %d, (A5E) %d, skipped %d, unmapped %d",
        *(len(found), kinds["new"], kinds["a5e"], skipped, len(unmapped)),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
