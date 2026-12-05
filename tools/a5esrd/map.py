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
re-run, a new one goes to a new batch after the last); the Open5e mapper's runs never touch them (`PARSED_BATCHES`).

Then the Gate Pass Gazette's magic items (issues 1–3, `run_gazette`): the same mapping and same-name rule (A5E's
magic items among the open items), document `a5e-gpg`, `content/open5e/item/a5e-gpg-NNN.en.json` and
`a5e-gpg-dedupe.md`.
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
from tools.a5esrd.parse import GazetteIssue, Parsed, RawItem, TypeLineError, parse, parse_type_line
from tools.a5esrd.pdf import GAZETTE_ISSUES, RAW_DIR, read_blocks, read_gazette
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


#: Base items the book's type line names wrong, by item name. Osseous Plate's line says «Armor (chain shirt)» but its
#: rules «in all other ways similar to chain mail, except that you don't have disadvantage on Stealth checks»: only
#: chain mail has that disadvantage to lift, so the rules text wins (owner, 2026-12-05).
BASE_ITEM_FIXES = {"Osseous Plate": "chain mail"}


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
    base_item = BASE_ITEM_FIXES.get(item.name, kind.base_item)
    data = {
        "item_type": kind.item_type,
        "rarity": kind.rarity,
        "magical": True,
        "attunement": kind.attunement,
        "base_item": base_item,
        "group": base_item_group(kind.item_type, base_item),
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


#: The Gate Pass Gazette's magic items (issues 1–3, `tools.a5esrd.pdf.read_gazette`): document `a5e-gpg` (Open5e has
#: its backgrounds, not its items: `PARSED_BATCHES`), each record's url its issue's PDF.
GAZETTE_DOCUMENT = "a5e-gpg"
GAZETTE_PDF = "https://a5esrd.com/s/{name}"
GAZETTE_REPORT_NAME = f"{GAZETTE_DOCUMENT}-dedupe.md"


def gazette_source(issue_pdf: str) -> dict:
    """A Gazette item's `source`: the issue's PDF (`GPG-Issue-1-SRD.pdf`) as its url."""
    source = {**SOURCE, "document_key": GAZETTE_DOCUMENT, "document_title": "Gate Pass Gazette"}
    source["url"] = GAZETTE_PDF.format(name=issue_pdf)
    assert tuple(source) == SOURCE_FIELDS
    return source


def batch_record(item: RawItem, *, renamed: bool = False, source: dict | None = None) -> dict:
    """The item's batch record; `source`: another document's (a Gazette item's: `gazette_source`), else `SOURCE`."""
    source = dict(SOURCE if source is None else source)
    return {
        "source_key": f"{source['document_key']}_{slug(item.name)}",
        "kind": "item",
        "draft": item_draft(item, renamed=renamed),
        "source": source,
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


def open_texts(out_dir: Path, left_out: Sequence[str] = (DOCUMENT, GAZETTE_DOCUMENT)) -> dict[str, list[Compared]]:
    """The English texts of the open items already in the batches, by name key; not the `left_out` documents' (A5E's
    magic items are compared with every open item but the A5E SRD's own; the Gazette's, taken after them, with
    A5E's magic items too)."""
    found: dict[str, list[Compared]] = {}
    for path in sorted((out_dir / "item").glob("*.en.json")):
        if any(path.name.startswith(f"{document}-") for document in left_out):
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
    parsed: Parsed,
    decisions: dict[str, Decision],
    contract: JsonFormatContract,
    sources: dict[str, dict] | None = None,
) -> tuple[list[Outcome], list[str]]:
    """The mapped items as the Open5e mapper's outcomes (for `write_batches`) and what could not be mapped.
    `sources`: each item's `source` by name (the Gazette's: `gazette_source`); `SOURCE` otherwise."""
    outcomes: list[Outcome] = []
    unmapped: list[tuple[str, str]] = []
    seen: dict[str, str] = {}
    for item in parsed.items:
        found = decisions[item.name]
        if not found.taken:
            continue
        try:
            record = batch_record(item, renamed=found.kind == "a5e", source=(sources or {}).get(item.name))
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
        document = record["source"]["document_key"]
        outcomes.append(Outcome("item", document, key, record["draft"]["name_en"], record=record))
    return outcomes, unmapped


def dedupe_report(
    decisions: Iterable[Decision],
    unmapped: Sequence[tuple[str, str]] = (),
    parsed: Parsed | None = None,
    head: Sequence[str] | None = None,
) -> str:
    """`a5e-tt-dedupe.md`: every same-name decision (names and reasons only: no text of dnd-sheet's), what could not
    be mapped (`unmapped`: name, why; not counted as taken) and what the parser could not read cleanly. `head`: the
    title and source lines (the Gazette's: `gazette_report`); the chapter's otherwise."""
    found = sorted(decisions, key=lambda d: d.name.casefold())
    left_out = {name for name, _ in unmapped}
    new = [d for d in found if d.kind == "new" and d.name not in left_out]
    a5e = [d for d in found if d.kind == "a5e" and d.name not in left_out]
    skipped = [d for d in found if d.kind == "near-duplicate"]
    chapter = (
        "# A5E magic items (Trials & Treasures): same-name decisions",
        "",
        "Written by `uv run python -m tools.a5esrd.map` from the A5E SRD's chapter «Enchanted Gear»",
        f"({PDF}).",
    )
    lines = [
        *(chapter if head is None else head),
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
    write_batches(out_dir, outcomes, owned={("item", DOCUMENT)})
    found = list(decisions.values())
    (out_dir / "item").mkdir(parents=True, exist_ok=True)
    (out_dir / "item" / REPORT_NAME).write_bytes(dedupe_report(found, unmapped, parsed).encode("utf-8"))
    return found, unmapped


def gazette_report(
    decisions: Iterable[Decision], unmapped: Sequence[tuple[str, str]], issues: dict[int, GazetteIssue]
) -> str:
    """`a5e-gpg-dedupe.md`: the Gazette items' same-name decisions (as `dedupe_report`), then per issue what was not
    read, what was read with a remark and the sections that are no items."""
    head = (
        "# Gate Pass Gazette magic items (issues 1–3): same-name decisions",
        "",
        "Written by `uv run python -m tools.a5esrd.map` from the A5E SRD's Gate Pass Gazette issues",
        f"({', '.join(GAZETTE_PDF.format(name=GAZETTE_ISSUES[n]) for n in sorted(issues))});",
        "compared with dnd-sheet's items and the open items, A5E's magic items (`a5e-tt`) included.",
    )
    lines = [dedupe_report(decisions, unmapped, head=head).rstrip("\n")]
    for number, issue in sorted(issues.items()):
        lines += ["", f"## Issue {number}: {len(issue.items)} items", ""]
        lines += [f"- Not read: {what}" for what in issue.not_read]
        lines += [f"- Read with a remark: {what}" for what in issue.remarks]
        lines += [f"- A section, no item: {section}" for section in issue.sections]
    return "\n".join(lines) + "\n"


def run_gazette(
    raw_dir: Path, out_dir: Path, dnd_sheet: Path, dnd_names_path: Path = DND_NAMES
) -> tuple[list[Decision], list[tuple[str, str]]]:
    """The Gate Pass Gazette's magic items (`read_gazette`): each decided as the chapter's are (against dnd-sheet's
    items and the open items, A5E's magic items included), the taken ones written to `item/a5e-gpg-NNN.en.json` (the
    batches of `("item", "a5e-gpg")` only: `PARSED_BATCHES`), the decisions to `item/a5e-gpg-dedupe.md`. The type is
    the book's (Ring of Battered Courage stays a «Wondrous item»)."""
    issues = read_gazette(raw_dir)
    items = [item for _, issue in sorted(issues.items()) for item in issue.items]
    sources = {
        item.name: gazette_source(GAZETTE_ISSUES[number])
        for number, issue in sorted(issues.items())
        for item in issue.items
    }
    names = dnd_item_names(dnd_names_path)
    dnd = dnd_texts(dnd_sheet)
    opened = open_texts(out_dir, left_out=(GAZETTE_DOCUMENT,))
    decisions = {item.name: decision(item, names, dnd, opened) for item in items}
    contract = JsonFormatContract.load(repo_contract_dir())
    outcomes, unmapped = outcomes_of(Parsed(items, [], []), decisions, contract, sources)
    write_batches(out_dir, outcomes, owned={("item", GAZETTE_DOCUMENT)})
    found = list(decisions.values())
    (out_dir / "item").mkdir(parents=True, exist_ok=True)
    (out_dir / "item" / GAZETTE_REPORT_NAME).write_bytes(gazette_report(found, unmapped, issues).encode("utf-8"))
    return found, unmapped


def _log(what: str, found: Sequence[Decision], unmapped: Sequence[tuple[str, str]]) -> None:
    left_out = {name for name, _ in unmapped}
    kinds = {kind: sum(d.kind == kind and d.name not in left_out for d in found) for kind in ("new", "a5e")}
    skipped = sum(d.kind == "near-duplicate" for d in found)
    logger.info(
        "%s %d: new %d, (A5E) %d, skipped %d, unmapped %d",
        *(what, len(found), kinds["new"], kinds["a5e"], skipped, len(unmapped)),
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.a5esrd.map", description=__doc__.split("\n")[0])
    parser.add_argument("--pdf", type=Path, default=RAW_PDF, help="the chapter's PDF (default: var/a5esrd/raw/)")
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR, help="the Gazette's PDFs (default: var/a5esrd/raw/)")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR, help="where to write (default: content/open5e)")
    parser.add_argument("--dnd-sheet", type=Path, default=DND_SHEET, help="a dnd-sheet checkout (read-only)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    needed = [(args.pdf, PDF)] + [
        (args.raw_dir / name, GAZETTE_PDF.format(name=name)) for name in GAZETTE_ISSUES.values()
    ]
    for path, url in needed:
        if not path.exists():
            logger.error("%s is missing: download %s there first", path, url)
            return 1
    if not (args.dnd_sheet / "content" / "compendium").is_dir():
        logger.error("%s has no content/compendium: same-name items need dnd-sheet's English texts", args.dnd_sheet)
        return 1
    _log("items", *run(args.pdf, args.out_dir, args.dnd_sheet))
    _log("gazette items", *run_gazette(args.raw_dir, args.out_dir, args.dnd_sheet))
    return 0


if __name__ == "__main__":
    sys.exit(main())
