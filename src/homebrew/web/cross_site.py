"""Refuses state-changing requests a browser marks as cross-site (`Sec-Fetch-Site: cross-site`).

The session cookie is SameSite=Lax already; this is the second lock. Requests without the header (id's server
posting a back-channel logout, curl, old browsers) pass: they carry no browser cookies of another site's making.
"""

from typing import Any

from fastapi import FastAPI, Request, Response

from homebrew.web.problem import problem

UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def install_cross_site_guard(app: FastAPI) -> None:
    @app.middleware("http")
    async def refuse_cross_site(request: Request, call_next: Any) -> Response:
        if request.method in UNSAFE_METHODS and request.headers.get("sec-fetch-site", "").lower() == "cross-site":
            return problem(
                403,
                "Запит відхилено",
                "Запит надіслано з іншого сайту. Відкрийте homebrew.voronin.app і спробуйте ще раз.",
                "cross_site",
                request,
            )
        return await call_next(request)
