"""`DndTokenVerifier` over pyjwt: dnd-sheet's server-to-server token, checked against dnd-sheet's own keys.

dnd.voronin.app reads a player's homebrew library with a short JWT it signs itself (Ed25519, `alg` EdDSA); homebrew
verifies it with dnd-sheet's public keys from `HOMEBREW_DND_JWKS_URL` (`/.well-known/jwks.json`). Checks:

- the header: `alg` exactly `EdDSA` (anything else, `none` and HS256 included, is refused before any key is
  looked at, so a public key can never serve as an HMAC secret) and a `kid`;
- the signature, with the one Ed25519 signing key of that `kid` in the JWKS (none or several: refused);
- `iss` `https://dnd.voronin.app` and `aud` `https://homebrew.voronin.app`, exactly (a list of audiences is refused);
- `exp` and `iat` required, numbers, `0 < exp − iat ≤ 60`; `iat` at most `LEEWAY` seconds ahead and `exp` at most
  `LEEWAY` seconds behind the clock (`nbf`, if present, likewise);
- `scope` a space-separated string containing `library:read`; `sub` a non-empty string, returned.

The keys are kept in memory. A `kid` not among them refetches the JWKS, at most once per `JWKS_REFRESH` seconds
(failed fetches count too, so a stream of made-up `kid`s cannot hammer dnd-sheet). While no keys were ever fetched,
or when the refetch for a new `kid` fails, verification is impossible: `DndKeysUnavailable` (the API answers 503).

Messages say which check failed: the API logs them and answers every one with the same 401.
"""

from __future__ import annotations

import json
import logging
import math
import threading
import urllib.error
import urllib.request
from typing import Any, Protocol

import jwt

from homebrew.publishing.domain.errors import DndKeysUnavailable, InvalidDndToken
from homebrew.shared.clock import Clock, SystemClock

logger = logging.getLogger("homebrew.publishing")

ISSUER = "https://dnd.voronin.app"
AUDIENCE = "https://homebrew.voronin.app"
SCOPE = "library:read"
ALGORITHM = "EdDSA"
#: `exp − iat` at most, seconds.
MAX_LIFETIME = 60
#: Clock skew allowed with dnd-sheet, seconds.
LEEWAY = 30
#: An unknown `kid` refetches the JWKS at most once per this many seconds.
JWKS_REFRESH = 60.0
TIMEOUT = 5.0
MAX_BYTES = 64 * 1024


class JwksFetcher(Protocol):
    """GET of dnd-sheet's JWKS: `UrllibJwksFetcher` in the app, a fake in tests. Any exception means unavailable."""

    def get_json(self, url: str) -> dict[str, Any]: ...


