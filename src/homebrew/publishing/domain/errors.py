"""What the publishing context refuses. The API answers with a problem: 401, 503 or 422."""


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
