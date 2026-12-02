"""An author's public handle (plan 2026-12-02-catalog-facets, decision D3 as re-ruled): what the catalog shows of an
author besides their name, and what `?author=` takes, so a page can link «all of this author's entries» without
ever showing the raw `sub`.

A handle is a random token (`new_handle`: `"a"` and 10 base32 letters from `secrets`, 50 bits), never derived from
the `sub`: id's subs are guessable (a timestamp, a small sequence, a fixed machine id), so any hash of one could be
reversed by trying them all. The catalog store keeps one handle per author (`sub` → handle), made the first time a
row of theirs that shows the author is written, and never changed after. It is only ever shown for an entry that
shows its author, and the filter matches only such entries, so a handle tells nothing the author's name on the page
does not."""

import re
import secrets

#: A handle's shape, as `?author=` takes it (anything else is a 422; a well-shaped unknown one finds nothing).
HANDLE = re.compile(r"a[a-z2-7]{10}")
#: The base32 alphabet (RFC 4648), lower case.
ALPHABET = "abcdefghijklmnopqrstuvwxyz234567"


def new_handle() -> str:
    """A fresh random handle."""
    return "a" + "".join(secrets.choice(ALPHABET) for _ in range(10))