class UrllibJwksFetcher:
    """The standard library: a short timeout, at most 64 KB, a JSON object only."""

    def __init__(self, timeout: float = TIMEOUT) -> None:
        self._timeout = timeout

    def get_json(self, url: str) -> dict[str, Any]:
        request = urllib.request.Request(url, headers={"Accept": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                raw = response.read(MAX_BYTES + 1)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            raise DndKeysUnavailable(f"JWKS dnd-sheet недоступний: {exc}") from exc
        if len(raw) > MAX_BYTES:
            raise DndKeysUnavailable("JWKS dnd-sheet завеликий")
        try:
            document = json.loads(raw)
        except ValueError as exc:
            raise DndKeysUnavailable("JWKS dnd-sheet — не JSON") from exc
        if not isinstance(document, dict):
            raise DndKeysUnavailable("JWKS dnd-sheet — не JSON-обʼєкт")
        return document


class DndJwtVerifier:
    def __init__(self, jwks_url: str, http: JwksFetcher | None = None, clock: Clock | None = None) -> None:
        self._jwks_url = jwks_url
        self._http = http if http is not None else UrllibJwksFetcher()
        self._clock = clock if clock is not None else SystemClock()
        self._keys: dict[str, list[jwt.PyJWK]] = {}
        self._loaded = False
        self._fetched_at: float | None = None
        self._lock = threading.Lock()

    def verify(self, token: str) -> str:
        if not self._jwks_url:
            raise DndKeysUnavailable("HOMEBREW_DND_JWKS_URL не задано")
        key = self._key(_kid(token))
        try:
            claims = jwt.decode(
                token,
                key=key,
                algorithms=[ALGORITHM],
                audience=AUDIENCE,
                issuer=ISSUER,
                options={
                    "require": ["iss", "aud", "sub", "iat", "exp"],
                    "strict_aud": True,
                    # Times are checked below, against the injected clock.
                    "verify_exp": False,
                    "verify_iat": False,
                    "verify_nbf": False,
                },
            )
        except jwt.PyJWTError as exc:
            raise InvalidDndToken(f"токен не пройшов перевірку: {exc}") from exc
        return _checked_sub(claims, self._now())

    def _now(self) -> float:
        return self._clock.now().timestamp()

    def _key(self, kid: str) -> jwt.PyJWK:
        with self._lock:
            now = self._now()
            if kid not in self._keys and (self._fetched_at is None or now - self._fetched_at >= JWKS_REFRESH):
                self._fetched_at = now
                try:
                    self._keys = _signing_keys(self._http.get_json(self._jwks_url))
                except Exception as exc:  # whatever the fetch raised: dnd-sheet's keys are not to be had
                    logger.warning("dnd-sheet JWKS fetch failed: %s", exc)
                    raise DndKeysUnavailable(f"JWKS dnd-sheet недоступний: {exc}") from exc
                self._loaded = True
            candidates = self._keys.get(kid, [])
            loaded = self._loaded
        if not loaded:
            raise DndKeysUnavailable("ключі dnd-sheet ще не отримано")
        if not candidates:
            raise InvalidDndToken(f"невідомий kid {kid!r}")
        if len(candidates) > 1:
            raise InvalidDndToken(f"kid {kid!r} має кілька ключів")
        return candidates[0]


def _kid(token: str) -> str:
    """The header's `kid`, once `alg` is exactly EdDSA."""
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise InvalidDndToken(f"токен пошкоджений: {exc}") from exc
    if header.get("alg") != ALGORITHM:
        raise InvalidDndToken(f"alg {header.get('alg')!r}, очікується {ALGORITHM}")
    kid = header.get("kid")
    if not isinstance(kid, str) or not kid:
        raise InvalidDndToken("у токені немає kid")
    return kid


def _signing_keys(document: dict[str, Any]) -> dict[str, list[jwt.PyJWK]]:
    """Ed25519 signing keys of the JWKS by `kid` (a list, so that a duplicate `kid` is seen and refused)."""
    items = document.get("keys") if isinstance(document, dict) else None
    if not isinstance(items, list):
        raise ValueError("у JWKS немає списку keys")
    keys: dict[str, list[jwt.PyJWK]] = {}
    for item in items:
        if not isinstance(item, dict) or item.get("kty") != "OKP" or item.get("crv") != "Ed25519":
            continue
        if item.get("use", "sig") != "sig" or item.get("alg", ALGORITHM) != ALGORITHM:
            continue
        kid = item.get("kid")
        if not isinstance(kid, str) or not kid:
            continue
        try:
            key = jwt.PyJWK.from_dict(item, algorithm=ALGORITHM)
        except (jwt.PyJWTError, ValueError, TypeError):
            continue  # a broken key is skipped; the others still count
        keys.setdefault(kid, []).append(key)
    return keys


def _number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def _checked_sub(claims: dict[str, Any], now: float) -> str:
    exp, iat = claims.get("exp"), claims.get("iat")
    if not _number(exp) or not _number(iat):
        raise InvalidDndToken("exp або iat — не число")
    if not 0 < exp - iat <= MAX_LIFETIME:
        raise InvalidDndToken(f"тривалість токена {exp - iat} с, дозволено до {MAX_LIFETIME}")
    if iat > now + LEEWAY:
        raise InvalidDndToken("iat у майбутньому")
    if now >= exp + LEEWAY:
        raise InvalidDndToken("токен прострочений")
    nbf = claims.get("nbf")
    if nbf is not None and (not _number(nbf) or nbf > now + LEEWAY):
        raise InvalidDndToken("токен ще не дійсний (nbf)")
    scope = claims.get("scope")
    if not isinstance(scope, str) or SCOPE not in scope.split():
        raise InvalidDndToken(f"немає scope {SCOPE}")
    sub = claims.get("sub")
    if not isinstance(sub, str) or not sub.strip():
        raise InvalidDndToken("порожній sub")
    return sub
