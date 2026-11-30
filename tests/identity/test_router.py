"""The sign-in HTTP flow on fakes: /login, /callback, /me, /logout, /backchannel-logout, the cross-site guard."""

import json
import logging
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from authoring.fakes import FixedClock, at
from fastapi.testclient import TestClient
from identity.identity_fakes import FakeIdProvider, fake_deps, make_settings

from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import HomebrewEntry
from homebrew.identity.domain.ports import LogoutClaims
from homebrew.identity.domain.session import token_hash
from homebrew.identity.domain.user import IdProfile
from homebrew.main import Deps, create_app

BASE = "https://testserver"
CALLBACK = "/api/v1/auth/callback"
PROBLEM = "application/problem+json"
UNAUTHORIZED = {
    "type": "about:blank",
    "status": 401,
    "title": "Потрібно увійти",
    "detail": "Увійдіть через id.voronin.app, щоб продовжити.",
    "instance": "/api/v1/me",
    "code": "unauthorized",
}
EXPIRED = "/?login_error=expired"
SPELL = Path(__file__).resolve().parent.parent / "authoring" / "fixtures" / "spell.json"


class App:
    def __init__(self, **env: str) -> None:
        self.clock = FixedClock(at(2026, 11, 30))
        self.deps: Deps = fake_deps(self.clock)
        self.id: FakeIdProvider = self.deps.id_provider
        self.settings = make_settings(**env)
        self.client = self.new_client()

    def new_client(self) -> TestClient:
        return TestClient(create_app(self.settings, deps=self.deps), base_url=BASE, follow_redirects=False)

    def login(self, client: TestClient | None = None, return_to: str | None = "/library") -> str:
        """Starts a sign-in; returns the `state` sent to id."""
        client = client or self.client
        params = {} if return_to is None else {"return_to": return_to}
        response = client.get("/api/v1/auth/login", params=params)
        assert response.status_code == 303, response.text
        assert response.headers["location"].startswith("https://id.example/oauth/v2/authorize?")
        return parse_qs(urlsplit(response.headers["location"]).query)["state"][0]

    def sign_in(self, client: TestClient | None = None, return_to: str | None = "/library"):
        client = client or self.client
        state = self.login(client, return_to)
        return client.get(CALLBACK, params={"code": "good-code", "state": state})


@pytest.fixture
def app() -> App:
    return App()


def cookie_headers(response) -> list[str]:
    return response.headers.get_list("set-cookie")


def test_login_sets_a_signed_flow_cookie_for_the_callback_only(app: App) -> None:
    response = app.client.get("/api/v1/auth/login", params={"return_to": "/library"})

    assert response.status_code == 303
    assert response.headers["cache-control"] == "no-store"
    [flow] = cookie_headers(response)
    assert flow.startswith("homebrew_login=")
    for part in ("HttpOnly", "Max-Age=600", f"Path={CALLBACK}", "SameSite=lax", "Secure"):
        assert part in flow
    assert "Domain" not in flow
    sent = app.id.authorized[-1]
    assert sent["redirect_uri"] == "https://homebrew.voronin.app/api/v1/auth/callback"
    query = parse_qs(urlsplit(response.headers["location"]).query)
    assert query["state"] == [sent["state"]]


def test_callback_creates_session_and_user(app: App) -> None:
    response = app.sign_in()

    assert response.status_code == 303
    assert response.headers["location"] == "/library"
    session = next(c for c in cookie_headers(response) if c.startswith("homebrew_session="))
    for part in ("HttpOnly", "Max-Age=2592000", "Path=/", "SameSite=lax", "Secure"):
        assert part in session
    assert "Domain" not in session
    assert any(c.startswith('homebrew_login=""') or c.startswith("homebrew_login=;") for c in cookie_headers(response))
    token = app.client.cookies["homebrew_session"]
    [stored] = app.deps.sessions.sessions.values()
    assert stored.token_hash == token_hash(token)
    assert (stored.sub, stored.sid, stored.id_token) == ("sub-1", "sid-1", "id-token-of-sub-1")
    assert app.deps.users.get("sub-1").name == "Ігор"
    me = app.client.get("/api/v1/me")
    assert me.status_code == 200
    assert me.json() == {"sub": "sub-1", "name": "Ігор", "picture": None}


def test_me_without_a_session_is_401(app: App) -> None:
    response = app.client.get("/api/v1/me")
    assert response.status_code == 401
    assert response.headers["content-type"] == PROBLEM
    assert response.json() == UNAUTHORIZED
    app.client.cookies.set("homebrew_session", "made-up")
    assert app.client.get("/api/v1/me").json() == UNAUTHORIZED


def test_expired_session_is_401(app: App) -> None:
    app.sign_in()
    app.clock.current += timedelta(days=30)
    assert app.client.get("/api/v1/me").status_code == 401


def test_callback_wrong_state_refused(app: App) -> None:
    app.login()

    response = app.client.get(CALLBACK, params={"code": "good-code", "state": "someone-else's"})

    # Never an HTML page under /api: back to where the sign-in started, with the reason for the SPA.
    assert response.status_code == 303
    assert response.headers["location"] == "/library?login_error=failed"
    assert "homebrew_session" not in app.client.cookies
    assert app.deps.users.users == {}
    assert app.deps.sessions.sessions == {}


