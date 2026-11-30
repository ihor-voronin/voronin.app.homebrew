"""homebrew's own session: a random token in the `homebrew_session` cookie; only its SHA-256 is stored."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

SESSION_TTL = timedelta(days=30)


@dataclass(frozen=True)
class Session:
    """`sid` and `id_token` come from id: the first ends the session on back-channel logout, the second is the
    `id_token_hint` of sign-out."""

    token_hash: bytes
    sub: str
    sid: str | None
    id_token: str
    expires_at: datetime


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8")).digest()
