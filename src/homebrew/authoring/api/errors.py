"""The authoring domain errors as problem+json (Ukrainian, short, with what to do)."""

from fastapi import FastAPI, Request
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from homebrew.authoring.application.service import AuthoringService
from homebrew.authoring.domain.errors import (
    ArchivedEntry,
    AuthoringError,
    CategoryLocked,
    DraftTooLarge,
    LimitReached,
    NotAuthor,
    NotFound,
    StaleDraft,
    VersionConflict,
)
from homebrew.web.problem import problem

NOT_FOUND = ("Не знайдено", "Такого запису немає або він недоступний. Перевірте посилання.")
SAFE_METHODS = frozenset({"GET", "HEAD"})


def install_authoring_errors(app: FastAPI) -> None:
    @app.exception_handler(AuthoringError)
    async def authoring_error(request: Request, exc: AuthoringError) -> Response:
        if isinstance(exc, NotAuthor):
            # A private entry of another author looks exactly like a missing one. A write on a shared entry of
            # another author is a plain "no"; a read (the draft) reveals nothing.
            service: AuthoringService = request.app.state.authoring
            shared = request.method not in SAFE_METHODS and await run_in_threadpool(service.is_shared, exc.entry_id)
            if shared:
                return problem(403, "Це не ваш запис", "Змінювати запис може лише його автор.", "forbidden", request)
            return problem(404, *NOT_FOUND, "not_found", request)
        answer = _answer(exc)
        if answer is None:
            raise exc  # an unknown AuthoringError is a bug: the generic 500 answers it
        return problem(*answer, request)


_STATIC: dict[type[AuthoringError], tuple[int, str, str, str]] = {
    NotFound: (404, *NOT_FOUND, "not_found"),
    ArchivedEntry: (410, "Запис видалено", "Автор видалив цей запис.", "gone"),
    StaleDraft: (
        409,
        "Запис змінено в іншій вкладці",
        "Оновіть сторінку, щоб побачити останню версію.",
        "stale_draft",
    ),
    CategoryLocked: (409, "Тип запису змінити не можна", "Після першої публікації тип запису фіксований.", "conflict"),
    VersionConflict: (409, "Публікація не вдалася", "Хтось опублікував одночасно. Спробуйте ще раз.", "conflict"),
}


def _answer(exc: AuthoringError) -> tuple[int, str, str, str] | None:
    """(status, title, detail, code) of the error, or None for one not listed here."""
    if isinstance(exc, LimitReached):  # the message says which limit
        return (429, "Ліміт вичерпано", f"{exc}. Спробуйте пізніше або видаліть непотрібне.", "limit")
    if isinstance(exc, DraftTooLarge):
        detail = f"Чернетка займає {exc.size // 1024} КБ, а можна не більше {exc.limit // 1024} КБ. Скоротіть текст."
        return (413, "Чернетка завелика", detail, "too_large")
    return _STATIC.get(type(exc))
