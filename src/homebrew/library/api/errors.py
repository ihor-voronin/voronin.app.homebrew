"""`NotSaveable` as a 404 problem: a private entry looks exactly like a missing one."""

from fastapi import FastAPI, Request
from fastapi.responses import Response

from homebrew.library.domain.errors import NotSaveable
from homebrew.web.problem import problem


def install_library_errors(app: FastAPI) -> None:
    @app.exception_handler(NotSaveable)
    async def not_saveable(request: Request, exc: NotSaveable) -> Response:
        return problem(
            404, "Не знайдено", "Такого запису немає або він недоступний. Перевірте посилання.", "not_found", request
        )
