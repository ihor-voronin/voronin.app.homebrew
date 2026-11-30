"""The OIDC client for id.voronin.app (`IdProvider`): sign-in by code with PKCE (a public client, no secret).

Adapted from dnd-sheet's `identity/infrastructure/id_oidc.py`. The browser goes to id's `authorization_endpoint`,
comes back to `/api/v1/auth/callback` with a code; the server exchanges the code at `token_endpoint` and verifies
the id_token itself: signature with id's keys (JWKS), `iss`, `aud` (`azp` when there are several audiences),
expiry and `nonce`. There is no client secret: PKCE (S256) protects against a stolen code, `state` and `nonce`
against an answer to somebody else's sign-in.

id's addresses come from discovery (`/.well-known/openid-configuration`), read once and kept in memory; the keys
too, and an unknown `kid` (id rotated its key) refetches them, at most once per `JWKS_REFRESH`.

Sign-out at id (OpenID Connect Back-Channel Logout 1.0) arrives as a `logout_token`, a JWT signed by id;
`verify_logout_token` checks it the same way, plus the logout event and the absence of `nonce`.

Error messages are in Ukrainian, as the rest of what homebrew says.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import urlencode

import jwt

from homebrew.identity.domain.errors import IdError
from homebrew.identity.domain.ports import IdTokens, LogoutClaims
from homebrew.identity.domain.user import DEFAULT_NAME, IdProfile

#: The back-channel logout event in `events` (OIDC Back-Channel Logout 1.0, section 2.4).
LOGOUT_EVENT = "http://schemas.openid.net/event/backchannel-logout"
#: Signature algorithms accepted from id (ZITADEL signs with RS256).
ALGORITHMS = ["RS256", "ES256"]
SCOPES = "openid profile"
#: An unknown `kid` refetches the JWKS at most once per this many seconds.
JWKS_REFRESH = 60.0
#: Clock skew allowed with id, seconds.
LEEWAY = 60
TIMEOUT = 10.0
MAX_BYTES = 256 * 1024


class Http(Protocol):
    """HTTP to id: `UrllibHttp` in the app, a fake in tests."""

    def get_json(self, url: str) -> dict[str, Any]: ...

    def post_form(self, url: str, data: Mapping[str, str]) -> dict[str, Any]: ...


class UrllibHttp:
    """The standard library: 10 seconds, at most 256 KB, a JSON object only."""

    def get_json(self, url: str) -> dict[str, Any]:
        return self._send(urllib.request.Request(url, headers={"Accept": "application/json"}))

    def post_form(self, url: str, data: Mapping[str, str]) -> dict[str, Any]:
        body = urlencode(dict(data)).encode("ascii")
        request = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"},
        )
        return self._send(request)

    def _send(self, request: urllib.request.Request) -> dict[str, Any]:
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                raw = response.read(MAX_BYTES + 1)
        except urllib.error.HTTPError as exc:
            raw = exc.read(MAX_BYTES + 1)
            raise IdError(f"id відповів {exc.code}: {raw[:300].decode('utf-8', 'replace')}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise IdError(f"id недоступний: {exc}") from exc
        if len(raw) > MAX_BYTES:
            raise IdError("відповідь id завелика")
        try:
            payload = json.loads(raw)
        except ValueError as exc:
            raise IdError("відповідь id — не JSON") from exc
        if not isinstance(payload, dict):
            raise IdError("відповідь id — не JSON-обʼєкт")
        return payload


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def profile_from_claims(claims: Mapping[str, Any]) -> IdProfile:
    """The profile from a verified id_token's claims.

    Name: `name`, else `given_name` + `family_name`, else `preferred_username`, else «Гравець». `picture` only as an
    http(s) URL. `merged_subs` may be missing; non-strings, duplicates and the account's own `sub` are dropped.
    """
    sub = _text(claims.get("sub"))
    if not sub:
        raise IdError("id.voronin.app не назвав акаунт (немає sub)")
    full = " ".join(part for part in (_text(claims.get("given_name")), _text(claims.get("family_name"))) if part)
    name = _text(claims.get("name")) or full or _text(claims.get("preferred_username")) or DEFAULT_NAME
    picture = _text(claims.get("picture"))
    merged = claims.get("merged_subs")
    merged_subs = (
        tuple(dict.fromkeys(item for item in merged if isinstance(item, str) and item and item != sub))
        if isinstance(merged, list | tuple)
        else ()
    )
    return IdProfile(
        sub=sub,
        name=name,
        picture=picture if picture.startswith(("https://", "http://")) else None,
        sid=_text(claims.get("sid")) or None,
        merged_subs=merged_subs,
    )


@dataclass(slots=True)
class IdClient:
    issuer: str
    client_id: str
    http: Http = field(default_factory=UrllibHttp)
    clock: Callable[[], float] = time.time
    _discovery: dict[str, Any] | None = field(default=None, init=False, repr=False)
    _keys: dict[str, jwt.PyJWK] = field(default_factory=dict, init=False, repr=False)
    _keys_loaded_at: float = field(default=float("-inf"), init=False, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)

    def __post_init__(self) -> None:
        self.issuer = self.issuer.rstrip("/")

    # --- addresses ------------------------------------------------------------

    def discovery(self) -> dict[str, Any]:
        if self._discovery is None:
            document = self.http.get_json(f"{self.issuer}/.well-known/openid-configuration")
            if str(document.get("issuer", "")).rstrip("/") != self.issuer:
                raise IdError("discovery id назвав іншого видавця")
            for key in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
                if not isinstance(document.get(key), str):
                    raise IdError(f"у discovery id немає {key}")
            self._discovery = document
        return self._discovery

    def authorize_url(
        self, state: str, nonce: str, code_challenge: str, redirect_uri: str, prompt: str | None = None
    ) -> str:
        params = {
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": SCOPES,
            "state": state,
            "nonce": nonce,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        if prompt:
            params["prompt"] = prompt
        return f"{self.discovery()['authorization_endpoint']}?{urlencode(params)}"

    def end_session_url(self, id_token: str | None, post_logout_uri: str) -> str:
        """Sign-out at id and back to `post_logout_uri`; `post_logout_uri` itself when id has no
        `end_session_endpoint`.

        With `id_token_hint` id ends exactly that session of its own (the token's `sid`) and comes straight back;
        without it, id shows a page to choose the session. An expired token is still a valid hint.
        """
        endpoint = self.discovery().get("end_session_endpoint")
        if not isinstance(endpoint, str):
            return post_logout_uri
        params = {"client_id": self.client_id, "post_logout_redirect_uri": post_logout_uri}
        if id_token:
            params["id_token_hint"] = id_token
        return f"{endpoint}?{urlencode(params)}"

    # --- tokens ---------------------------------------------------------------

    def exchange(self, code: str, verifier: str, redirect_uri: str, nonce: str) -> IdTokens:
        """Code → the verified profile and the id_token itself."""
        response = self.http.post_form(
            self.discovery()["token_endpoint"],
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "client_id": self.client_id,
                "code_verifier": verifier,
            },
        )
        id_token = response.get("id_token")
        if not isinstance(id_token, str) or not id_token:
            raise IdError("id не віддав id_token")
        claims = self._decode(id_token, require=["exp", "iat", "sub"])
        received = claims.get("nonce")
        if not isinstance(received, str) or not received or received != nonce:
            raise IdError("nonce id_token не збігається")
        return IdTokens(profile=profile_from_claims(claims), id_token=id_token)

    def verify_logout_token(self, token: str) -> LogoutClaims:
        """`logout_token` → its `sid` and `sub`, at least one of them; otherwise `IdError`.

        `exp` and `jti` are required too: ZITADEL's back-channel worker always sets both (exp = now + the token
        lifetime, jti from its id generator). No replay cache: replaying a logout only logs out again.
        """
        claims = self._decode(token, require=["iat", "exp", "jti"])
        events = claims.get("events")
        if not isinstance(events, dict) or LOGOUT_EVENT not in events:
            raise IdError("logout_token без події виходу")
        if "nonce" in claims:
            raise IdError("logout_token не може мати nonce")
        sid, sub = _text(claims.get("sid")) or None, _text(claims.get("sub")) or None
        if sid is None and sub is None:
            raise IdError("logout_token без sid і sub")
        return LogoutClaims(sid=sid, sub=sub)

    def _decode(self, token: str, *, require: list[str]) -> dict[str, Any]:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise IdError(f"токен id пошкоджений: {exc}") from exc
        key = self._key(str(header.get("kid") or ""))
        try:
            claims = jwt.decode(
                token,
                key=key,
                algorithms=ALGORITHMS,
                audience=self.client_id,
                issuer=self.issuer,
                leeway=LEEWAY,
                options={"require": ["iss", "aud", *require]},
            )
        except jwt.PyJWTError as exc:
            raise IdError(f"токен id не пройшов перевірку: {exc}") from exc
        # Several audiences (ZITADEL adds the project id): then `azp` must be this client.
        audience = claims.get("aud")
        if isinstance(audience, list) and len(audience) > 1 and claims.get("azp") != self.client_id:
            raise IdError("токен id видано іншому клієнту (azp)")
        return claims

    def _key(self, kid: str) -> jwt.PyJWK:
        with self._lock:
            if kid not in self._keys and self.clock() - self._keys_loaded_at >= JWKS_REFRESH:
                self._load_keys()
            key = self._keys.get(kid)
            if key is None and not kid and len(self._keys) == 1:
                key = next(iter(self._keys.values()))
        if key is None:
            raise IdError("токен id підписано невідомим ключем")
        return key

    def _load_keys(self) -> None:
        document = self.http.get_json(self.discovery()["jwks_uri"])
        keys: dict[str, jwt.PyJWK] = {}
        for item in document.get("keys") or []:
            if not isinstance(item, dict) or item.get("use", "sig") != "sig":
                continue
            try:
                key = jwt.PyJWK.from_dict(item)
            except jwt.PyJWTError:
                continue  # a key type we do not use
            keys[str(item.get("kid") or "")] = key
        self._keys = keys
        self._keys_loaded_at = self.clock()
