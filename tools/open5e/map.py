"""`uv run python -m tools.open5e.map`: the fetched Open5e records → homebrew's English batch files and a report.

Reads what `tools.open5e.fetch` wrote (`var/open5e/raw/`) and writes `content/open5e/<kind>/<document>-NNN.en.json`
(at most `BATCH_SIZE` records each, sorted by `source_key`, in the import command's format with the draft still in
English: `name_uk` and `text_uk` hold the English to translate) and `content/open5e/report.md`. Every record ends up
in exactly one place:

- `mapped`: in a batch. Its draft builds and passes dnd-sheet's contract with homebrew's own builder, and the record
  passes the import command's own parser, so a batch never carries a record the import would refuse for its shape.
- `skipped-dnd`: dnd-sheet's compendium has an entry of the same kind with the same (normalised) English name.
- `skipped-dup`: another taken document has the same name; the one listed first in `INCLUDED` keeps it.
- `unmappable`: the mapper cannot say it in homebrew's format (an unknown school, no level, …): listed with the reason.

What the draft has no field for stays in the text (a reaction's trigger, an attunement's condition, per-level options
when the book gives no higher-levels text); nothing is dropped without saying so in `tools/open5e/README.md`.
English `*.en.json` batches no run writes any more are deleted; translations (`*.uk.json`) are never touched.
"""

import argparse
import difflib
import json
import logging
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from pathlib import Path

from homebrew.authoring.application.service import MAX_DRAFT_BYTES
from homebrew.authoring.domain.build import build_records
from homebrew.authoring.domain.contract import FormatContract
from homebrew.authoring.domain.entry import source_entry_id
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.imports.open5e import SOURCE_FIELDS, parse_record
from tools.open5e.common import (
    DND_NAMES,
    INCLUDED,
    KINDS,
    OUT_DIR,
    RAW_DIR,
    SRD_SPELL_NAMES,
    Kind,
    compact_name,
    entry_license,
    normalise_name,
    read_json,
    record_url,
    write_json,
)

logger = logging.getLogger("tools.open5e.map")

BATCH_SIZE = 40
#: An English draft may take half of the import's size limit: Ukrainian letters take two bytes in UTF-8.
MAX_ENGLISH_BYTES = MAX_DRAFT_BYTES // 2

#: Open5e's document authors with their typos fixed (Open5e's own spelling otherwise).
AUTHOR_FIXES = {
    "toh": "Kelly Pawlik, Ben McFarland, and Brian Suskind",
    "wz": "Wolfgang Baur and others",
}

STATUSES = ("mapped", "skipped-dnd", "skipped-dup", "unmappable")

#: Records whose name dnd-sheet also has, but which are other things: imported all the same (the report lists
#: them; the translation keeps their own name instead of dnd-sheet's).
SAME_NAME_AS_DND = {
    "vom_feather-token": "new kinds of feather token (Cloud, ...), not the DMG's Feather Token",
    "vom_spider-staff": "a staff of spider-web carving with charges, not Princes of the Apocalypse's Spider Staff",
}
#: Two same-name records of different documents are one reprint (the later one skipped) when their texts are at
#: least this alike (`difflib` ratio) and their key facts (level and school, type and rarity, prerequisite) agree;
#: otherwise both are imported.
REPRINT_RATIO = 0.8


class Unmappable(Exception):
    """The record cannot be said in homebrew's format; the message is why."""


# --- spells -------------------------------------------------------------------

SCHOOLS = (
    "abjuration",
    "conjuration",
    "divination",
    "enchantment",
    "evocation",
    "illusion",
    "necromancy",
    "transmutation",
)
#: Open5e's class keys → dnd-sheet's; any other class is dropped (dnd-sheet has no such list).
CLASSES = {
    f"srd_{name}": name for name in ("bard", "cleric", "druid", "paladin", "ranger", "sorcerer", "warlock", "wizard")
}
CASTING_TIMES = {
    "action": "1 action",
    "bonus-action": "1 bonus action",
    "reaction": "1 reaction",
    "turn": "1 turn",
    "round": "1 round",
}
TIMED_CAST = re.compile(r"(\d+)(minute|hour|day|week)s?")
#: Ranges Open5e garbles (a missing number with the unit `any`).
RANGE_FIXES = {"anys": "Unlimited"}
SLOT_OPTION = re.compile(r"slot_level_(\d)")
PLAYER_OPTION = re.compile(r"player_level_(\d+)")


