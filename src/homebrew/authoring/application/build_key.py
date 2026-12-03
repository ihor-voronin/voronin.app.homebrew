"""The build key: which builder and which contract a stored draft hash was computed with.

A draft's hash (`AuthoringService._draft_hash`) is what publishing would hash, so it depends on the draft and on the
code and files that turn a draft into records and check them. The key is the SHA-256 of all of that: the contract's
own fingerprint (`FormatContract.fingerprint`: its files and its checking code) and the source of the domain modules
that build, complete and hash a draft. Any release that changes one of them gets another key, and every stored hash
computed under the old one stops counting (see `0002_entries_draft_hash.sql`). Line endings are normalised, so a
checkout with CRLF gives the same key as the image.

A subspecies' records also depend on its parent (merged in, `data.homebrew.parent_version`). That is no part of the
key: the service resolves the parent whenever it builds or hashes the draft, so the hash itself names the parent and
the version merged. A stored hash is the parent's at the draft's last save: a parent's new version shows on the
subspecies' next save (or publish), never by itself, as nothing cascades from a parent to its subspecies.
"""

import hashlib
from collections.abc import Iterable
from importlib import resources

from homebrew.authoring.domain.contract import FormatContract

#: What a draft's records come from, in `homebrew.authoring.domain`: `build` (`build_records` and the builders,
#: and its `slot_tables.json`), `completeness` and `dnd_reference` with its pinned `dnd_reference.json` (the dnd
#: classes and spells a subclass may name, the dnd species a subspecies is merged with), `draft` (parsing),
#: `effects` (the effects' key order and rules), `limits` (how long a field may be) and `entry` (`content_hash`).
BUILDER_FILES = (
    "build.py",
    "slot_tables.json",
    "completeness.py",
    "effects.py",
    "limits.py",
    "dnd_reference.py",
    "dnd_reference.json",
    "draft.py",
    "entry.py",
)


def build_key(contract: FormatContract) -> str:
    domain = resources.files("homebrew.authoring.domain")
    return key_of(contract.fingerprint, ((name, domain.joinpath(name).read_bytes()) for name in BUILDER_FILES))


def key_of(fingerprint: str, files: Iterable[tuple[str, bytes]]) -> str:
    """The key of a contract fingerprint and the builder files' `(name, bytes)`, CRLF read as LF."""
    digest = hashlib.sha256()
    digest.update(fingerprint.encode("ascii"))
    for name, content in files:
        digest.update(b"\0" + name.encode("ascii") + b"\0")
        digest.update(content.replace(b"\r\n", b"\n"))
    return digest.hexdigest()
