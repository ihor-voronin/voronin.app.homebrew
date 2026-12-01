"""The format contract port: what a built record must satisfy so that dnd-sheet reads it like a book entry."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Problem:
    """One thing a record breaks: `path` is dotted (`mechanics.hit_die`, `data.level`), the message is the author's;
    `code` names the kind of problem when a client may act on it (`subclass_spell_unavailable`)."""

    path: str
    message_uk: str
    code: str | None = None


class FormatContract(Protocol):
    #: SHA-256 hex of everything the checks depend on (the contract's content and the checking code), so a stored
    #: result of building and checking a draft can tell it was made under another contract.
    fingerprint: str

    def data_keys(self, category: str) -> tuple[str, ...]:
        """The category's compendium `data` keys in the contract's order."""
        ...

    def effect_keys(self) -> dict:
        """The closed key lists of the effects schema, by the names of `effect_labels.SIMPLE` and `TARGET_LISTS` (and
        `item_base` by kind): what the editor offers for each key an effect names."""
        ...

    def problems(self, category: str, compendium: dict, mechanics: dict | None) -> list[Problem]:
        """Everything the compendium and mechanics records break; empty means dnd-sheet can read them."""
        ...
