"""Ports of the cards context, implemented in `infrastructure`."""

from typing import Protocol

from homebrew.cards.domain.card import CardContent


class CardRenderer(Protocol):
    def render(self, card: CardContent) -> bytes:
        """The card as a PNG, 750 x 1050."""
        ...


class CardStore(Protocol):
    def png(self, entry_id: str, n: int) -> bytes | None:
        """The stored card of the version, or `None` when it has not been drawn."""
        ...

    def save(self, entry_id: str, n: int, png: bytes) -> None:
        """Stores (or replaces) the card of the version."""
        ...

    def clear(self, entry_id: str) -> None:
        """Forgets every stored card of the entry, so each is drawn again when asked for."""
        ...