def map_spell(record: dict) -> dict:
    name = _name(record)
    level = record.get("level")
    if not isinstance(level, int) or isinstance(level, bool):
        raise Unmappable(f"no level ({level!r})")
    school = _key(record.get("school"))
    if school is None:
        raise Unmappable("no school")
    if school not in SCHOOLS:
        raise Unmappable(f"unknown school {school!r}")
    concentration = bool(record.get("concentration"))
    classes = sorted({CLASSES[key] for key in (_key(c) for c in record.get("classes") or []) if key in CLASSES})
    data = {
        "level": level,
        "school": school,
        "ritual": bool(record.get("ritual")),
        "concentration": concentration,
        "casting_time": _casting_time(record),
        "range": _range(record),
        "components": _components(record),
        "duration": _duration(record.get("duration"), concentration),
        "classes": classes or None,
        "at_higher_levels": _higher_levels(record),
    }
    return _draft(name, _text(record.get("desc")), data)


def _casting_time(record: dict) -> str:
    raw = (record.get("casting_time") or "").strip()
    if raw in CASTING_TIMES:
        text = CASTING_TIMES[raw]
    elif match := TIMED_CAST.fullmatch(raw):
        count, unit = int(match[1]), match[2]
        text = f"{count} {unit}{'' if count == 1 else 's'}"
    else:
        raise Unmappable(f"unknown casting time {raw!r}")
    condition = " ".join((record.get("reaction_condition") or "").split())
    return f"{text}, {condition}" if condition else text


def _range(record: dict) -> str | None:
    text = (record.get("range_text") or "").strip()
    text = RANGE_FIXES.get(text, text)
    return _sentence(text)


def _components(record: dict) -> str | None:
    parts = [letter for letter, flag in (("V", "verbal"), ("S", "somatic")) if record.get(flag)]
    material = _material(record)
    if material:
        parts.append(f"M ({material})")
    elif record.get("material"):
        parts.append("M")
    return ", ".join(parts) or None


#: A material text that already states a price, or what happens to the material.
_PRICED = re.compile(r"\d\s*(gp|sp|cp|pp|gold|silver|copper|platinum)\b|\bworth\b", re.IGNORECASE)
_CONSUMED = re.compile(r"consum", re.IGNORECASE)


def _material(record: dict) -> str:
    """The material text, with Open5e's cost and consumed flags added in the book's words where the text does not
    say them already (`a ruby` + 50 gp, consumed: `a ruby worth at least 50 gp, which the spell consumes`)."""
    text = (record.get("material_specified") or "").strip()
    if not text:
        return ""
    cost = _decimal(record.get("material_cost"))
    if cost and not _PRICED.search(text):
        text += f" worth at least {_number(cost)} gp"
    if record.get("material_consumed") and not _CONSUMED.search(text):
        text += ", which the spell consumes"
    return text


def _duration(raw: object, concentration: bool) -> str | None:
    text = raw.strip() if isinstance(raw, str) else ""
    if not text:
        return None
    lowered = text.lower()
    if concentration and not lowered.startswith("concentration"):
        return "Concentration, " + (text if lowered.startswith("up to ") else f"up to {text}")
    return _sentence(text)


def _higher_levels(record: dict) -> str | None:
    text = _text(record.get("higher_level"))
    if text:
        return text
    # Open5e's per-level options restate the higher-levels text; with no such text they are all there is.
    lines = []
    for option in record.get("casting_options") or []:
        desc = _text(option.get("desc"))
        kind = option.get("type") or ""
        if not desc:
            continue
        if match := SLOT_OPTION.fullmatch(kind):
            lines.append(f"- **Spell slot level {match[1]}:** {desc}")
        elif match := PLAYER_OPTION.fullmatch(kind):
            lines.append(f"- **Character level {match[1]}:** {desc}")
        else:
            lines.append(f"- **{kind.replace('_', ' ').capitalize()}:** {desc}")
    return "\n".join(lines) or None


# --- magic items --------------------------------------------------------------

