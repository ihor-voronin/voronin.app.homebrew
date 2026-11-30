"""The OIDC client for id.voronin.app (`IdClient`) against a fake id with a real RSA key: tokens are signed and
verified exactly as ZITADEL's, only the HTTP to id stays off the network."""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from homebrew.identity.domain.errors import IdError
from homebrew.identity.domain.pkce import code_challenge
from homebrew.identity.domain.ports import LogoutClaims
from homebrew.identity.infrastructure.id_oidc import LOGOUT_EVENT, IdClient, UrllibHttp, profile_from_claims

ISSUER = "https://id.example"
CLIENT = "homebrew-web-client"
REDIRECT = "https://homebrew.voronin.app/api/v1/auth/callback"


@pytest.fixture(scope="module")
def signing_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeId:
    """id.voronin.app: discovery, JWKS and the token endpoint; `claims` go into the next id_token."""

    def __init__(self, key: rsa.RSAPrivateKey) -> None:
        self.key = key
        self.kid = "k1"
        self.nonce: str | None = None
        self.claims: dict[str, Any] = {}
        self.token_requests: list[dict[str, str]] = []
        self.jwks_fetches = 0
        self.document: dict[str, Any] = {
            "issuer": ISSUER,
            "authorization_endpoint": f"{ISSUER}/oauth/v2/authorize",
            "token_endpoint": f"{ISSUER}/oauth/v2/token",
            "jwks_uri": f"{ISSUER}/oauth/v2/keys",
            "end_session_endpoint": f"{ISSUER}/oidc/v1/end_session",
        }

    def jwk(self) -> dict[str, Any]:
        public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
        return {**public, "kid": self.kid, "use": "sig", "alg": "RS256"}

    def get_json(self, url: str) -> dict[str, Any]:
        if url == f"{ISSUER}/.well-known/openid-configuration":
            return self.document
        if url == self.document["jwks_uri"]:
            self.jwks_fetches += 1
            return {"keys": [self.jwk(), {"kty": "oct", "kid": "skip", "k": "c2VjcmV0"}, {"use": "enc"}]}
        raise IdError(f"unknown url {url}")

    def post_form(self, url: str, data: Any) -> dict[str, Any]:
        assert url == self.document["token_endpoint"]
        self.token_requests.append(dict(data))
        return {"id_token": self.id_token(**self.claims), "access_token": "opaque", "token_type": "Bearer"}

    def sign(self, claims: dict[str, Any], *, kid: str | None = None, key: Any = None) -> str:
        return jwt.encode(claims, key or self.key, algorithm="RS256", headers={"kid": kid or self.kid})

    def id_token(self, **claims: Any) -> str:
        now = int(time.time())
        body: dict[str, Any] = {
            "iss": ISSUER,
            "aud": [CLIENT, "project-1"],
            "azp": CLIENT,
            "sub": "sub-1",
            "iat": now,
            "exp": now + 300,
            "nonce": self.nonce,
            "sid": "sid-1",
            "name": "Ігор Воронін",
            "picture": "https://id.example/p.png",
            "merged_subs": ["old-1", "sub-1", "old-1", 7],
        }
        body.update(claims)
        return self.sign({key: value for key, value in body.items() if value is not None})

    def logout_token(self, **claims: Any) -> str:
        body: dict[str, Any] = {
            "iss": ISSUER,
            "aud": CLIENT,
            "iat": int(time.time()),
            "exp": int(time.time()) + 120,
            "jti": "j1",
            "events": {LOGOUT_EVENT: {}},
            "sid": "sid-1",
            "sub": "sub-1",
        }
        body.update(claims)
        return self.sign({key: value for key, value in body.items() if value is not None})


@pytest.fixture
def fake(signing_key: rsa.RSAPrivateKey) -> FakeId:
    return FakeId(signing_key)


@pytest.fixture
def client(fake: FakeId) -> IdClient:
    return IdClient(issuer=f"{ISSUER}/", client_id=CLIENT, http=fake)


def test_pkce_challenge_matches_rfc_7636() -> None:
    assert (
        code_challenge("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk") == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
    )