def test_callback_without_flow_cookie_or_with_a_forged_one_refused(app: App) -> None:
    state = app.login()
    stranger = app.new_client()  # another browser: no flow cookie
    response = stranger.get(CALLBACK, params={"code": "good-code", "state": state})
    assert (response.status_code, response.headers["location"]) == (303, "/?login_error=expired")

    forged = app.new_client()
    good = app.client.cookies.get("homebrew_login", path=CALLBACK)
    body, _, mac = good.partition(".")
    forged.cookies.set("homebrew_login", f"{body}.{'0' * len(mac)}", path=CALLBACK)
    assert forged.get(CALLBACK, params={"code": "good-code", "state": state}).headers["location"] == EXPIRED

    other_key = App(HOMEBREW_LOGIN_KEY="b2" * 32)
    other_key.id.authorized = app.id.authorized
    other_key.client.cookies.set("homebrew_login", good, path=CALLBACK)
    assert other_key.client.get(CALLBACK, params={"code": "good-code", "state": state}).headers["location"] == EXPIRED
    assert app.deps.sessions.sessions == {}


def test_flow_cookie_lives_10_minutes(app: App) -> None:
    state = app.login()
    app.clock.current += timedelta(minutes=10, seconds=1)

    response = app.client.get(CALLBACK, params={"code": "good-code", "state": state})

    assert response.headers["location"] == EXPIRED
    assert app.deps.sessions.sessions == {}


def test_callback_bad_code_refused(app: App) -> None:
    state = app.login()
    response = app.client.get(CALLBACK, params={"code": "stolen-code", "state": state})
    assert response.status_code == 303
    assert response.headers["location"] == "/library?login_error=failed"
    assert app.deps.sessions.sessions == {}


def test_id_errors_are_logged_server_side(app: App, caplog: pytest.LogCaptureFixture) -> None:
    state = app.login()
    with caplog.at_level(logging.WARNING):
        app.client.get(CALLBACK, params={"code": "stolen-code", "state": state})
        app.id.unavailable = True
        app.client.get("/api/v1/auth/login")
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert [r.getMessage() for r in warnings] == [
        "id.voronin.app refused the sign-in: id відмовив",
        "id.voronin.app is unavailable at /login: id недоступний",
    ]


def test_callback_failure_after_id_goes_back_with_failed(app: App, caplog: pytest.LogCaptureFixture) -> None:
    """A browser navigation never gets a JSON 500: e.g. the database or a merge handler raising inside sign-in."""
    state = app.login()

    def broken(user) -> None:
        raise RuntimeError("database is down")

    app.deps.users.upsert = broken
    with caplog.at_level(logging.ERROR):
        response = app.client.get(CALLBACK, params={"code": "good-code", "state": state})

    assert response.status_code == 303
    assert response.headers["location"] == "/library?login_error=failed"
    assert all("Max-Age=0" in c for c in cookie_headers(response))  # the flow cookie is cleared
    assert "homebrew_session" not in app.client.cookies
    assert "database is down" in caplog.text
    assert "database is down" not in response.text


def test_cancelled_sign_in_goes_back(app: App) -> None:
    state = app.login(return_to="/library?tab=mine")
    response = app.client.get(CALLBACK, params={"error": "access_denied", "state": state})
    assert response.status_code == 303
    assert response.headers["location"] == "/library?tab=mine&login_error=cancelled"
    assert app.deps.sessions.sessions == {}


@pytest.mark.parametrize(
    ("return_to", "expected"),
    [
        ("https://evil.example", "/"),
        ("//evil.example/x", "/"),
        ("/\\evil.example", "/"),
        ("javascript:alert(1)", "/"),
        ("/e/hb-aaaaaaaaaa\r\nX: y", "/"),
        (None, "/"),
        ("", "/"),
        ("/e/hb-aaaaaaaaaa?v=2#top", "/e/hb-aaaaaaaaaa?v=2#top"),
    ],
)
def test_return_to_must_be_local(app: App, return_to: str | None, expected: str) -> None:
    response = app.sign_in(return_to=return_to)
    assert response.status_code == 303
    assert response.headers["location"] == expected


def test_id_unavailable_on_login(app: App) -> None:
    app.id.unavailable = True
    response = app.client.get("/api/v1/auth/login", params={"return_to": "/library"})
    assert response.status_code == 303
    assert response.headers["location"] == "/library?login_error=unavailable"
    assert all("Max-Age=0" in c for c in cookie_headers(response))  # no flow cookie, only its removal


def test_logout_returns_end_session_with_hint(app: App) -> None:
    app.sign_in()

    response = app.client.post("/api/v1/auth/logout")

    assert response.status_code == 200
    redirect = urlsplit(response.json()["redirect"])
    assert f"{redirect.scheme}://{redirect.netloc}{redirect.path}" == "https://id.example/oidc/v1/end_session"
    assert parse_qs(redirect.query) == {
        "client_id": ["cid"],
        "post_logout_redirect_uri": ["https://homebrew.voronin.app/"],
        "id_token_hint": ["id-token-of-sub-1"],
    }
    assert any(c.startswith("homebrew_session=") and "Max-Age=0" in c for c in cookie_headers(response))
    assert app.deps.sessions.sessions == {}
    assert app.client.get("/api/v1/me").status_code == 401


