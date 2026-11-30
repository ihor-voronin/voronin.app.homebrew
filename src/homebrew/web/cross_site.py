"""Refuses state-changing requests a browser sent from anywhere but this very origin.

`Sec-Fetch-Site` must be `same-origin` or `none` (typed by the user), or missing (non-browser clients: curl, id's
server). `same-site` is refused too: every *.voronin.app subdomain is same-site, and a compromised one must not
post on a player's behalf with their SameSite=Lax cookie. The back-channel logout is exempt: it comes from id's
server and is trusted only for its signed `logout_token`, never for cookies.
"""

from typing import Any

from fastapi import FastAPI, Request, Response

from homebrew.web.problem import problem

UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
ALLOWED_SITES = frozenset({"same-origin", "none"})
#: Paths that take no browser cookies and authenticate the request themselves.
EXEMPT_PATHS = frozenset({"/api/v1/auth/backchannel-logout"})


def install_cross_site_guard(app: FastAPI) -> None:
    @app.middleware("http")
    async def refuse_cross_site(request: Request, call_next: Any) -> Response:
        site = request.headers.get("sec-fetch-site")
        if (
            request.method in UNSAFE_METHODS
            and site is not None
            and site.strip().lower() not in ALLOWED_SITES
            and request.url.path not in EXEMPT_PATHS
        ):
            return problem(
                403,
                "Запит відхилено",
                "Запит надіслано з іншого сайту. Відкрийте homebrew.voronin.app і спробуйте ще раз.",
                "cross_site",
                request,
            )
        return await call_next(request)