def test_authorize_url_carries_state_nonce_and_pkce(client: IdClient) -> None:
    url = client.authorize_url("st", "no", "challenge", REDIRECT, prompt="login")
    parts = urlsplit(url)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == f"{ISSUER}/oauth/v2/authorize"
    assert dict(parse_qsl(parts.query)) == {
        "client_id": CLIENT,
        "redirect_uri": REDIRECT,
        "response_type": "code",
        "scope": "openid profile",
        "state": "st",
        "nonce": "no",
        "code_challenge": "challenge",
        "code_challenge_method": "S256",
        "prompt": "login",
    }
    assert "prompt" not in client.authorize_url("st", "no", "challenge", REDIRECT)


def test_exchange_checks_the_id_token(client: IdClient, fake: FakeId) -> None:
    fake.nonce = "n1"
    tokens = client.exchange("code-1", "verifier-1", REDIRECT, "n1")

    assert tokens.profile.sub == "sub-1"
    assert tokens.profile.sid == "sid-1"
    assert tokens.profile.name == "Ігор Воронін"
    assert tokens.profile.picture == "https://id.example/p.png"
    assert tokens.profile.merged_subs == ("old-1",)
    assert jwt.decode(tokens.id_token, options={"verify_signature": False})["sub"] == "sub-1"
    assert fake.token_requests == [
        {
            "grant_type": "authorization_code",
            "code": "code-1",
            "redirect_uri": REDIRECT,
            "client_id": CLIENT,
            "code_verifier": "verifier-1",
        }
    ]
    client.exchange("code-2", "verifier-2", REDIRECT, "n1")
    assert fake.jwks_fetches == 1  # keys stay in memory


@pytest.mark.parametrize(
    ("claims", "nonce"),
    [
        ({}, "another nonce"),
        ({"nonce": None}, "n1"),
        ({"aud": "other-client", "azp": None}, "n1"),
        ({"aud": [CLIENT, "project-1"], "azp": "other-client"}, "n1"),
        ({"iss": "https://evil.example"}, "n1"),
        ({"exp": int(time.time()) - 3600}, "n1"),
        ({"sub": None}, "n1"),
    ],
)
def test_exchange_refuses_a_bad_id_token(client: IdClient, fake: FakeId, claims: dict[str, Any], nonce: str) -> None:
    fake.nonce = "n1"
    fake.claims = claims
    with pytest.raises(IdError):
        client.exchange("code", "verifier", REDIRECT, nonce)


def test_exchange_refuses_a_foreign_signature_and_a_missing_id_token(client: IdClient, fake: FakeId) -> None:
    fake.nonce = "n1"
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    forged = fake.sign({"iss": ISSUER, "aud": CLIENT, "sub": "x", "iat": 1, "exp": 2**40, "nonce": "n1"}, key=other)
    fake.post_form = lambda url, data: {"id_token": forged}
    with pytest.raises(IdError, match="перевірку"):
        client.exchange("code", "verifier", REDIRECT, "n1")
    fake.post_form = lambda url, data: {"access_token": "x"}
    with pytest.raises(IdError, match="id_token"):
        client.exchange("code", "verifier", REDIRECT, "n1")
    fake.post_form = lambda url, data: {"id_token": "not-a-jwt"}
    with pytest.raises(IdError, match="пошкоджений"):
        client.exchange("code", "verifier", REDIRECT, "n1")


def test_new_signing_key_is_fetched_once_a_minute(client: IdClient, fake: FakeId) -> None:
    fake.nonce = "n1"
    client.exchange("code", "verifier", REDIRECT, "n1")
    fake.kid = "k2"  # id rotated its key
    client.clock = lambda: time.time() + 120
    client.exchange("code", "verifier", REDIRECT, "n1")
    assert fake.jwks_fetches == 2
    signed_by = fake.sign({"iss": ISSUER, "aud": CLIENT, "sub": "x", "iat": 1, "exp": 2**40}, kid="k3")
    fake.post_form = lambda url, data: {"id_token": signed_by}
    with pytest.raises(IdError, match="невідомим ключем"):
        client.exchange("code", "verifier", REDIRECT, "n1")
    assert fake.jwks_fetches == 2  # an unknown kid does not refetch more often than once a minute


def test_discovery_must_name_the_same_issuer(fake: FakeId) -> None:
    fake.document = {**fake.document, "issuer": "https://other.example"}
    with pytest.raises(IdError, match="видавця"):
        IdClient(issuer=ISSUER, client_id=CLIENT, http=fake).authorize_url("s", "n", "c", REDIRECT)
    fake.document = {"issuer": ISSUER}
    with pytest.raises(IdError, match="authorization_endpoint"):
        IdClient(issuer=ISSUER, client_id=CLIENT, http=fake).discovery()


