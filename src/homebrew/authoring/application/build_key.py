"""The build key: which builder and which contract a stored draft hash was computed with.

A draft's hash (`AuthoringService._draft_hash`) is what publishing would hash, so it depends on the draft and on the
code and files that turn a draft into records and check them. The key is the SHA-256 of all of that: the contract's
own fingerprint (`FormatContract.fingerprint`: its files and its checking code) and the source of the domain modules
that build, complete and hash a draft. Any release that changes one of them gets another key, and every stored hash
computed under the old one stops counting (see `0002_entries_draft_hash.sql`). Line endings are normalised, so a
checkout with CRLF gives the same key as the image.
"""

import hashlib
from importlib import resources

from homebrew.authoring.domain.contract import FormatContract

#: What a draft's records come from, in `homebrew.authoring.domain`: `build` (and its `slot_tables.json`),
#: `completeness`, `draft` (parsing) and `entry` (`content_hash`).
BUILDER_FILES = ("build.py", "slot_tables.json", "completeness.py", "draft.py", "entry.py")


def build_key(contract: FormatContract) -> str:
    digest = hashlib.sha256()
    digest.update(contract.fingerprint.encode("ascii"))
    domain = resources.files("homebrew.authoring.domain")
    for name in BUILDER_FILES:
        digest.update(b"\0" + name.encode("ascii") + b"\0")
        digest.update(domain.joinpath(name).read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()
