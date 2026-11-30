"""HTTP of sign-in through id.voronin.app: /login, /callback, /logout, /backchannel-logout and /me.

Adapted from dnd-sheet's `identity/api/router.py` (the id path only). `/login` sends the browser to id; `state`,
`nonce`, the PKCE verifier and where to come back live until `/callback` in a short signed cookie `homebrew_login`
(HMAC-SHA256 with `Settings.login_key`, 10 minutes, Path limited to the callback). The callback opens homebrew's
own session: the `homebrew_session` cookie (HttpOnly, SameSite=Lax, Path=/, host-only, 30 days), which page
JavaScript cannot read and a cross-site POST does not carry.

/login and /callback are browser navigations, so they never answer with an error page: a failed sign-in goes back
to where it started with `?login_error=<code>` (`expired`, `failed`, `cancelled`, `unavailable`) for the SPA to
explain. Sign-out at id arrives on /backchannel-logout: a request from id's server, with no cookie, trusted only
for the signature of its `logout_token`.
"""

import base64
import hashlib
import hmac
import json
import logging
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from homebrew.identity.application.auth import SESSION_COOKIE, AuthService
from homebrew.identity.domain.errors import IdError
from homebrew.identity.domain.session import SESSION_TTL
from homebrew.identity.domain.user import User
from homebrew.settings import Settings
from homebrew.web.problem import problem

logger = logging.getLogger("homebrew.identity")
router = APIRouter(prefix="/api/v1", tags=["auth"])

CALLBACK_PATH = "/api/v1/auth/callback"
#: The sign-in flow cookie: `state`, `nonce`, verifier, `return_to`, `at`. Lives `FLOW_TTL` seconds.
FLOW_COOKIE = "homebrew_login"
FLOW_TTL = 10 * 60
SESSION_MAX_AGE = int(SESSION_TTL.total_seconds())
#: A back-channel logout body is one short form field.
MAX_LOGOUT_BODY = 16 * 1024
NO_STORE = {"Cache-Control": "no-store"}


def _auth(request: Request) -> AuthService:
    return request.app.state.auth


def _settings(request: Request) -> Settings:
    return request.app.state.settings


def current_user(request: Request) -> User:
    """The signed-in user, else `Unauthorized` (a 401 problem). Other contexts' api layers write the same two
    lines with `SESSION_COOKIE` and `AuthService.require` (they may not import this module)."""
    return _auth(request).require(request.cookies.get(SESSION_COOKIE))


def _redirect_uri(settings: Settings) -> str:
    return f"{settings.public_url.rstrip('/')}{CALLBACK_PATH}"


# --- where to come back -------------------------------------------------------


def local_path(target: str | None) -> str:
    """Where to return after sign-in: only a path of this site (`/…`, not `//host` and not `/\\host`)."""
    value = (target or "").strip()
    if not value.startswith("/") or value.startswith("//") or "\\" in value:
        return "/"
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in value):
        return "/"
    parts = urlsplit(value)
    if parts.scheme or parts.netloc:
        return "/"
    return value


def _with_error(target: str, code: str) -> str:
    """`?login_error=<code>` before `#…`: the SPA shows why the sign-in failed."""
    parts = urlsplit(target)
    query = [(key, value) for key, value in parse_qsl(parts.query) if key != "login_error"]
    query.append(("login_error", code))
    return urlunsplit(("", "", parts.path or "/", urlencode(query), parts.fragment))


# --- the signed flow cookie -------------------------------------------------------


def _mac(key: bytes, body: str) -> str:
    return hmac.new(key, body.encode("ascii"), hashlib.sha256).hexdigest()


def _sign(key: bytes, payload: dict[str, Any]) -> str:
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
    return f"{body}.{_mac(key, body)}"


def _read_flow(request: Request) -> dict[str, Any] | None:
    """The flow cookie, if this server signed it and it is at most `FLOW_TTL` old."""
    body, _, mac = request.cookies.get(FLOW_COOKIE, "").partition(".")
    key = _settings(request).login_key
    if not body or not mac or not body.isascii() or not mac.isascii():
        return None
    if not hmac.compare_digest(_mac(key, body), mac):
        return None
    try:
        flow = json.loads(base64.urlsafe_b64decode(body.encode("ascii")))
        at = float(flow["at"]) if isinstance(flow, dict) else None
    except (ValueError, TypeError, KeyError):
        return None
    if at is None or not 0 <= request.app.state.clock.now().timestamp() - at <= FLOW_TTL:
        return None
    return flow


