"""The aggregate: one player's `Library`, the entries of others they saved (their own are listed from authoring)."""

from dataclasses import dataclass, field

from homebrew.library.domain.errors import NotSaveable


@dataclass(frozen=True)
class EntryView:
    """What the library knows of an entry, from the latest published version (name and category stay known after
    the entry turns private or is archived). `author_name` is set only when the author shows it."""

    entry_id: str
    author_sub: str
    category: str
    name_uk: str
    author_name: str | None
    latest_version: int
    shared: bool  # visibility `link` or `public`
    archived: bool

    @property
    def saveable(self) -> bool:
        return self.shared and not self.archived and self.latest_version >= 1


@dataclass
class Library:
    sub: str
    saved: list[str] = field(default_factory=list)

    def save(self, entry: EntryView) -> bool:
        """Adds a shared, unarchived, published entry of someone else; `True` when it is new. One's own entry is a
        no-op (it is already in the library as created). Anything else is `NotSaveable`."""
        if entry.author_sub == self.sub:
            return False
        if not entry.saveable:
            raise NotSaveable(entry.entry_id)
        if entry.entry_id in self.saved:
            return False
        self.saved.append(entry.entry_id)
        return True

    def unsave(self, entry_id: str) -> bool:
        """Removes a saved entry; `True` when it was there."""
        if entry_id not in self.saved:
            return False
        self.saved.remove(entry_id)
        return True
