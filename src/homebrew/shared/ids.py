"""Id generation. An entry id is `hb-` and 10 random characters of `[a-z2-7]` (50 bits), from `secrets`."""

import secrets

ALPHABET = "abcdefghijklmnopqrstuvwxyz234567"
ENTRY_PREFIX = "hb-"
ENTRY_SUFFIX_LENGTH = 10


def new_entry_id() -> str:
    return ENTRY_PREFIX + "".join(secrets.choice(ALPHABET) for _ in range(ENTRY_SUFFIX_LENGTH))
