"""What a card shows: the published version's content as plain values (the renderer needs no other context)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CardContent:
    """One published version `<entry_id>@<n>`. `author` is `None` when the entry hides its author. `credit` is the
    open-licensed source the card must credit (an open material's own, or the one a fork is based on), else `None`."""

    entry_id: str
    n: int
    category: str
    name: str
    text: str
    data: dict
    mechanics: dict | None
    author: str | None
    credit: str | None = None
