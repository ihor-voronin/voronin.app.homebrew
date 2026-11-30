"""The cards subscribers on the event bus."""

import logging

from homebrew.cards.application.service import CardService
from homebrew.shared.events import (
    EntryArchived,
    EntrySourceChanged,
    EventBus,
    SharingChanged,
    VersionPublished,
)

logger = logging.getLogger("homebrew.cards")


def subscribe(bus: EventBus, cards: CardService, *, draw: bool = True) -> None:
    """`draw`: draw each new version's card at once (the app). Without it (the import command, thousands of
    versions no one may look at) a card is drawn on its first request; stored cards are still dropped when what they
    show changes."""
    if draw:
        bus.subscribe(VersionPublished, lambda event: on_version_published(cards, event))
    bus.subscribe(SharingChanged, lambda event: on_sharing_changed(cards, event))
    bus.subscribe(EntrySourceChanged, lambda event: on_source_changed(cards, event))
    bus.subscribe(EntryArchived, lambda event: on_archived(cards, event))


def on_version_published(cards: CardService, event: VersionPublished) -> None:
    """Draws the new version's card. A failure is logged and swallowed: the card is drawn on first request instead,
    and a render problem never fails the publish."""
    try:
        cards.draw(event.author_sub, event.entry_id, event.n)
    except Exception:
        logger.exception("card of %s@%s was not drawn", event.entry_id, event.n)


def on_sharing_changed(cards: CardService, event: SharingChanged) -> None:
    """Sharing settings include whether the author is named: cards drawn with the old setting are dropped."""
    try:
        cards.forget(event.entry_id)
    except Exception:
        logger.exception("cards of %s were not dropped", event.entry_id)


def on_source_changed(cards: CardService, event: EntrySourceChanged) -> None:
    """The credit line of an open material's cards names its source: cards drawn with the old one are dropped."""
    try:
        cards.forget(event.entry_id)
    except Exception:
        logger.exception("cards of %s were not dropped", event.entry_id)


def on_archived(cards: CardService, event: EntryArchived) -> None:
    """A deleted (or withdrawn) entry keeps no stored cards; a character's snapshot still gets one drawn on demand."""
    try:
        cards.forget(event.entry_id)
    except Exception:
        logger.exception("cards of %s were not dropped", event.entry_id)
