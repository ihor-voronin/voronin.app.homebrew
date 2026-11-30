"""Errors under `/api` as RFC 9457 problems (`application/problem+json`), never HTML and never a stack trace.

Body: `type` (`about:blank`), `status`, `title` (short, Ukrainian), `detail` (what to do, Ukrainian), `instance`
(the request path) and `code` (machine-readable); extensions (such as `problems` of a validation error) are added
as top-level members. Paths outside `/api` keep FastAPI's own answers.
"""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler, request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from homebrew.shared.errors import AppError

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
    here with its traceback; the body says nothing about it). Elsewhere FastAPI's own handling stays."""

    @app.exception_handler(AppError)
    async def app_error(request: Request, exc: AppError) -> Response:
        if not is_api(request):
            raise exc  # normal handling (a 500); the brand's error pages outside /api come with the SPA
        return problem(exc.status, exc.title, exc.detail, exc.code, request)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> Response:
        if not is_api(request):
            return await http_exception_handler(request, exc)
        title, detail, code = _HTTP.get(exc.status_code, ("Помилка", "Спробуйте ще раз.", f"http_{exc.status_code}"))
        response = problem(exc.status_code, title, detail, code, request)
        for name, value in (exc.headers or {}).items():
            response.headers[name] = value
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> Response:
        if not is_api(request):
            return await request_validation_exception_handler(request, exc)
        return problem(422, "Некоректні дані", "Перевірте дані запиту й спробуйте ще раз.", "invalid", request)

    @app.middleware("http")
    async def unhandled(request: Request, call_next: Any) -> Response:
        try:
            return await call_next(request)
        except Exception:
            if not is_api(request):
                raise
            logger.exception("Unhandled error on %s %s", request.method, request.url.path)
            return problem(500, "Щось зламалося з нашого боку", "Спробуйте ще раз за хвилину.", "internal", request)
