"""The brand's status pages (`voronin.app.brand` 25365bb, `pages/homebrew/`) for errors outside `/api`.

Each is one self-contained file, served as it is with the real status, `X-Robots-Tag: noindex` and, on 5xx,
`Cache-Control: no-store`. The page fills the address and the time itself. The service adds the sign-in path to
the 401 page, drops the request-id row (there is no request id) and, below 500, the analytics script (a broken
link is a view; a failing page must not load more).
"""

from functools import cache
from importlib.resources import files
from urllib.parse import quote

from fastapi import Request
from fastapi.responses import HTMLResponse

from homebrew.web.analytics import umami_tag

#: The codes the brand ships a page for; any other 4xx is shown as 400, any other 5xx as 500.
PAGES = (400, 401, 403, 404, 410, 413, 429, 500)
LOGIN_PATH = "/api/v1/auth/login"
REQUEST_ROW = '<dt>Запит</dt><dd data-fill="request">{request_id}</dd>'


def page_code(status: int) -> int:
    if status in PAGES:
        return status
    return 500 if status >= 500 else 400


@cache
def _source(code: int) -> str:
    return (files("homebrew.web") / "status_pages" / f"{code}.html").read_text(encoding="utf-8")


def status_page(request: Request, status: int) -> HTMLResponse:
    page = _source(page_code(status))
    page = page.replace(REQUEST_ROW, "")
    page = page.replace('href="/login"', f'href="{LOGIN_PATH}?return_to={quote(request.url.path, safe="")}"')
    headers = {"X-Robots-Tag": "noindex"}
    if status >= 500:
        headers["Cache-Control"] = "no-store"
    else:
        page = page.replace("</head>", f"{umami_tag(request.app.state.settings)}</head>", 1)
    return HTMLResponse(page, status_code=status, headers=headers)
