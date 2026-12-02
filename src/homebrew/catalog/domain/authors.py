"""An author's public handle (plan 2026-12-02-catalog-facets, decision D3): what the catalog shows of an author besides
their name, and what `?author=` takes, so a page can link «all of this author's entries» without ever showing the
raw `sub`. Opaque (a hash, salted with the purpose), stable (the same `sub`, the same handle) and short: `"a"` and the
first 10 characters of the base32 of `sha256("homebrew-author:" + sub)`, lower case (50 bits).

A handle is only ever shown for an entry that shows its author, and the filter matches only such entries, so a handle
tells nothing an author's name on the page does not. Migration 0009 says the same in SQL (`catalog_author_handle`,
the catalog row's generated `author_handle`; an integration test keeps them equal). Pure."""

import base64
import hashlib
import re

#: The salt: a handle is not the hash a `sub` has anywhere else.
SALT = "homebrew-author:"
#: A handle's shape, as `?author=` takes it (anything else is a 422; a well-shaped unknown one finds nothing).
HANDLE = re.compile(r"a[a-z2-7]{10}")


def author_handle(sub: str) -> str:
    """The public handle of the author `sub`."""
    digest = hashlib.sha256((SALT + sub).encode("utf-8")).digest()
    return "a" + base64.b32encode(digest).decode("ascii")[:10].lower()
