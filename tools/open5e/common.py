"""What fetch and map share: the Open5e API, the documents taken, the kinds, the paths, names and licenses."""

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

API = "https://api.open5e.com/v2/"
#: Open5e's older API: its spells carry `dnd_class` («Sorceror, Warlock, Wizard») where v2's `classes` is empty.
API_V1 = "https://api.open5e.com/v1/"
#: Where an entry's page is on the Open5e site: `<SITE>/<Kind.page>/<record key>`.
SITE = "https://open5e.com"

REPO = Path(__file__).resolve().parents[2]
#: The fetched API data (git-ignored): `documents.json`, `<endpoint>/<document>.json` and the HTTP page cache.
RAW_DIR = REPO / "var" / "open5e" / "raw"
#: The English batches and the report (committed: the translation's input).
OUT_DIR = REPO / "content" / "open5e"
#: The English names of dnd-sheet's spells, items, feats and backgrounds, pinned at a dnd-sheet commit
#: (`tools.open5e.dnd`).
DND_NAMES = Path(__file__).resolve().parent / "dnd_names" / "names.json"

#: The documents taken, in order of preference: when the same name is in several, the first one listed keeps it.
#: The original books first, then the reference documents that reprint them. Each has its license notice in
#: `translation/licenses/<document>.md` (OGL Section 15 or CC-BY attribution); one without a verifiable notice is
#: not taken (`NO_NOTICE`).
#: `deepmx` (Deep Magic Extended), `wz` (Open5e v1's «Warlock Archives») and `kp` (Kobold Press Compilation) are
#: taken by the owner's decision of 2026-12-04 («так, перший шлях, імпортуй»; «тільки глянь щоб не було дуплікатів у
#: нас»), with the notice exactly as Open5e publishes it, «© Open Design LLC» (no title or year in Open5e's data).
#: They come after every book taken before them, `kp` (a compilation that reprints the others) last, so a name they
#: share with a book already taken stays that book's; a same-name record of theirs that is no reprint is held out
#: (`HELD_OUT`) until the owner decides.
INCLUDED = (
    "deepm",
    "toh",
    "vom",
    "tdcs",
    "a5e-ag",
    "a5e-ddg",
    "a5e-gpg",
    "spells-that-dont-suck",
    "open5e",
    "deepmx",
    "wz",
    "kp",
)
#: Documents taken from elsewhere than Open5e. Each has its license notice in `translation/licenses/<document>.md` like
#: the `INCLUDED` ones. `a5e-tt`: A5E's magic items («Trials & Treasures», the A5E SRD's chapter «Enchanted Gear»;
#: Open5e has none of them), `tools.a5esrd` (owner's decision 2026-12-04).
PARSED_DOCUMENTS = ("a5e-tt",)
#: The batches (`content/open5e/<kind>/<document>-NNN.en.json`, by kind and document) another tool writes from the A5E
#: SRD's PDFs, `tools.a5esrd`: the Open5e mapper never writes or removes them (`map.write_batches`), and `tools.a5esrd`
#: none but these. Ownership is per (kind, document): Open5e has the Dungeon Delver's Guide's and the Gate Pass
#: Gazette's backgrounds (the Open5e mapper's `background/a5e-ddg-*`, `background/a5e-gpg-*`) but not their spells and
#: magic items, parsed from the PDFs (2026-12-05): A5E's magic items (`a5e-tt`), the DDG's spells, the Gazette's items.
PARSED_BATCHES = frozenset({("item", "a5e-tt"), ("spell", "a5e-ddg"), ("item", "a5e-gpg")})
#: Open5e v1's document (`/v1/documents/` `slug`) for a taken v2 document whose spells v2 lists without classes:
#: `map.py` takes a spell's classes from v1's `dnd_class` of the same spell (same name and level) of this document,
#: where v2's `classes` is empty, and (only Paladin) where v2 lists classes without it.
#: Matched on `/v1/documents/` (2026-12-03):
#: - `dmag` «Deep Magic 5e», `v2_related_key` `deepm` (v2 «Deep Magic for 5th Edition»; the same store page);
#: - `toh` «Tome of Heroes», `v2_related_key` `toh` (the same title);
#: - `a5e` «Level Up Advanced 5e», `v2_related_key` `a5e` (no such v2 document: v2 splits A5E into `a5e-ag`,
#:   `a5e-ddg`, `a5e-gpg`, `a5e-mm`). Its 371 spells are v2 `a5e-ag`'s 371, name for name, level for level and
#:   school for school; no other v2 A5E document has spells in v1, so v1 `a5e`'s spells are the Adventurer's Guide's.
#: and (2026-12-04, open5e-api data/v1/<slug>/Document.json):
#: - `dmag-e` «Deep Magic Extended», `v2_related_key` `deepmx`;
#: - `warlock` «Warlock Archives», `v2_related_key` `wz`;
#: - `kp` «Kobold Press Compilation», `v2_related_key` `kp`.
#: The other taken documents' spells either have v2 classes (`spells-that-dont-suck`) or are not imported.
V1_DOCUMENTS = {
    "deepm": "dmag",
    "toh": "toh",
    "a5e-ag": "a5e",
    "deepmx": "dmag-e",
    "wz": "warlock",
    "kp": "kp",
}
#: Where fetch writes v1's spells of a taken document: `<RAW_DIR>/<V1_SPELLS>/<v2 document>.json`.
V1_SPELLS = "v1/spells"

