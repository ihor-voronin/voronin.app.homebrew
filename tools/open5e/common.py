"""What fetch and map share: the Open5e API, the documents taken, the kinds, the paths, names and licenses."""

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

API = "https://api.open5e.com/v2/"
#: Where an entry's page is on the Open5e site: `<SITE>/<Kind.page>/<record key>`.
SITE = "https://open5e.com"

REPO = Path(__file__).resolve().parents[2]
#: The fetched API data (git-ignored): `documents.json`, `<endpoint>/<document>.json` and the HTTP page cache.
RAW_DIR = REPO / "var" / "open5e" / "raw"
#: The English batches and the report (committed: the translation's input).
OUT_DIR = REPO / "content" / "open5e"
#: The English names of dnd-sheet's compendium per kind, pinned at a dnd-sheet commit (`tools.open5e.dnd`).
DND_NAMES = Path(__file__).resolve().parent / "dnd_names" / "names.json"

#: The documents taken, in order of preference: when the same name is in several, the first one listed keeps it.
#: The original books first, then the reference documents that reprint them, the Kobold Press compilation last.
#: Task 4 removes a document from here when no verifiable OGL Section 15 is found for it.
INCLUDED = (
    "deepm",
    "deepmx",
    "toh",
    "vom",
    "wz",
    "tdcs",
    "a5e-ag",
    "a5e-ddg",
    "a5e-gpg",
    "spells-that-dont-suck",
    "open5e",
    "open5e-2024",
    "bfrd",
    "kp",
)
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
)
KIND_BY_ENDPOINT = {kind.endpoint: kind for kind in KINDS}

#: Open5e's license keys → the license an entry's card states. CC-BY-4.0 wins when a document has both.
LICENSE_KEYS = (("cc-by-40", "CC-BY-4.0"), ("ogl-10a", "OGL-1.0a"), ("orc", "ORC"))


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
