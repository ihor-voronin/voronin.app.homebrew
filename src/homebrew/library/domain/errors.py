"""What the library domain refuses. The API answers it with 404."""


class LibraryError(Exception):
    """Base of the library domain's errors."""


class NotSaveable(LibraryError):
    """The entry cannot be saved: unknown, private, archived or never published. All look alike to the caller, so
    a private entry's existence is not revealed."""

    def __init__(self, entry_id: str) -> None:
        super().__init__(f"Запис {entry_id} не можна зберегти")
        self.entry_id = entry_id
