"""`EntryCatalog` over authoring's and identity's application services (wired in `homebrew.main`).

Built from authoring's entry summaries (no drafts, no version bodies): one query for an author's entries or for a
list of ids, plus one for the names of the authors shown.
"""

from collections.abc import Callable, Iterable

from homebrew.authoring.application.service import AuthoringService
from homebrew.authoring.domain.entry import EntrySummary, Visibility
from homebrew.library.domain.library import EntryView


class AuthoringCatalog:
    def __init__(self, authoring: AuthoringService, author_names: Callable[[Iterable[str]], dict[str, str]]) -> None:
        """`author_names`: display name by `sub` for the given subs, in one lookup (unknown subs left out)."""
        self._authoring = authoring
        self._author_names = author_names

    def view(self, entry_id: str) -> EntryView | None:
        return self.views_of([entry_id]).get(entry_id)

    def views_of(self, ids: list[str]) -> dict[str, EntryView]:
        return {view.entry_id: view for view in self._views(self._authoring.summaries(ids))}

    def by_author(self, sub: str) -> list[EntryView]:
        return self._views(self._authoring.summaries_of(sub))

    def _views(self, summaries: list[EntrySummary]) -> list[EntryView]:
        shown = {summary.author_sub for summary in summaries if summary.show_author}
        names = self._author_names(shown) if shown else {}
        return [
            EntryView(
                entry_id=summary.id,
                author_sub=summary.author_sub,
                category=summary.category,
                # The latest version's name: it stays known after the entry turns private or is archived.
                name_uk=summary.latest_name_uk or summary.name_uk,
                author_name=names.get(summary.author_sub) if summary.show_author else None,
                latest_version=summary.latest_version,
                shared=summary.visibility is Visibility.LINK,
                archived=summary.archived_at is not None,
            )
            for summary in summaries
        ]