#: Open-licensed documents left out because their license notice could not be verified (Task 4, 2026-11-30): a
#: document with no copyright notice of its own in Open5e's data, or a license the publisher does not state; or, with
#: the license verified, because nothing of them fits dnd-sheet (`bfrd`). Their English batches, if any, would be kept
#: in `content/open5e/_excluded/`, not imported. (`deepmx`, `wz` and `kp`, left out here since Task 4 for their notice
#: «© Open Design LLC», are taken since the owner's decision of 2026-12-04: `INCLUDED`.)
NO_NOTICE = {
    "open5e-2024": "no copyright notice of its own in Open5e's data (v1 has one for `open5e` only)",
    "bfrd": "ORC for v0.2 (Open5e v1 `blackflag` Document.json; Kobold Press added CC-BY-4.0 only for later editions"
    " in 2025, so v2's CC-BY label is unbacked); v2 lists no spells, items or feats for it, and its lineages and"
    " classes are Black Flag's own system, not dnd-sheet's 5e-2014 (checked 2026-12-04)",
}
#: Not taken: the SRDs (dnd-sheet has them), creature-only books, Open5e's rules glossary and the icon set.
EXCLUDED = (
    "srd-2014",
    "srd-2024",
    "tob",
    "tob-2023",
    "tob2",
    "tob3",
    "ccdx",
    "a5e-mm",
    "core",
    "elderberry-inn-icons",
)


@dataclass(frozen=True)
class Kind:
    """One kind of record: the API endpoint, homebrew's category and the path of its page on the Open5e site.
    `server_filter`: whether the endpoint honours `document__key` (the magic items' one ignores it)."""

    endpoint: str
    category: str
    page: str
    server_filter: bool


KINDS = (
    Kind("spells", "spell", "spells", server_filter=True),
    Kind("magicitems", "item", "magic-items", server_filter=False),
    Kind("feats", "feat", "feats", server_filter=True),
    Kind("backgrounds", "background", "backgrounds", server_filter=True),
    Kind("species", "species", "species", server_filter=True),
    Kind("classes", "subclass", "classes", server_filter=True),
)
KIND_BY_ENDPOINT = {kind.endpoint: kind for kind in KINDS}
#: `/classes/` holds both: a record with `subclass_of` is a subclass, one without is a class.
CLASS = "class"
#: Every category the mapper writes, in the report's order (a class before its subclasses).
CATEGORIES = ("spell", "item", "feat", "background", "species", CLASS, "subclass")
#: The kinds whose dnd-sheet names `tools.open5e.dnd` pins (`dnd_names/names.json`) from dnd-sheet's
#: `contract/dnd-reference.json` (`spells`, `names.item`, `names.feat`, `names.background`: the compendium's and the
#: origin mechanics'); species and subclass names come from the pinned dnd reference
#: (`homebrew.authoring.domain.dnd_reference`).
PINNED_NAME_KINDS = ("spell", "item", "feat", "background")