def _back(target: str, error: str) -> RedirectResponse:
    response = RedirectResponse(_with_error(target, error), status_code=303, headers=NO_STORE)
    response.delete_cookie(FLOW_COOKIE, path=CALLBACK_PATH)
    return response


# --- routes -----------------------------------------------------------------------


@router.get("/auth/login")
def login(request: Request, return_to: str | None = None) -> Response:
    """To id.voronin.app; `?return_to=` is where to come back (a path of this site, else `/`)."""
    settings = _settings(request)
    target = local_path(return_to)
    try:
        start = _auth(request).start_login(_redirect_uri(settings))
    except IdError as exc:
        logger.warning("id.voronin.app is unavailable at /login: %s", exc)
        return _back(target, "unavailable")
    flow = {
        "state": start.state,
        "nonce": start.nonce,
        "verifier": start.verifier,
        "return_to": target,
        "at": request.app.state.clock.now().timestamp(),
    }
    response = RedirectResponse(start.url, status_code=303, headers=NO_STORE)
    response.set_cookie(
        FLOW_COOKIE,
        _sign(settings.login_key, flow),
        max_age=FLOW_TTL,
        httponly=True,
        samesite="lax",
        secure=settings.secure_cookies,
        path=CALLBACK_PATH,
    )
    return response


@router.get("/auth/callback")
def callback(request: Request) -> Response:
    """Back from id: check `state`, exchange the code, open the session."""
    flow = _read_flow(request)
    if flow is None:
        return _back("/", "expired")
    target = local_path(str(flow.get("return_to") or "/"))
    params = request.query_params
    if params.get("error"):
        return _back(target, "cancelled")  # cancelled at id, or id refused
    state, code = str(params.get("state", "")), params.get("code", "")
    if not state or not code or not hmac.compare_digest(state.encode(), str(flow.get("state", "")).encode()):
        return _back(target, "failed")
    auth = _auth(request)
    settings = _settings(request)
    try:
        token = auth.finish_login(
            code, str(flow.get("verifier", "")), str(flow.get("nonce", "")), _redirect_uri(settings)
        )
        auth.sign_out(request.cookies.get(SESSION_COOKIE))  # the browser's previous session, if any
    except IdError as exc:
        logger.warning("id.voronin.app refused the sign-in: %s", exc)
        return _back(target, "failed")
    except Exception:
        # A browser navigation never gets a JSON 500 (the database, a merge handler of another context, ...).
        logger.exception("Sign-in failed after id.voronin.app answered")
        return _back(target, "failed")
    response = RedirectResponse(target, status_code=303, headers=NO_STORE)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=settings.secure_cookies,
        path="/",
    )
    response.delete_cookie(FLOW_COOKIE, path=CALLBACK_PATH)
    return response


@router.post("/auth/logout")
def logout(request: Request, response: Response) -> dict[str, str]:
    """Ends the session; the browser then goes to `redirect`, id's sign-out (with `id_token_hint`, so id ends exactly
    that session and comes straight back), or else the next «Увійти» would silently let the same person in."""
    settings = _settings(request)
    auth = _auth(request)
    id_token = auth.sign_out(request.cookies.get(SESSION_COOKIE))
    response.delete_cookie(SESSION_COOKIE, path="/", secure=settings.secure_cookies, httponly=True, samesite="lax")
    response.headers.update(NO_STORE)
    return {"redirect": auth.end_session_url(id_token, f"{settings.public_url.rstrip('/')}/")}


@router.post("/auth/backchannel-logout")
async def backchannel_logout(request: Request) -> Response:
    """Sign-out at id.voronin.app (OIDC Back-Channel Logout): ends the sessions opened from that id session."""
    body = await request.body()
    token = dict(parse_qsl(body[:MAX_LOGOUT_BODY].decode("utf-8", "replace"))).get("logout_token", "")
    if len(body) > MAX_LOGOUT_BODY or not token:
        return problem(400, "Некоректний запит", "Потрібен logout_token.", "invalid_logout_token", request)
    try:
        await run_in_threadpool(_auth(request).backchannel_logout, token)
    except IdError:
        return problem(400, "Некоректний запит", "logout_token не пройшов перевірку.", "invalid_logout_token", request)
    return Response(status_code=200, headers=NO_STORE)


@router.get("/me")
def me(response: Response, user: User = Depends(current_user)) -> dict[str, str | None]:  # noqa: B008
    response.headers.update(NO_STORE)
    return {"sub": user.sub, "name": user.name, "picture": user.picture}
