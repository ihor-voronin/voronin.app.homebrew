"""Feature texts on the edge of blank, shared by the domain's `effects_slice` test and PostgreSQL's `EFFECTS_SLICE`
test: both must call the same texts blank (Python's `str.strip()`: every character `str.isspace()` counts)."""

#: Blank to Python: nothing left after `strip()`. PostgreSQL's `btrim` trims only spaces, and its `[:space:]`
#: depends on the database's locale, so the newlines, tabs, NBSP and the Unicode spaces are the cases that differ.
BLANK_TEXTS = (
    "",
    " ",
    "\n",
    "\t \r\n",
    "\x0b\x0c",
    "\x1c\x1d\x1e\x1f",
    "\x85",
    "\xa0",
    "\u1680",
    "\u2000\u2003\u2007\u200a",
    "\u2028\u2029",
    "\u202f\u205f",
    "\u3000",
    " \n\xa0\u3000 ",
)
#: Not blank to Python: a letter, or a character that only looks blank (`isspace()` is false for it).
NOT_BLANK_TEXTS = (
    "а",
    " \n x \xa0",
    "\u200b",  # zero-width space
    "\ufeff",  # byte order mark
    "\u180e",  # Mongolian vowel separator: no longer a space since Unicode 6.3
    "\xad",  # soft hyphen
)
