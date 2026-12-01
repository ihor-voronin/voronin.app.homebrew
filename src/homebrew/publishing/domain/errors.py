"""What the publishing context refuses. The API answers with a problem: 401, 503, 422 or 404."""


class PublishingError(Exception):
    """Base of the publishing domain's errors."""


class InvalidDndToken(PublishingError):
    """dnd-sheet's token is missing or fails a check. The message says which, for the server log only: the caller
    always gets the same 401."""


class DndKeysUnavailable(PublishingError):
    """dnd-sheet's keys cannot be had (not configured, or its JWKS could not be fetched): nothing can be verified."""


class TooManyIds(PublishingError):
    def __init__(self, count: int, limit: int) -> None:
        super().__init__(f"Не більше {limit} id за запит, а надіслано {count}")
        self.count = count
        self.limit = limit


class NotServed(PublishingError):
    """The record dnd asked for is not served: the entry is unknown, not public now, archived, or has no such
    version."""

    def __init__(self, entry_id: str, n: int) -> None:
        super().__init__(f"Запису {entry_id}@{n} немає")
        self.entry_id = entry_id
        self.n = n


class InvalidDndQuery(PublishingError):
    """A query parameter of dnd's catalog that cannot be answered: `path` names it, the message says why."""

    def __init__(self, path: str, message: str) -> None:
        super().__init__(message)
        self.path = path
