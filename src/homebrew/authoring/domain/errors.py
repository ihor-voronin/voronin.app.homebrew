"""What the authoring domain refuses. The API turns these into 403, 404, 409, 413 and 429."""

from homebrew.authoring.domain.contract import Problem


class AuthoringError(Exception):
    """Base of the authoring domain's errors."""


class NotFound(AuthoringError):
    def __init__(self, entry_id: str) -> None:
        super().__init__(f"Запису {entry_id} немає")
        self.entry_id = entry_id


class NotAuthor(AuthoringError):
    def __init__(self, entry_id: str) -> None:
        super().__init__(f"Запис {entry_id} належить іншому автору")
        self.entry_id = entry_id


class StaleDraft(AuthoringError):
    """The draft was saved from an older revision than the stored one."""

    def __init__(self, entry_id: str, expected_rev: int) -> None:
        super().__init__(f"Чернетку {entry_id} уже змінено (ревізія {expected_rev} застаріла)")
        self.entry_id = entry_id
        self.expected_rev = expected_rev


class VersionConflict(AuthoringError):
    """A version was added that is not the next number (two publishes raced)."""

    def __init__(self, entry_id: str, n: int) -> None:
        super().__init__(f"Версія {n} запису {entry_id} не наступна")
        self.entry_id = entry_id
        self.n = n


class LimitReached(AuthoringError):
    pass


class DraftTooLarge(AuthoringError):
    def __init__(self, size: int, limit: int) -> None:
        super().__init__(f"Чернетка завелика: {size} байтів, ліміт {limit}")
        self.size = size
        self.limit = limit


class ArchivedEntry(AuthoringError):
    """An archived (deleted) entry is read-only for its author."""

    def __init__(self, entry_id: str) -> None:
        super().__init__(f"Запис {entry_id} в архіві: його не можна змінювати")
        self.entry_id = entry_id


class CategoryLocked(AuthoringError):
    def __init__(self, entry_id: str) -> None:
        super().__init__(f"Категорію запису {entry_id} не можна змінити після першої публікації")
        self.entry_id = entry_id


class ImportRejected(AuthoringError):
    """An open material the import command cannot store: its draft does not build, or the record it updates is of
    another category. Nothing is written. Never raised by an HTTP route (only the import command imports)."""

    def __init__(self, source_key: str, problems: list[Problem]) -> None:
        reasons = "; ".join(f"{problem.path}: {problem.message_uk}" for problem in problems)
        super().__init__(f"{source_key}: {reasons}")
        self.source_key = source_key
        self.problems = problems
