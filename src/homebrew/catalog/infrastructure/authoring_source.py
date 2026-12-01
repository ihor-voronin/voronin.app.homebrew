"""`PublicEntrySource` over authoring's application service (wired in `homebrew.main`)."""

from dataclasses import replace

from homebrew.authoring.application.service import AuthoringService
from homebrew.authoring.domain.entry import PublicEntry
from homebrew.catalog.domain.catalog import CatalogEntry


class AuthoringCatalogSource:
    def __init__(self, authoring: AuthoringService) -> None:
        self._authoring = authoring

    def entry(self, entry_id: str) -> CatalogEntry | None:
        """With the description (`""` for a record without one: it has been read)."""
        public = self._authoring.public_entry(entry_id)
        return replace(_row(public), text_uk=public.text_uk or "") if public is not None else None

    def all(self) -> list[CatalogEntry]:
        """Without descriptions: authoring's list of every public entry loads no version body."""
        return [_row(public) for public in self._authoring.public_entries()]


def _row(public: PublicEntry) -> CatalogEntry:
    return CatalogEntry(
        entry_id=public.id,
        category=public.category,
        name_uk=public.name_uk,
        name_en=public.name_en,
        facets=dict(public.facets),
        author_sub=public.author_sub,
        show_author=public.show_author,
        latest_version=public.latest_version,
        published_at=public.published_at,
        game_system=public.game_system,
    )
