"""Errors under `/api` as RFC 9457 problems (`application/problem+json`), never HTML and never a stack trace.

Body: `type` (`about:blank`), `status`, `title` (short, Ukrainian), `detail` (what to do, Ukrainian), `instance`
(the request path) and `code` (machine-readable); extensions (such as `problems` of a validation error) are added
as top-level members. Paths outside `/api` answer with the brand's status pages (`homebrew.web.status_pages`).
"""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from homebrew.shared.errors import AppError
from homebrew.web.errors import report_unhandled
from homebrew.web.status_pages import status_page

logger = logging.getLogger("homebrew.web")

MEDIA_TYPE = "application/problem+json"
API_PREFIX = "/api/"

#: Title, detail and code by status for FastAPI's own HTTP errors (routing 404/405 and `HTTPException`).
_HTTP = {
    400: ("Некоректний запит", "Перевірте запит і спробуйте ще раз.", "bad_request"),
    401: ("Потрібно увійти", "Увійдіть через id.voronin.app, щоб продовжити.", "unauthorized"),
    403: ("Доступ заборонено", "У вас немає доступу до цього.", "forbidden"),
    404: ("Не знайдено", "Такої адреси немає. Перевірте посилання.", "not_found"),
    405: ("Метод не підтримується", "Ця адреса не приймає такий запит.", "method_not_allowed"),
    409: ("Конфлікт", "Дані вже змінилися. Оновіть сторінку й спробуйте ще раз.", "conflict"),
    413: ("Завеликий запит", "Зменште обсяг даних і спробуйте ще раз.", "too_large"),
    429: ("Забагато запитів", "Зачекайте трохи й спробуйте ще раз.", "too_many_requests"),
}


class ProblemResponse(JSONResponse):
    media_type = MEDIA_TYPE


def problem(status: int, title: str, detail: str, code: str, request: Request, **extensions: Any) -> JSONResponse:
    body = {
        "type": "about:blank",
        "status": status,
        "title": title,
        "detail": detail,
        "instance": request.url.path,
        "code": code,
        **extensions,
    }
    return ProblemResponse(body, status_code=status)


def is_api(request: Request) -> bool:
    return request.url.path.startswith(API_PREFIX)


def install_problem_handlers(app: FastAPI) -> None:
    """Under `/api`: `AppError`, FastAPI's HTTP and validation errors and every unhandled exception (a 500, logged
    here with its traceback; the body says nothing about it). Elsewhere the same errors are the brand's status
    page with the real status (a browser navigation never gets JSON)."""

    @app.exception_handler(AppError)
    async def app_error(request: Request, exc: AppError) -> Response:
        if not is_api(request):
            return status_page(request, exc.status)
        return problem(exc.status, exc.title, exc.detail, exc.code, request)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> Response:
        if not is_api(request):
            page = status_page(request, exc.status_code)
            for name, value in (exc.headers or {}).items():
                page.headers[name] = value
            return page
        title, detail, code = _HTTP.get(exc.status_code, ("Помилка", "Спробуйте ще раз.", f"http_{exc.status_code}"))
        response = problem(exc.status_code, title, detail, code, request)
        for name, value in (exc.headers or {}).items():
            response.headers[name] = value
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> Response:
        if not is_api(request):
            return status_page(request, 422)
        return problem(422, "Некоректні дані", "Перевірте дані запиту й спробуйте ще раз.", "invalid", request)

    @app.middleware("http")
    async def unhandled(request: Request, call_next: Any) -> Response:
        try:
            return await call_next(request)
        except Exception as exc:
            logger.exception("Unhandled error on %s %s", request.method, request.url.path)
            report_unhandled(exc)
            if not is_api(request):
                return status_page(request, 500)
            return problem(500, "Щось зламалося з нашого боку", "Спробуйте ще раз за хвилину.", "internal", request)