#: Open5e's license keys → the license an entry's card states. CC-BY-4.0 wins when a document has both.
LICENSE_KEYS = (("cc-by-40", "CC-BY-4.0"), ("ogl-10a", "OGL-1.0a"), ("orc", "ORC"))


#: A document's authors as its card shows them, where Open5e's `author` is misspelt or a placeholder: from the
#: document's own notice (`translation/licenses/<document>.md`); Open5e's `author` otherwise.
AUTHORS = {
    # Open5e (and its Section 15 notice): «Ben Mcfarland, and Briand Suskind».
    "toh": "Kelly Pawlik, Ben McFarland, and Brian Suskind",
    # The book's credits: «created by Omega Ankh & somanyrobots», 17 spells «By KibblesTasty». Open5e: «Ben Somers /
    # somanyrobots, Omega Ankh».
    "spells-that-dont-suck": "Omega Ankh and somanyrobots, with spells by KibblesTasty",
    # Open5e v1's document (`o5e`); v2 says «Ean Moody, Various».
    "open5e": "Ean Moody and Open Source Contributors from github.com/open5e-api",
    # Owner's decision 2026-12-04: Open5e's «Woflgang Baur, others.» spelt right; its placeholders «Not sure.»
    # (deepmx) and «Various» (kp) name nobody, so the card shows no authors (the license file says so).
    "wz": "Wolfgang Baur and others",
    "deepmx": "",
    "kp": "",
}


def entry_license(license_keys: list[str]) -> str | None:
    """The card's license for a document's license keys: CC-BY-4.0 if it is among them (dual-licensed included),
    else OGL-1.0a, else ORC; `None` when none of these is (the document is not taken)."""
    for key, name in LICENSE_KEYS:
        if key in license_keys:
            return name
    return None


def record_url(kind: Kind, key: str) -> str:
    """The record's page on the Open5e site."""
    return f"{SITE}/{kind.page}/{key}"


#: Spells the SRD renamed (it drops the wizards' names): SRD name → the handbook's, which dnd-sheet has. A reprint
#: under the SRD name is dnd-sheet's spell all the same.
SRD_SPELL_NAMES = {
    "Acid Arrow": "Melf's Acid Arrow",
    "Arcane Hand": "Bigby's Hand",
    "Arcane Sword": "Mordenkainen's Sword",
    "Arcanist's Magic Aura": "Nystul's Magic Aura",
    "Black Tentacles": "Evard's Black Tentacles",
    "Faithful Hound": "Mordenkainen's Faithful Hound",
    "Floating Disk": "Tenser's Floating Disk",
    "Freezing Sphere": "Otiluke's Freezing Sphere",
    "Hideous Laughter": "Tasha's Hideous Laughter",
    "Instant Summons": "Drawmij's Instant Summons",
    "Irresistible Dance": "Otto's Irresistible Dance",
    "Magnificent Mansion": "Mordenkainen's Magnificent Mansion",
    "Private Sanctum": "Mordenkainen's Private Sanctum",
    "Resilient Sphere": "Otiluke's Resilient Sphere",
    "Secret Chest": "Leomund's Secret Chest",
    "Telepathic Bond": "Rary's Telepathic Bond",
    "Tiny Hut": "Leomund's Tiny Hut",
}

