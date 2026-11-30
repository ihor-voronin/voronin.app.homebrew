"""In-memory stand-ins for the library's ports."""

from datetime import datetime

from homebrew.library.domain.library import EntryView


class InMemoryLibraryStore:
    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], datetime] = {}

    def save(self, sub: str, entry_id: str, now: datetime) -> None:
        self.rows.setdefault((sub, entry_id), now)

    def unsave(self, sub: str, entry_id: str) -> None:
        self.rows.pop((sub, entry_id), None)

    def saved(self, sub: str) -> list[str]:
        mine = sorted((at, entry_id) for (s, entry_id), at in self.rows.items() if s == sub)
        return [entry_id for _, entry_id in mine]

    def reassign(self, from_sub: str, to_sub: str) -> None:
        for (sub, entry_id), at in list(self.rows.items()):
            if sub == from_sub:
                self.rows.setdefault((to_sub, entry_id), at)
                del self.rows[(sub, entry_id)]


class FakeCatalog:
    def __init__(self) -> None:
        self.views: dict[str, EntryView] = {}

    def add(self, entry_id: str, author_sub: str = "sub-alice", **changes) -> EntryView:
        view = EntryView(
            **{
                "entry_id": entry_id,
                "author_sub": author_sub,
                "category": "spell",
                "name_uk": f"Назва {entry_id}",
                "author_name": "Аліса",
                "latest_version": 1,
                "shared": True,
                "archived": False,
                **changes,
            }
        )
        self.views[entry_id] = view
        return view

    def view(self, entry_id: str) -> EntryView | None:
        return self.views.get(entry_id)

    def views_of(self, ids: list[str]) -> dict[str, EntryView]:
        return {i: self.views[i] for i in ids if i in self.views}

    def by_author(self, sub: str) -> list[EntryView]:
        return [v for v in self.views.values() if v.author_sub == sub]