ITEM_TYPES = {
    "wondrous-item": "wondrous item",
    "weapon": "weapon",
    "armor": "armor",
    "shield": "shield",
    "potion": "potion",
    "ring": "ring",
    "rod": "rod",
    "scroll": "scroll",
    "staff": "staff",
    "wand": "wand",
    "ammunition": "ammunition",
    "adventuring-gear": "adventuring gear",
    "tools": "tool",
    "tool": "tool",
}
RARITIES = {
    "common": "common",
    "uncommon": "uncommon",
    "rare": "rare",
    "very-rare": "very rare",
    "legendary": "legendary",
    "artifact": "artifact",
    "varies": "varies",
}


def map_item(record: dict) -> dict:
    name = _name(record)
    category = _key(record.get("category"))
    if category is None:
        raise Unmappable("no item category")
    if category not in ITEM_TYPES:
        raise Unmappable(f"unknown item category {category!r}")
    rarity = _key(record.get("rarity"))
    if rarity is not None and rarity not in RARITIES:
        raise Unmappable(f"unknown rarity {rarity!r}")
    weapon, armor = record.get("weapon") or {}, record.get("armor") or {}
    data = {
        "item_type": ITEM_TYPES[category],
        "rarity": None if rarity is None else RARITIES[rarity],
        "magical": True,
        "attunement": bool(record.get("requires_attunement")),
        "base_item": _str(weapon.get("name")) or _str(armor.get("name")),
        "group": _weapon_group(weapon) or _armor_group(armor),
        "cost": _cost(record.get("cost")),
        "weight": _weight(record.get("weight"), record.get("weight_unit")),
        "armor_class": _str(armor.get("ac_display")),
        "damage": _damage(weapon),
        "properties": _properties(weapon),
        "stealth": "Disadvantage" if armor.get("grants_stealth_disadvantage") else None,
        "strength": f"Str {armor['strength_score_required']}" if armor.get("strength_score_required") else None,
    }
    paragraphs = [_text(record.get("desc"))]
    detail = _str(record.get("attunement_detail"))
    if detail:
        paragraphs.append(f"*Requires attunement {detail.rstrip('.')}.*")
    return _draft(name, "\n\n".join(p for p in paragraphs if p), data)


def _weapon_group(weapon: dict) -> str | None:
    for flag, group in (("is_simple", "simple"), ("is_martial", "martial"), ("is_improvised", "improvised")):
        if weapon.get(flag):
            return f"{group} weapon"
    return None


def _armor_group(armor: dict) -> str | None:
    category = _str(armor.get("category"))
    return f"{category} armor" if category else None


def _damage(weapon: dict) -> str | None:
    dice = _str(weapon.get("damage_dice"))
    if not dice:
        return None
    damage_type = _key(weapon.get("damage_type"))
    return f"{dice} {damage_type}" if damage_type else dice


def _properties(weapon: dict) -> str | None:
    names = []
    for item in weapon.get("properties") or []:
        name = _str((item.get("property") or {}).get("name"))
        if not name:
            continue
        detail = _str(item.get("detail"))
        names.append(f"{name} ({detail})" if detail else name)
    return ", ".join(names) or None


def _cost(raw: object) -> str | None:
    amount = _decimal(raw)
    if not amount:
        return None
    return f"{_number(amount)} gp"


def _weight(raw: object, unit: object) -> str | None:
    amount = _decimal(raw)
    if not amount:
        return None
    return f"{_number(amount)} {unit or 'lb'}."


def _decimal(raw: object) -> Decimal | None:
    try:
        return Decimal(str(raw)) if raw is not None else None
    except InvalidOperation:
        return None


def _number(amount: Decimal) -> str:
    """`1500.00` → `1,500`, `0.50` → `0.5`."""
    whole = amount.to_integral_value()
    return f"{int(whole):,}" if amount == whole else f"{amount.normalize():,f}"


# --- feats --------------------------------------------------------------------

NO_PREREQUISITE = {"", "n/a", "none", "-", "—"}


def map_feat(record: dict) -> dict:
    name = _name(record)
    benefits = [_text(benefit.get("desc")) for benefit in record.get("benefits") or []]
    items = "\n".join(f"- {benefit}" for benefit in benefits if benefit)  # one list, not a paragraph each
    text = "\n\n".join(part for part in (_text(record.get("desc")), items) if part)
    return _draft(name, text, {"prerequisite": normalise_prerequisite(record.get("prerequisite"))})


