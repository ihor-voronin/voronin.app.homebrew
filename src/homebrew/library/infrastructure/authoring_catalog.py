"""`EntryCatalog` over authoring's and identity's application services (wired in `homebrew.main`)."""

from collections.abc import Callable

from homebrew.authoring.application.service import AuthoringService, EntryRecord
from homebrew.authoring.domain.entry import Visibility
from homebrew.library.domain.library import EntryView


class AuthoringCatalog:
    def __init__(self, authoring: AuthoringService, author_name: Callable[[str], str | None]) -> None:
        self._authoring = authoring
        self._author_name = author_name

    def view(self, entry_id: str) -> EntryView | None:
        record = self._authoring.record(entry_id)
        return None if record is None else self._view(record)

    def by_author(self, sub: str) -> list[EntryView]:
        return [self._view(record) for record in self._authoring.records_of(sub)]

    def _view(self, record: EntryRecord) -> EntryView:
        entry = record.entry
        name = record.latest.compendium.get("name_uk") if record.latest else None
        return EntryView(
            entry_id=entry.id,
            author_sub=entry.author_sub,
            category=entry.category,
            name_uk=name or entry.draft.name_uk,
            author_name=self._author_name(entry.author_sub) if entry.show_author else None,
            latest_version=entry.latest_version,
            shared=entry.visibility is Visibility.LINK,
            archived=entry.archived_at is not None,
        )