def test_logout_without_a_session_still_leaves_id(app: App) -> None:
    response = app.client.post("/api/v1/auth/logout")
    assert response.status_code == 200
    assert "id_token_hint" not in response.json()["redirect"]


def test_backchannel_logout_ends_sid_sessions(app: App) -> None:
    first, second, other = app.new_client(), app.new_client(), app.new_client()
    app.sign_in(first)
    app.sign_in(second)
    app.id.profile = IdProfile(sub="sub-2", name="Інша", picture=None, sid="sid-2", merged_subs=())
    app.sign_in(other)
    app.id.logout_tokens["signed-by-id"] = LogoutClaims(sid="sid-1", sub="sub-1")

    # From id's server: a form, no cookies, no Sec-Fetch-Site.
    response = app.new_client().post(
        "/api/v1/auth/backchannel-logout",
        content="logout_token=signed-by-id",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert first.get("/api/v1/me").status_code == 401
    assert second.get("/api/v1/me").status_code == 401
    assert other.get("/api/v1/me").json()["sub"] == "sub-2"


@pytest.mark.parametrize("body", ["logout_token=forged", "", "other=1"])
def test_backchannel_logout_refuses_bad_tokens(app: App, body: str) -> None:
    app.sign_in()
    response = app.new_client().post(
        "/api/v1/auth/backchannel-logout",
        content=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert response.status_code == 400
    assert response.headers["content-type"] == PROBLEM
    assert response.json()["code"] == "invalid_logout_token"
    assert app.client.get("/api/v1/me").status_code == 200


def test_cross_site_post_refused(app: App) -> None:
    app.sign_in()

    response = app.client.post("/api/v1/auth/logout", headers={"Sec-Fetch-Site": "cross-site"})

    assert response.status_code == 403
    assert response.headers["content-type"] == PROBLEM
    problem = response.json()
    assert (problem["status"], problem["title"], problem["code"]) == (403, "Запит відхилено", "cross_site")
    assert problem["instance"] == "/api/v1/auth/logout"
    assert app.client.get("/api/v1/me").status_code == 200
    for site in ("same-origin", "none"):
        assert app.new_client().post("/api/v1/auth/logout", headers={"Sec-Fetch-Site": site}).status_code == 200


@pytest.mark.parametrize("site", ["same-site", "Same-Site", "something-new"])
def test_same_site_post_refused(app: App, site: str) -> None:
    """Every *.voronin.app subdomain is same-site: another (compromised) one must not post for a player."""
    app.sign_in()

    response = app.client.post("/api/v1/auth/logout", headers={"Sec-Fetch-Site": site})

    assert response.status_code == 403
    assert response.headers["content-type"] == PROBLEM
    assert response.json()["code"] == "cross_site"
    assert app.client.get("/api/v1/me").status_code == 200


def test_backchannel_logout_from_ids_server_is_not_a_cross_site_request(app: App) -> None:
    app.id.logout_tokens["signed-by-id"] = LogoutClaims(sid="sid-1", sub="sub-1")
    app.sign_in()
    response = app.new_client().post(
        "/api/v1/auth/backchannel-logout",
        content="logout_token=signed-by-id",
        headers={"Content-Type": "application/x-www-form-urlencoded", "Sec-Fetch-Site": "cross-site"},
    )
    assert response.status_code == 200
    assert app.client.get("/api/v1/me").status_code == 401


def test_merged_subs_through_the_app(app: App) -> None:
    """The app wires authoring to `AccountsMerged`: entries of a merged account move with it."""
    app.id.profile = IdProfile(sub="old-1", name="Старий", picture=None, sid="sid-old", merged_subs=())
    old = app.new_client()
    app.sign_in(old)
    draft = Draft.from_json(json.loads(SPELL.read_text(encoding="utf-8")))
    app.deps.entries.create(HomebrewEntry(id="hb-aaaaaaaaaa", author_sub="old-1", category="spell", draft=draft))

    app.id.profile = IdProfile(sub="sub-1", name="Ігор", picture=None, sid="sid-1", merged_subs=("old-1",))
    app.sign_in()

    assert app.deps.entries.get("hb-aaaaaaaaaa").author_sub == "sub-1"
    assert app.deps.users.get("old-1") is None
    assert old.get("/api/v1/me").json()["sub"] == "sub-1"


def test_insecure_cookies_for_local_development() -> None:
    local = App(HOMEBREW_SECURE_COOKIES="false")
    local.client = TestClient(
        create_app(local.settings, deps=local.deps), base_url="http://testserver", follow_redirects=False
    )
    response = local.sign_in()
    assert all("Secure" not in c for c in cookie_headers(response))
    assert local.client.get("/api/v1/me").status_code == 200
