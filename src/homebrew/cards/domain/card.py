"""What a card shows: the published version's content as plain values (the renderer needs no other context)."""

from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class CardContent:
    """One published version `<entry_id>@<n>`. `author` is `None` when the entry hides its author. `credit` is the
    open-licensed source the card must credit (an open material's own, or the one a fork is based on), else `None`.
    `language_labels`: dnd's Ukrainian label of each language key (the pinned `labels.languages`), for «Мови»; a key
    without one is shown as it is."""

    entry_id: str
    n: int
    category: str
    name: str
    text: str
    data: dict
    mechanics: dict | None
    author: str | None
    credit: str | None = None
    language_labels: Mapping[str, str] = field(default_factory=dict)
