"""The catalog's refusals as problems: `SignInRequired` is 401 `sign_in_required`, `InvalidPage` 422."""

from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request
from fastapi.responses import Response

from homebrew.catalog.domain.errors import InvalidPage, SignInRequired
from homebrew.shared.errors import AppError
from homebrew.web.problem import problem

NO_STORE = {"Cache-Control": "private, no-store"}


class InvalidCatalogQuery(AppError):
    """A `q`, `kind`, `level` or `rarity` the catalog cannot search for."""

    status = 422
    title = "Некоректні дані"
    detail = "Перевірте запит до каталогу й спробуйте ще раз."
    code = "invalid"


def install_catalog_errors(app: FastAPI) -> None:
    @app.middleware("http")
    async def no_store(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        """Every answer of the route, FastAPI's own 422 and the generic handlers' problems included, is personalised
        by the session: never cached."""
        response = await call_next(request)
        if request.url.path == "/api/v1/catalog" and "cache-control" not in response.headers:
            response.headers.update(NO_STORE)
        return response

    @app.exception_handler(SignInRequired)
    async def sign_in_required(request: Request, exc: SignInRequired) -> Response:
        response = problem(401, "Потрібно увійти", str(exc), "sign_in_required", request)
        response.headers.update(NO_STORE)
        return response

    @app.exception_handler(InvalidPage)
    async def invalid_page(request: Request, exc: InvalidPage) -> Response:
        response = problem(422, "Некоректні дані", "Такої сторінки каталогу немає.", "invalid", request)
        response.headers.update(NO_STORE)
        return response
