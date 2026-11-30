"""What the catalog domain refuses. The API answers `SignInRequired` with 401 `sign_in_required`."""


class CatalogError(Exception):
    """Base of the catalog domain's errors."""


class SignInRequired(CatalogError):
    """An anonymous visitor asked for a page after the first."""

    def __init__(self) -> None:
        super().__init__("Увійдіть, щоб переглянути всі записи каталогу.")
