"""What dnd-sheet reads, server to server: a player's library as published versions, and the latest version numbers.

Composed from the library's and authoring's application services; the caller is identified only by dnd-sheet's
token (`DndTokenVerifier`), never by a browser session.
"""

import hashlib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from homebrew.authoring.application.service import AuthoringService
from homebrew.library.application.service import LibraryItem, LibraryService
from homebrew.publishing.domain.errors import DndKeysUnavailable, TooManyIds
from homebrew.publishing.domain.ports import DndTokenVerifier

#: Ids one `latest_versions` call may ask about.
MAX_IDS = 200


@dataclass(frozen=True)
class DndEntry:
    """The latest published version of one library entry, as dnd-sheet takes it."""

    id: str
    category: str
    version: int
    compendium: dict
    mechanics: dict | None


@dataclass(frozen=True)
class LibraryState:
    """The available items of a player's library and their tag: the SHA-256 hex of the sorted `<id>@<n>` list.
    Versions never change once published, so equal tags mean equal content; the tag is known before any version
    is loaded, which lets an unchanged library be answered with 304 cheaply."""

    sub: str
    items: tuple[LibraryItem, ...]
    tag: str


class PublishingService:
    def __init__(
        self, library: LibraryService, authoring: AuthoringService, verifier: DndTokenVerifier | None
    ) -> None:
        self._library = library
        self._authoring = authoring
        #: `None` when `HOMEBREW_DND_JWKS_URL` is not set: nothing can be verified.
        self._verifier = verifier

    def reader(self, token: str) -> str:
        """The player's `sub` dnd-sheet's token speaks for (`InvalidDndToken`, `DndKeysUnavailable`)."""
        if self._verifier is None:
            raise DndKeysUnavailable("HOMEBREW_DND_JWKS_URL не задано")
        return self._verifier.verify(token)

    def library_state(self, sub: str) -> LibraryState:
        """Created and saved entries that are available: a saved entry that turned private or was archived is
        left out (dnd-sheet's characters keep their own snapshot of what they took)."""
        items = tuple(item for item in self._library.items(sub) if item.available)
        return LibraryState(sub, items, library_tag((item.entry_id, item.latest_version) for item in items))

    def library_entries(self, state: LibraryState) -> Iterator[DndEntry]:
        """The versions behind `state`, in its order. Authoring checks the reader may read each one (an entry that
        turned private a moment ago is left out) before this returns; the bodies come lazily, a few per query, so
        the caller can stream them instead of holding a whole library (up to ~0.5 MB a version) in memory."""
        versions = self._authoring.published_versions(
            state.sub, ((item.entry_id, item.latest_version) for item in state.items)
        )
        return (
            DndEntry(summary.id, summary.category, version.n, version.compendium, version.mechanics)
            for summary, version in versions
        )

    def latest_versions(self, sub: str, ids: list[str]) -> dict[str, int]:
        """`{id: n}` for the entries `sub` may read (its own, or shared: `link` or `public`);
        private entries of others, unknown and malformed ids are left out alike. One query whatever the number of
        ids."""
        if len(ids) > MAX_IDS:
            raise TooManyIds(len(ids), MAX_IDS)
        return self._authoring.latest_numbers(sub, ids)


def library_tag(pairs: Iterable[tuple[str, int]]) -> str:
    listed = sorted(f"{entry_id}@{n}" for entry_id, n in pairs)
    return hashlib.sha256("\n".join(listed).encode("utf-8")).hexdigest()
