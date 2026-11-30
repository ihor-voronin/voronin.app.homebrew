"""Authors that are not id.voronin.app accounts: the site itself, as the author of what it imports.

A system `sub` starts with `system:`, which id never issues (its subs are ZITADEL's numeric ids), so it can never
sign in or be merged into an account (identity refuses both). Its entries are written by the import command only.
"""

SYSTEM_PREFIX = "system:"

#: The author of entries imported from open-licensed books (Open5e documents under CC-BY-4.0, OGL 1.0a or ORC).
OPEN_MATERIALS_SUB = "system:open-materials"
OPEN_MATERIALS_NAME = "Відкриті матеріали"

#: Display name by system `sub`.
SYSTEM_AUTHORS = {OPEN_MATERIALS_SUB: OPEN_MATERIALS_NAME}


def is_system(sub: str) -> bool:
    return sub.startswith(SYSTEM_PREFIX)
