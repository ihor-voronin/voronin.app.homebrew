"""The cards subscribers on the event bus."""

import logging

from homebrew.cards.application.service import CardService
from homebrew.shared.events import EventBus, VersionPublished, VisibilityChanged

logger = logging.getLogger("homebrew.cards")


def subscribe(bus: EventBus, cards: CardService) -> None:
    bus.subscribe(VersionPublished, lambda event: on_version_published(cards, event))
    bus.subscribe(VisibilityChanged, lambda event: on_sharing_changed(cards, event))


def on_version_published(cards: CardService, event: VersionPublished) -> None:
    """Draws the new version's card. A failure is logged and swallowed: the card is drawn on first request instead,
    and a render problem never fails the publish."""
    try:
        cards.draw(event.author_sub, event.entry_id, event.n)
    except Exception:
        logger.exception("card of %s@%s was not drawn", event.entry_id, event.n)


def on_sharing_changed(cards: CardService, event: VisibilityChanged) -> None:
    """Sharing settings include whether the author is named: cards drawn with the old setting are dropped."""
    try:
        cards.forget(event.entry_id)
    except Exception:
        logger.exception("cards of %s were not dropped", event.entry_id)
