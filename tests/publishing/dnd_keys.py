"""dnd-sheet's side of the token, for tests: an Ed25519 key pair made here, its JWKS served by a fake fetcher,
and tokens signed with it exactly as dnd-sheet signs them."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from datetime import datetime
from typing import Any

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from jwt.algorithms import OKPAlgorithm

JWKS_URL = "http://dndsheet-app:8000/.well-known/jwks.json"
ISSUER = "https://dnd.voronin.app"
AUDIENCE = "https://homebrew.voronin.app"
#: Leave a claim out of the token.
DROP = object()


class DndKey:
    def __init__(self, kid: str) -> None:
        self.kid = kid
        self.private = Ed25519PrivateKey.generate()

    def jwk(self) -> dict[str, Any]:
        public = json.loads(OKPAlgorithm.to_jwk(self.private.public_key()))
        return {**public, "kid": self.kid, "use": "sig", "alg": "EdDSA"}

    def public_pem(self) -> bytes:
        return self.private.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )

    def sign(self, now: datetime, *, kid: Any = None, **claims: Any) -> str:
        """A token as dnd-sheet makes it at `now` (60 s lifetime); `claims` override, `DROP` removes."""
        payload = token_claims(now, **claims)
        headers = {} if kid is DROP else {"kid": self.kid if kid is None else kid}
        return jwt.encode(payload, self.private, algorithm="EdDSA", headers=headers)


def token_claims(now: datetime, **claims: Any) -> dict[str, Any]:
    iat = int(now.timestamp())
    payload: dict[str, Any] = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": "sub-bob",
        "scope": "library:read",
        "iat": iat,
        "exp": iat + 60,
    }
    payload.update(claims)
    return {name: value for name, value in payload.items() if value is not DROP}


def unsigned(now: datetime, kid: str, **claims: Any) -> str:
    """`alg: none`."""
    return _compact({"alg": "none", "typ": "JWT", "kid": kid}, token_claims(now, **claims), b"")


def hs256_with(secret: bytes, now: datetime, kid: str, **claims: Any) -> str:
    """HS256 with `secret` as the HMAC key (pyjwt refuses to make one with a public key, so by hand)."""
    header = {"alg": "HS256", "typ": "JWT", "kid": kid}
    signing_input = f"{_b64(json.dumps(header).encode())}.{_b64(json.dumps(token_claims(now, **claims)).encode())}"
    signature = hmac.new(secret, signing_input.encode(), hashlib.sha256).digest()
    return f"{signing_input}.{_b64(signature)}"


def _compact(header: dict, payload: dict, signature: bytes) -> str:
    return f"{_b64(json.dumps(header).encode())}.{_b64(json.dumps(payload).encode())}.{_b64(signature)}"


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


class FakeJwks:
    """dnd-sheet's `/.well-known/jwks.json` without the network; `down` makes it fail like a refused connection."""

    def __init__(self, *keys: DndKey) -> None:
        self.keys: list[Any] = [key.jwk() for key in keys]
        self.calls: list[str] = []
        self.down = False

    def serve(self, *keys: DndKey) -> None:
        self.keys = [key.jwk() for key in keys]

    def get_json(self, url: str) -> dict[str, Any]:
        self.calls.append(url)
        if self.down:
            raise OSError("connection refused")
        return {"keys": [dict(key) if isinstance(key, dict) else key for key in self.keys]}