def normalise_prerequisite(raw: object) -> str | None:
    """Open5e's prerequisite as plain text: a whole-italic one (`*Wisdom 13 or higher*`) loses its asterisks, and
    `*N/A*` or an empty one is none."""
    text = raw.strip() if isinstance(raw, str) else ""
    if len(text) > 1 and text.startswith("*") and text.endswith("*") and not text.startswith("**"):
        text = re.sub(r"\s*\*\s*", " ", text).strip()
        text = re.sub(r"\s{2,}", " ", text)
    return None if text.lower().rstrip(".") in NO_PREREQUISITE else text


MAPPERS: dict[str, Callable[[dict], dict]] = {"spell": map_spell, "item": map_item, "feat": map_feat}


# --- shared helpers -----------------------------------------------------------


def _draft(name: str, text: str, data: dict) -> dict:
    """The editor's draft JSON, in English: `name_uk` and `text_uk` hold what the translation replaces."""
    return {"name_uk": name, "name_en": name, "text_uk": text, "data": data, "mechanics": None, "features": []}


def _name(record: dict) -> str:
    name = _str(record.get("name"))
    if not name:
        raise Unmappable("no name")
    return name


def _key(value: object) -> str | None:
    return _str(value.get("key")) if isinstance(value, dict) else None


def _str(value: object) -> str | None:
    return value.strip() or None if isinstance(value, str) else None


def _text(value: object) -> str:
    """Markdown as Open5e has it (HTML in it as Markdown): CRLF as LF, no trailing spaces on lines, at most one
    blank line in a row, none at either end."""
    if not isinstance(value, str):
        return ""
    text = html_to_markdown(value.replace("\r\n", "\n").replace("\r", "\n"))
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


#: An HTML tag (`<` and a letter or `/`: `5 < 6` has none).
HTML_TAG = re.compile(r"</?[a-zA-Z][^>]*>")
_INLINE = {"strong": "**", "b": "**", "em": "*", "i": "*"}
_BLOCK = {"p", "div", "ul", "ol"}
_IGNORED = {"thead", "tbody", "span"}
_SPACES = re.compile(r"\s+")


def html_to_markdown(text: str) -> str:
    """The HTML some Open5e texts carry, as Markdown: headings, paragraphs, lists, bold and italic, line breaks,
    quotes and tables. Any other tag is `Unmappable` (never shown as raw HTML, never silently dropped). A text
    without tags comes back as it is."""
    if not HTML_TAG.search(text):
        return text
    converter = _HtmlToMarkdown()
    converter.feed(text)
    converter.close()
    return converter.markdown()


