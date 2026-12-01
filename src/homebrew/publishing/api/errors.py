"""The publishing errors as problems: every token failure is the same 401 (the reason goes to the log only), keys
that cannot be had are 503, too many ids and a catalog query that cannot be answered 422 (`invalid`, with
`problems`), a record not served 404 (`not_found`); all `no-store`."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import Response

from homebrew.publishing.domain.errors import (
    DndKeysUnavailable,
    InvalidDndQuery,
    InvalidDndToken,
    NotServed,
    TooManyIds,
)
from homebrew.web.problem import problem

logger = logging.getLogger("homebrew.publishing")

UNAUTHORIZED = (
    "Запит не авторизовано",
    "Потрібен чинний токен dnd.voronin.app з доступом до бібліотеки.",
)
UNAVAILABLE = (
    "Сервіс тимчасово недоступний",
    "Зараз не вдається перевірити запит від dnd.voronin.app. Спробуйте за хвилину.",
)
NO_STORE = {"Cache-Control": "no-store"}
#: As authoring's 404 (`not_found`): the record is unknown or no longer served.
NOT_FOUND = ("Не знайдено", "Такого запису немає або він недоступний. Перевірте посилання.")


def install_publishing_errors(app: FastAPI) -> None:
    @app.exception_handler(InvalidDndToken)
    async def invalid_token(request: Request, exc: InvalidDndToken) -> Response:
        logger.info("dnd token refused on %s: %s", request.url.path, exc)
        response = problem(401, *UNAUTHORIZED, "unauthorized", request)
        response.headers.update({"WWW-Authenticate": "Bearer", **NO_STORE})
        return response

    @app.exception_handler(DndKeysUnavailable)
    async def keys_unavailable(request: Request, exc: DndKeysUnavailable) -> Response:
        logger.warning("dnd token not verifiable on %s: %s", request.url.path, exc)
        response = problem(503, *UNAVAILABLE, "unavailable", request)
        response.headers.update({"Retry-After": "60", **NO_STORE})
        return response

    @app.exception_handler(TooManyIds)
    async def too_many_ids(request: Request, exc: TooManyIds) -> Response:
        return _invalid(request, "ids", str(exc))

    @app.exception_handler(InvalidDndQuery)
    async def invalid_query(request: Request, exc: InvalidDndQuery) -> Response:
        return _invalid(request, exc.path, str(exc))

    @app.exception_handler(NotServed)
    async def not_served(request: Request, exc: NotServed) -> Response:
        response = problem(404, *NOT_FOUND, "not_found", request)
        response.headers.update(NO_STORE)
        return response


def _invalid(request: Request, path: str, message: str) -> Response:
    response = problem(
        422,
        "Некоректні дані",
        "Перевірте дані запиту й спробуйте ще раз.",
        "invalid",
        request,
        problems=[{"path": path, "message": message}],
    )
    response.headers.update(NO_STORE)
    return response
