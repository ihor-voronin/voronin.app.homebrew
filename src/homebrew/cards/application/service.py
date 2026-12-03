"""The cards use cases: draw the card of a published version and serve it (drawing it when it is missing)."""

import logging
from dataclasses import dataclass

from homebrew.authoring.application.service import AuthoringService
from homebrew.authoring.domain.dnd_reference import dnd_labels
from homebrew.authoring.domain.entry import EntryVersion, HomebrewEntry
from homebrew.cards.domain.card import CardContent
from homebrew.cards.domain.ports import CardRenderer, CardStore
from homebrew.identity.application.auth import AuthService

logger = logging.getLogger("homebrew.cards")


@dataclass(frozen=True)
class CardImage:
    png: bytes
    #: The entry is shared (`link` or `public`; its card is public, cached for an hour: R18); else it is its
    #: author's private one.
    shared: bool


class CardService:
    def __init__(
        self, authoring: AuthoringService, auth: AuthService, renderer: CardRenderer, store: CardStore
    ) -> None:
        self._authoring = authoring
        self._auth = auth
        self._renderer = renderer
        self._store = store

    def draw(self, author_sub: str, entry_id: str, n: int) -> bytes:
        """Draws the card of the version and stores it (replacing a stored one: drawing is idempotent)."""
        entry, version = self._authoring.published_version(author_sub, entry_id, n)
        png = self._renderer.render(self._content(entry, version))
        self._store.save(entry_id, n, png)
        return png

    def card(self, sub: str | None, entry_id: str, n: int) -> CardImage:
        """The card of version `n` for a reader allowed to see it (authoring's `published_version` decides: `NotFound`
        otherwise). A card that has not been drawn yet is drawn now and stored."""
        entry, version = self._authoring.published_version(sub, entry_id, n)
        png = self._store.png(entry_id, n)
        if png is None:
            png = self._renderer.render(self._content(entry, version))
            self._store.save(entry_id, n, png)
        return CardImage(png, entry.visibility.shared)

    def forget(self, entry_id: str) -> None:
        """Drops the stored cards of the entry (what they show may have changed): each is drawn again on demand."""
        self._store.clear(entry_id)

    def _content(self, entry: HomebrewEntry, version: EntryVersion) -> CardContent:
        record = version.compendium
        return CardContent(
            entry_id=entry.id,
            n=version.n,
            category=entry.category,
            name=record.get("name_uk") or record.get("name_en") or "",
            text=record.get("text_uk") or "",
            data=record.get("data") or {},
            mechanics=version.mechanics,
            author=self._author(entry),
            credit=self._credit(entry),
            language_labels=dnd_labels("languages"),
        )

    def _credit(self, entry: HomebrewEntry) -> str | None:
        """«<ліцензія> · Джерело: <книга>, <видавець>» of an open material, «<ліцензія> · На основі: …» of a fork of
        one. The license first: a credit too long for the card's line is cut at its end, so the book's name loses
        letters, never the license."""
        label, source = "Джерело", self._authoring.source_of(entry.id)
        if source is None:
            label, source = "На основі", self._authoring.based_on(entry.id)
        if source is None:
            return None
        book = ", ".join(part for part in (source.document_title, source.publisher) if part.strip())
        return f"{source.license} · {label}: {book}"

    def _author(self, entry: HomebrewEntry) -> str | None:
        if not entry.show_author:
            return None
        user = self._auth.user(entry.author_sub)
        return user.name if user is not None and user.name else None
