"""Ports of the identity context, implemented in `infrastructure`."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from homebrew.identity.domain.session import Session
from homebrew.identity.domain.user import IdProfile, User


@dataclass(frozen=True)
class IdTokens:
    """A finished sign-in: the profile from the verified id_token and the raw id_token (for `id_token_hint`)."""

    profile: IdProfile
    id_token: str


@dataclass(frozen=True)
class LogoutClaims:
    """A verified back-channel `logout_token`: at least one of `sid` and `sub`."""

    sid: str | None
    sub: str | None


class IdProvider(Protocol):
    """id.voronin.app as an OIDC provider; homebrew is a public client (code + PKCE). Raises `IdError`."""

    def authorize_url(
        self, state: str, nonce: str, code_challenge: str, redirect_uri: str, prompt: str | None = None
    ) -> str: ...

    def exchange(self, code: str, verifier: str, redirect_uri: str, nonce: str) -> IdTokens:
        """Code → tokens; the id_token is verified (signature, `iss`, `aud`/`azp`, expiry, `nonce`)."""
        ...

    def verify_logout_token(self, token: str) -> LogoutClaims: ...

    def end_session_url(self, id_token: str | None, post_logout_uri: str) -> str:
        """Where the browser goes to sign out of id and come back to `post_logout_uri`."""
        ...


class UserStore(Protocol):
    def get(self, sub: str) -> User | None: ...

    def names(self, subs: list[str]) -> dict[str, str]:
        """Display name by `sub` for these subs, in one query; unknown subs are left out."""
        ...

    def upsert(self, user: User) -> None:
        """Creates the user or replaces its name and picture."""
        ...

    def delete(self, sub: str) -> None:
        """Deletes the user and its sessions; fails while other contexts' rows still point at it."""
        ...


class SessionStore(Protocol):
    def add(self, session: Session) -> None: ...

    def find(self, token_hash: bytes, now: datetime) -> Session | None:
        """The session if it has not expired at `now`."""
        ...

    def pop(self, token_hash: bytes) -> Session | None:
        """Deletes the session and returns what it was (expired or not)."""
        ...

    def delete_by_sid(self, sid: str) -> int: ...

    def delete_by_sub(self, sub: str) -> int: ...

    def delete_expired(self, now: datetime) -> int: ...

    def move(self, from_sub: str, to_sub: str) -> int:
        """Gives every session of `from_sub` to `to_sub` (merged accounts)."""
        ...
