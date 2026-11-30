"""What a card shows: the published version's content as plain values (the renderer needs no other context)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CardContent:
    """One published version `<entry_id>@<n>`. `author` is `None` when the entry hides its author."""

    entry_id: str
    n: int
    category: str
    name: str
    text: str
    data: dict
    mechanics: dict | None
    author: str | None