def test_end_session_url(client: IdClient, fake: FakeId) -> None:
    url = client.end_session_url(None, "https://homebrew.voronin.app/")
    assert url == (
        f"{ISSUER}/oidc/v1/end_session?client_id={CLIENT}"
        "&post_logout_redirect_uri=https%3A%2F%2Fhomebrew.voronin.app%2F"
    )
    hinted = client.end_session_url("header.payload.signature", "https://homebrew.voronin.app/")
    assert hinted == f"{url}&id_token_hint=header.payload.signature"
    fake.document = {key: value for key, value in fake.document.items() if key != "end_session_endpoint"}
    other = IdClient(issuer=ISSUER, client_id=CLIENT, http=fake)
    assert other.end_session_url("t", "https://homebrew.voronin.app/") == "https://homebrew.voronin.app/"


def test_logout_token(client: IdClient, fake: FakeId) -> None:
    assert client.verify_logout_token(fake.logout_token()) == LogoutClaims(sid="sid-1", sub="sub-1")
    assert client.verify_logout_token(fake.logout_token(sid=None)) == LogoutClaims(sid=None, sub="sub-1")
    for bad in (
        fake.logout_token(aud="other-client"),
        fake.logout_token(events={"other": {}}),
        fake.logout_token(nonce="n"),
        fake.logout_token(sid=None, sub=None),
        fake.logout_token(iss="https://evil.example"),
        fake.logout_token(exp=None),  # ZITADEL always sets exp and jti (its back-channel worker)
        fake.logout_token(exp=int(time.time()) - 3600),
        fake.logout_token(jti=None),
        "not-a-jwt",
    ):
        with pytest.raises(IdError):
            client.verify_logout_token(bad)


@pytest.mark.parametrize(
    ("claims", "name"),
    [
        ({"name": "  Ігор Воронін ", "given_name": "Ігор", "preferred_username": "ih"}, "Ігор Воронін"),
        ({"given_name": "Ігор", "family_name": "Воронін", "preferred_username": "ih"}, "Ігор Воронін"),
        ({"given_name": "Ігор", "preferred_username": "ih"}, "Ігор"),
        ({"family_name": "Воронін"}, "Воронін"),
        ({"preferred_username": "ih"}, "ih"),
        ({"name": "", "given_name": " "}, "Гравець"),
        ({"name": 7}, "Гравець"),
    ],
)
def test_profile_name(claims: dict[str, Any], name: str) -> None:
    assert profile_from_claims({"sub": "s1", **claims}).name == name


def test_profile_from_claims() -> None:
    profile = profile_from_claims({"sub": "s1", "sid": "sid", "picture": "https://p/x.png", "merged_subs": "old"})
    assert (profile.sub, profile.sid, profile.picture, profile.merged_subs) == ("s1", "sid", "https://p/x.png", ())
    bare = profile_from_claims({"sub": "s1", "picture": "javascript:alert(1)", "sid": ""})
    assert (bare.sid, bare.picture, bare.merged_subs) == (None, None, ())
    with pytest.raises(IdError):
        profile_from_claims({"sub": " "})


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        bodies = {"/ok": (200, b'{"a": 1}'), "/list": (200, b"[1]"), "/text": (200, b"nope"), "/err": (500, b"boom")}
        status, body = bodies.get(self.path, (404, b"{}"))
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        form = dict(parse_qsl(self.rfile.read(length).decode()))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"form": form, "type": self.headers.get("Content-Type")}).encode())

    def log_message(self, *args: Any) -> None:
        return


def test_urllib_http() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    http = UrllibHttp()
    try:
        assert http.get_json(f"{base}/ok") == {"a": 1}
        assert http.post_form(f"{base}/token", {"code": "c"}) == {
            "form": {"code": "c"},
            "type": "application/x-www-form-urlencoded",
        }
        for path, message in (("/list", "обʼєкт"), ("/text", "не JSON"), ("/err", "500")):
            with pytest.raises(IdError, match=message):
                http.get_json(f"{base}{path}")
    finally:
        server.shutdown()
        server.server_close()
    with pytest.raises(IdError, match="недоступний"):
        http.get_json(f"{base}/ok")
