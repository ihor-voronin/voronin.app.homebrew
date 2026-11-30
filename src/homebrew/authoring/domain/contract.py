"""The format contract port: what a built record must satisfy so that dnd-sheet reads it like a book entry."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Problem:
    """One thing a record breaks: `path` is dotted (`mechanics.hit_die`, `data.level`), the message is the author's."""

    path: str
    message_uk: str


class FormatContract(Protocol):
    def problems(self, category: str, compendium: dict, mechanics: dict | None) -> list[Problem]:
        """Everything the compendium and mechanics records break; empty means dnd-sheet can read them."""
        ...
