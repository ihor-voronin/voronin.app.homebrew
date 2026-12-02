"""`PublicEntrySource` over authoring's application service (wired in `homebrew.main`)."""

from collections.abc import Iterator
from dataclasses import replace

from homebrew.authoring.application.service import AuthoringService
from homebrew.authoring.domain.effects import record_effects
from homebrew.authoring.domain.entry import PublicEntry
from homebrew.catalog.domain.catalog import CatalogEntry
from homebrew.catalog.domain.effect_facets import effect_facets
from homebrew.catalog.domain.kind_facets import kind_facets


class AuthoringCatalogSource:
    def __init__(self, authoring: AuthoringService) -> None:
        self._authoring = authoring

    def entry(self, entry_id: str) -> CatalogEntry | None:
        """Read whole: with the description (`""` for a record without one: it has been read) and the effect facets
        (`effect_facets` of `record_effects`, from the slice of the record authoring reads for one entry, its
        mechanics keys included)."""
        public = self._authoring.public_entry(entry_id)
        if public is None:
            return None
        row = _row(public)
        record = public.effects_record or {"data": {}}
        facets = effect_facets(
            row.category, row.facets.get("type"), record["data"], record_effects(record), record.get("mechanics")
        )
        return replace(row, text_uk=public.text_uk or "", facets=row.facets | facets)

    def batches(self, size: int) -> Iterator[list[CatalogEntry]]:
        """Without descriptions (authoring's pages load no version body), a page of `size` by id at a time."""
        after: str | None = None
        while page := self._authoring.public_entries_after(after, size):
            yield [_row(public) for public in page]
            after = page[-1].id


def _row(public: PublicEntry) -> CatalogEntry:
    """The row of a public entry: its facets are the catalog's of what authoring picked (`kind_facets`)."""
    return CatalogEntry(
        entry_id=public.id,
        category=public.category,
        name_uk=public.name_uk,
        name_en=public.name_en,
        facets=kind_facets(public.category, public.facets),
        author_sub=public.author_sub,
        show_author=public.show_author,
        latest_version=public.latest_version,
        published_at=public.published_at,
        game_system=public.game_system,
    )
