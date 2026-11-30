"""Errors any context may raise for the API to answer with: an RFC 9457 problem (`homebrew.web.problem`)."""


class AppError(Exception):
    """`status`, a short `title`, a `detail` saying what to do (Ukrainian, for the reader) and a machine `code`."""

    status = 400
    title = "Некоректний запит"
    detail = "Перевірте запит і спробуйте ще раз."
    code = "bad_request"

    def __init__(self, detail: str | None = None) -> None:
        if detail is not None:
            self.detail = detail
        super().__init__(self.detail)


class Unauthorized(AppError):
    status = 401
    title = "Потрібно увійти"
    detail = "Увійдіть через id.voronin.app, щоб продовжити."
    code = "unauthorized"