#: An A5E background whose English name dnd-sheet has is another background, not a reprint: imported with this suffix
#: (`map.py`), which its Ukrainian name keeps too (`check.py`).
A5E_RENAMED_SUFFIX = " (A5E)"
#: The A5E Adventurer's Guide spells (`a5e-ag`) whose English name dnd-sheet has, compared with dnd-sheet's spell by
#: mechanics (`tools.a5esrd.spell_dedupe`, which writes it): Open5e key → `name`, `take` (other rules: imported as
#: «<Name> (A5E)») and `reason`. Committed, so the mapper needs no dnd-sheet checkout.
A5E_SPELL_DECISIONS = Path(__file__).resolve().parent / "a5e_spells.json"
#: What the A5E SRD's spell chapter (chapter 11, `tools.a5esrd.spell_fill`, which writes it) gives the `a5e-ag` spells
#: that Open5e's records leave out: Open5e key → the PDF's `name`, `page`, `target`, `area`, `saving_throw`,
#: `material_text`, `material_cost` (gp), `material_consumed` and `classes` (dnd-sheet's keys; A5E's Herald as the
#: Paladin). Committed, so the mapper needs no PDF. The mapper puts the Target, Area and Saving Throw lines at the
#: text's head, the material into the components (owner-side ruling, 2026-12-05) and the classes where Open5e has none.
A5E_SPELL_FILL = Path(__file__).resolve().parent / "a5e_spell_fill.json"

#: Records whose name dnd-sheet also has, but which are other things: imported all the same (the report lists
#: them; the translation keeps their own name instead of dnd-sheet's, and `check` does not ask for dnd-sheet's).
SAME_NAME_AS_DND = {
    "vom_feather-token": "new kinds of feather token (Cloud, ...), not the DMG's Feather Token",
    "vom_spider-staff": "a staff of spider-web carving with charges, not Princes of the Apocalypse's Spider Staff",
}

#: Records the mapper can map that are held out of the batches until the owner decides (status `held`; the report
#: lists them with this reason): e.g. a record with the same name as another taken record but other content. None
#: now: Tome of Heroes' Circle of Bees, Mercy Domain and Portal Domain, held for a day after `wz` (whose spells they
#: name) was taken, are taken by the owner's decision of 2026-12-04 into a new batch (`map.write_batches` keeps the
#: translated batches as they are).
HELD_OUT: dict[str, str] = {}

#: Records dnd-sheet already has under another name: skipped (the report says why).
DND_HAS = {
    "open5e_stoor-halfling": "the PHB's Stout Halfling, which dnd-sheet has",
}
#: Tome of Heroes' Midgard versions of peoples dnd-sheet offers as species (Minotaur; Drow as «Dark Elf (Drow)»):
#: skipped with their subspecies, so a player never sees two minotaurs or two drow side by side.
DND_PEOPLE = {
    "toh_minotaur": "Minotaur",
    "toh_drow": "Dark Elf (Drow)",
}

_APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "`": "'", "ʼ": "'"})
_NOT_WORD = re.compile(r"[^0-9a-z]+")


def normalise_name(name: str) -> str:
    """An English name as the duplicate checks compare it: accents dropped, lowercase, apostrophes removed, any
    other run of punctuation or spaces as one space (`Bigby’s Hand` = `bigbys hand` = `Bigby's  Hand`)."""
    text = unicodedata.normalize("NFKD", name)
    text = "".join(char for char in text if not unicodedata.combining(char)).casefold()
    text = text.translate(_APOSTROPHES).replace("'", "")
    return _NOT_WORD.sub(" ", text).strip()


def write_json(path: Path, value: object) -> None:
    """Stable file contents: UTF-8, indented, keys as given, a final newline, LF line endings on any platform."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    path.write_bytes(text.encode("utf-8"))


def read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def compact_name(name: str) -> str:
    """`normalise_name` without its spaces too: the second key of the name checks, so a name split or joined
    differently is the same name (`Eye bite` = `Eyebite`)."""
    return normalise_name(name).replace(" ", "")