class _HtmlToMarkdown(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._out: list[str] = []
        self._table: list[list[str]] | None = None
        self._cell: list[str] | None = None
        self._quote: list[str] | None = None

    def markdown(self) -> str:
        return re.sub(r"\n{3,}", "\n\n", "".join(self._out)).strip()

    def _emit(self, text: str) -> None:
        if self._cell is not None:
            self._cell.append(text)
        elif self._quote is not None:
            self._quote.append(text)
        else:
            self._out.append(text)

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if level := _heading_level(tag):
            self._emit("\n\n" + "#" * level + " ")
        elif tag in _INLINE:
            self._emit(_INLINE[tag])
        elif tag == "br":
            self._emit("\n")
        elif tag == "li":
            self._emit("\n- ")
        elif tag in _BLOCK:
            self._emit("\n\n")
        elif tag == "blockquote":
            self._quote = []
        elif tag == "table":
            self._table = []
        elif tag == "tr" and self._table is not None:
            self._table.append([])
        elif tag in ("td", "th") and self._table:
            self._cell = []
        elif tag not in _IGNORED:
            raise Unmappable(f"unsupported HTML <{tag}>")

    def handle_startendtag(self, tag: str, attrs: list) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if _heading_level(tag) or tag in _BLOCK:
            self._emit("\n\n")
        elif tag in _INLINE:
            self._emit(_INLINE[tag])
        elif tag == "blockquote" and self._quote is not None:
            quoted = _SPACES.sub(" ", "".join(self._quote)).strip()
            self._quote = None
            self._emit(f"\n\n> {quoted}\n\n")
        elif tag in ("td", "th") and self._cell is not None and self._table:
            self._table[-1].append(_SPACES.sub(" ", "".join(self._cell)).strip().replace("|", "\\|"))
            self._cell = None
        elif tag == "table" and self._table is not None:
            rows = [row for row in self._table if row]
            self._table = None
            if rows:
                width = max(len(row) for row in rows)
                lines = [_table_row(rows[0], width), "|" + "---|" * width]
                lines += [_table_row(row, width) for row in rows[1:]]
                self._emit("\n\n" + "\n".join(lines) + "\n\n")

    def handle_data(self, data: str) -> None:
        if self._table is not None and self._cell is None:
            return  # the whitespace between a table's tags
        self._emit(data)


def _heading_level(tag: str) -> int:
    return int(tag[1]) if len(tag) == 2 and tag[0] == "h" and tag[1] in "123456" else 0


def _table_row(cells: list[str], width: int) -> str:
    return "| " + " | ".join([*cells, *[""] * (width - len(cells))]) + " |"


def _sentence(text: str) -> str | None:
    return text[:1].upper() + text[1:] if text else None


# --- documents and provenance -------------------------------------------------


@dataclass(frozen=True)
class Document:
    key: str
    title: str
    publisher: str
    authors: str
    game_system: str
    licenses: tuple[str, ...]

    @property
    def license(self) -> str | None:
        return entry_license(list(self.licenses))


def load_documents(raw_dir: Path) -> dict[str, Document]:
    found = read_json(raw_dir / "documents.json")
    assert isinstance(found, dict)
    return {
        key: Document(
            key=key,
            title=(raw.get("name") or raw.get("display_name") or key).strip(),
            publisher=((raw.get("publisher") or {}).get("name") or "").strip(),
            authors=AUTHOR_FIXES.get(key, (raw.get("author") or "").strip()),
            game_system=((raw.get("gamesystem") or {}).get("key") or "").strip(),
            licenses=tuple(sorted(_key(item) or "" for item in raw.get("licenses") or [])),
        )
        for key, raw in found.items()
    }


def source_of(kind: Kind, record: dict, document: Document) -> dict:
    """The record's provenance, as the import command's `source` (its fields, in its order)."""
    source = {
        "document_key": document.key,
        "document_title": document.title,
        "publisher": document.publisher,
        "authors": document.authors,
        "game_system": document.game_system,
        "license": document.license,
        "url": record_url(kind, record["key"]),
    }
    assert tuple(source) == SOURCE_FIELDS
    return source


# --- the run ------------------------------------------------------------------


@dataclass
class Outcome:
    category: str
    document: str
    key: str
    name: str
    status: str = "mapped"
    reason: str = ""
    record: dict | None = field(default=None, repr=False)  # the batch record (mapped only)
    facts: str = ""  # what a duplicate's reason compares: level and school, type and rarity, prerequisite
    text: str = ""
    note: str = ""  # a mapped record sharing its name with another one: why it is imported all the same


def check_record(record: dict, contract: FormatContract) -> list[str]:
    """Why the import would refuse this batch record (its parser, the draft's size, the builder and the contract),
    or nothing."""
    try:
        parsed = parse_record(record)
    except ValueError as error:
        return [str(error)]
    size = len(json.dumps(parsed.draft.to_json(), ensure_ascii=False).encode())
    if size > MAX_ENGLISH_BYTES:
        return [f"the English draft takes {size} bytes, more than {MAX_ENGLISH_BYTES} (half the import's limit)"]
    built = build_records(source_entry_id(record["source_key"]), parsed.category, parsed.draft, contract)
    if isinstance(built, list):
        return [f"{problem.path}: {problem.message_uk}" for problem in built]
    return []


def map_records(
    raw: dict[tuple[str, str], list[dict]],
    documents: dict[str, Document],
    dnd_names: dict[str, dict[str, str]],
    contract: FormatContract,
) -> list[Outcome]:
    """Every fetched record's outcome. `raw`: records by (endpoint, document)."""
    outcomes: list[Outcome] = []
    seen_keys: dict[str, str] = {}
    for kind in KINDS:
        for document in INCLUDED:
            for record in sorted(raw.get((kind.endpoint, document), []), key=lambda r: r["key"]):
                outcome = _map_one(kind, record, documents[document], dnd_names, contract)
                if outcome.key in seen_keys:  # source keys must be unique across kinds: the entry id hashes it
                    outcome.status, outcome.reason, outcome.record = (
                        "unmappable",
                        f"its key is also a {seen_keys[outcome.key]}'s",
                        None,
                    )
                seen_keys.setdefault(outcome.key, kind.category)
                outcomes.append(outcome)
    _skip_duplicates(outcomes)
    return outcomes


def _map_one(
    kind: Kind, record: dict, document: Document, dnd_names: dict[str, dict[str, str]], contract: FormatContract
) -> Outcome:
    category = kind.category
    name = (record.get("name") or "").strip()
    outcome = Outcome(category, document.key, record["key"], name)
    if reason := _dnd_has(category, name, dnd_names.get(category, {})):
        if record["key"] not in SAME_NAME_AS_DND:
            outcome.status, outcome.reason = "skipped-dnd", reason
            return outcome
        outcome.note = f"{reason}, but this is another one: {SAME_NAME_AS_DND[record['key']]}"
    if document.license is None:
        outcome.status, outcome.reason = (
            "unmappable",
            f"the document's licenses {list(document.licenses)} are not open",
        )
        return outcome
    try:
        draft = MAPPERS[category](record)
    except Unmappable as error:
        outcome.status, outcome.reason = "unmappable", str(error)
        return outcome
    batch_record = {
        "source_key": record["key"],
        "kind": category,
        "draft": draft,
        "source": source_of(kind, record, document),
    }
    problems = check_record(batch_record, contract)
    if problems:
        outcome.status, outcome.reason = "unmappable", "; ".join(problems)
        return outcome
    outcome.record = batch_record
    outcome.facts = _facts(category, draft["data"])
    outcome.text = draft["text_uk"]
    return outcome


_SRD_BOOK_NAMES = {normalise_name(srd): book for srd, book in SRD_SPELL_NAMES.items()}


def _dnd_has(category: str, name: str, dnd_names: dict[str, str]) -> str | None:
    """Why dnd-sheet already has this name (as it is, written split or joined differently, or a spell under its
    handbook name), or None. `dnd_names`: by `normalise_name` and by `compact_name`."""
    if not name:
        return None
    if found := dnd_names.get(normalise_name(name)) or dnd_names.get(compact_name(name)):
        return f"dnd-sheet has a {category} named '{found}'"
    book_name = _SRD_BOOK_NAMES.get(normalise_name(name)) if category == "spell" else None
    if book_name and (found := dnd_names.get(normalise_name(book_name))):
        return f"dnd-sheet has a spell named '{found}' (the SRD calls it '{name}')"
    return None


def _facts(category: str, data: dict) -> str:
    if category == "spell":
        return f"level {data['level']} {data['school']}"
    if category == "item":
        return f"{data['item_type']}, {data['rarity']}"
    return f"prerequisite {data['prerequisite']}"


def _skip_duplicates(outcomes: list[Outcome]) -> None:
    """Of the mapped records with the same kind and name (`compact_name`), a reprint is imported once: a record
    whose text is at least `REPRINT_RATIO` alike to a kept one's and whose key facts agree is skipped. The kept one
    is the first document in `INCLUDED` (then the smaller key). Records that only share the name are all imported,
    each noted for the report."""
    groups: dict[tuple[str, str], list[Outcome]] = defaultdict(list)
    for outcome in outcomes:
        if outcome.status == "mapped":
            groups[outcome.category, compact_name(outcome.name)].append(outcome)
    for group in groups.values():
        if len(group) < 2:
            continue
        group.sort(key=lambda o: (INCLUDED.index(o.document), o.key))
        kept: list[Outcome] = []
        for other in group:
            original = next((o for o in kept if _reprint(o, other)), None)
            if original is None:
                kept.append(other)
                continue
            other.status, other.record = "skipped-dup", None
            other.reason = (
                f"a reprint of `{original.key}` ({original.document}), kept there: "
                f"texts {_alike(original, other)}% alike, {other.facts}"
            )
        if len(kept) > 1:
            for outcome in kept:
                outcome.note = "same name, different content: " + "; ".join(
                    f"`{o.key}` ({o.document}, {o.facts}; texts {_alike(outcome, o)}% alike)"
                    for o in kept
                    if o is not outcome
                )


def _reprint(original: Outcome, other: Outcome) -> bool:
    return other.facts == original.facts and _alike(original, other) >= round(100 * REPRINT_RATIO)


def _alike(one: Outcome, other: Outcome) -> int:
    """How alike two texts are, in whole percent (`difflib`'s ratio)."""
    return round(100 * difflib.SequenceMatcher(None, one.text, other.text, autojunk=False).ratio())


def load_raw(raw_dir: Path) -> dict[tuple[str, str], list[dict]]:
    found: dict[tuple[str, str], list[dict]] = {}
    for kind in KINDS:
        for document in INCLUDED:
            path = raw_dir / kind.endpoint / f"{document}.json"
            if path.exists():
                content = read_json(path)
                assert isinstance(content, dict)
                found[kind.endpoint, document] = content["results"]
    return found


def load_dnd_names(path: Path) -> tuple[dict[str, dict[str, str]], str]:
    """dnd-sheet's names per kind (by `normalise_name` and by `compact_name` → as dnd-sheet spells it; the first in
    sorted order when several spellings normalise alike) and the dnd-sheet commit they were taken at."""
    content = read_json(path)
    assert isinstance(content, dict)
    names: dict[str, dict[str, str]] = {}
    for kind in KINDS:
        names[kind.category] = {}
        for name in sorted(content.get(kind.category, [])):
            names[kind.category].setdefault(normalise_name(name), name)
            names[kind.category].setdefault(compact_name(name), name)
    return names, str(content.get("dnd_sheet_commit", "?"))


def write_batches(out_dir: Path, outcomes: Iterable[Outcome]) -> list[Path]:
    """The mapped records as batch files; English batches no longer written are removed. The files written."""
    by_file: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for outcome in outcomes:
        if outcome.status == "mapped" and outcome.record is not None:
            by_file[outcome.category, outcome.document].append(outcome.record)
    written: list[Path] = []
    for (category, document), records in sorted(by_file.items()):
        records.sort(key=lambda r: r["source_key"])
        for start in range(0, len(records), BATCH_SIZE):
            path = out_dir / category / f"{document}-{start // BATCH_SIZE + 1:03d}.en.json"
            write_json(path, {"records": records[start : start + BATCH_SIZE]})
            written.append(path)
    for kind in KINDS:
        for stale in sorted((out_dir / kind.category).glob("*.en.json")):
            if stale not in written:
                stale.unlink()
    return written


def report(
    outcomes: Sequence[Outcome],
    dnd_commit: str,
    batches: Sequence[Path],
    documents: dict[str, Document] | None = None,
) -> str:
    counts: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for outcome in outcomes:
        counts[outcome.document, outcome.category][outcome.status] += 1
    head = "| Document | Kind | Fetched | Mapped | Skipped (dnd-sheet) | Skipped (duplicate) | Unmappable |"
    lines = [
        "# Open5e import: mapping report",
        "",
        "Written by `uv run python -m tools.open5e.map` from the records `tools.open5e.fetch` took from",
        f"https://api.open5e.com/v2/; dnd-sheet names at dnd-sheet `{dnd_commit}` (`tools/open5e/dnd_names/`).",
        "Do not edit: run the mapper again.",
        "",
        "## Counts",
        "",
        head,
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for kind in KINDS:
        for document in INCLUDED:
            row = counts.get((document, kind.category))
            if row:
                lines.append(_count_row(document, kind.category, row))
    for kind in KINDS:
        total = sum((row for (_, category), row in counts.items() if category == kind.category), Counter())
        lines.append(_count_row("**all**", f"**{kind.category}**", total, bold=True))
    lines += ["", f"## Batches ({len(batches)} files)", ""]
    per_dir = Counter(path.parent.name for path in batches)
    lines += [f"- `content/open5e/{kind.category}/`: {per_dir.get(kind.category, 0)}" for kind in KINDS]
    sections = (
        ("skipped-dnd", "Skipped: dnd-sheet already has the name"),
        ("skipped-dup", "Skipped: the same name in another taken document"),
        ("unmappable", "Unmappable"),
    )
    for status, title in sections:
        found = [outcome for outcome in outcomes if outcome.status == status]
        _list_section(lines, title, found, lambda o: o.reason)
    noted = [outcome for outcome in outcomes if outcome.status == "mapped" and outcome.note]
    _list_section(lines, "Imported although the name is shared (each keeps its own name)", noted, lambda o: o.note)
    _left_for_task_4(lines, outcomes, documents or {})
    return "\n".join(lines) + "\n"


def _left_for_task_4(lines: list[str], outcomes: Sequence[Outcome], documents: dict[str, Document]) -> None:
    """What the mapper leaves as Open5e has it: the authors of the documents in the batches (to be set from each
    book's Section 15 before the cards go live) and the source text, kept verbatim."""
    used = sorted({o.document for o in outcomes if o.status == "mapped"}, key=INCLUDED.index)
    lines += [
        "",
        "## Left for Task 4 (licenses and translation)",
        "",
        "Authors as the cards would show them (Open5e's, typos fixed in `AUTHOR_FIXES`); set them from each book's",
        "Section 15, placeholders such as «Not sure.» or «Various» especially:",
        "",
    ]
    for key in used:
        if (document := documents.get(key)) is not None:
            fixed = " (fixed)" if key in AUTHOR_FIXES else ""
            lines.append(f"- {key}: {document.authors or '(none)'}{fixed}")
    lines += [
        "",
        "Source text is kept verbatim, its typos and stray characters included (e.g. «modifications:g» in",
        "`spells-that-dont-suck_reanimation`): the translation leaves such slips out rather than translating them.",
    ]


def _list_section(lines: list[str], title: str, found: list[Outcome], why: Callable[[Outcome], str]) -> None:
    lines += ["", f"## {title} ({len(found)})", ""]
    if not found:
        lines.append("None.")
    for kind in KINDS:
        of_kind = [outcome for outcome in found if outcome.category == kind.category]
        if of_kind:
            lines += [f"### {kind.category} ({len(of_kind)})", ""]
            lines += [f"- `{o.key}` {o.name}: {why(o)}" for o in sorted(of_kind, key=lambda o: o.key)]
            lines.append("")
    if lines[-1] == "":
        lines.pop()


def _count_row(document: str, kind: str, row: Counter, *, bold: bool = False) -> str:
    values = [sum(row.values()), *(row.get(status, 0) for status in STATUSES)]
    cells = [f"**{value}**" if bold else str(value) for value in values]
    return f"| {document} | {kind} | " + " | ".join(cells) + " |"


def run_map(raw_dir: Path, out_dir: Path, dnd_names_path: Path = DND_NAMES) -> list[Outcome]:
    """Maps everything fetched under `raw_dir`, writes the batches and `report.md` under `out_dir`."""
    contract = JsonFormatContract.load(repo_contract_dir())
    dnd_names, dnd_commit = load_dnd_names(dnd_names_path)
    documents = load_documents(raw_dir)
    outcomes = map_records(load_raw(raw_dir), documents, dnd_names, contract)
    batches = write_batches(out_dir, outcomes)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.md").write_bytes(report(outcomes, dnd_commit, batches, documents).encode("utf-8"))
    return outcomes


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.open5e.map", description=__doc__.split("\n")[0])
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR, help="what fetch wrote (default: var/open5e/raw)")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR, help="where to write (default: content/open5e)")
    parser.add_argument("--dnd-names", type=Path, default=DND_NAMES, help="dnd-sheet's names (tools/open5e/dnd_names)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if not (args.raw_dir / "documents.json").exists():
        logger.error("%s has no documents.json: run `python -m tools.open5e.fetch` first", args.raw_dir)
        return 1
    outcomes = run_map(args.raw_dir, args.out_dir, args.dnd_names)
    tally = Counter((o.category, o.status) for o in outcomes)
    for kind in KINDS:
        logger.info("%s: %s", kind.category, ", ".join(f"{s} {tally.get((kind.category, s), 0)}" for s in STATUSES))
    logger.info("written to %s (report.md)", args.out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
