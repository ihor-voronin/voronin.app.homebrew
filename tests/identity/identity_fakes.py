"""In-memory stand-ins for the identity ports and a fake id.voronin.app, plus the app's fake `Deps`."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from functools import cache
from urllib.parse import urlencode

from authoring.fakes import FixedClock, InMemoryEntryStore
from cards.fakes import InMemoryCardStore
from library.fakes import InMemoryLibraryStore

from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.identity.domain.errors import IdError
from homebrew.identity.domain.pkce import code_challenge
from homebrew.identity.domain.ports import IdTokens, LogoutClaims
from homebrew.identity.domain.session import Session
from homebrew.identity.domain.user import IdProfile, User
from homebrew.main import Deps
from homebrew.settings import Settings

LOGIN_KEY = "a1" * 32
ID = "https://id.example"


class InMemoryUserStore:
    def __init__(self) -> None:
        self.users: dict[str, User] = {}

    def get(self, sub: str) -> User | None:
        return self.users.get(sub)

    def names(self, subs: list[str]) -> dict[str, str]:
        return {sub: self.users[sub].name for sub in subs if sub in self.users}

    def upsert(self, user: User) -> None:
        self.users[user.sub] = user

    def delete(self, sub: str) -> None:
        self.users.pop(sub, None)


class InMemorySessionStore:
    def __init__(self) -> None:
        self.sessions: dict[bytes, Session] = {}

    def add(self, session: Session) -> None:
        self.sessions[session.token_hash] = session

    def find(self, token_hash: bytes, now: datetime) -> Session | None:
        session = self.sessions.get(token_hash)
        return session if session is not None and session.expires_at > now else None

    def pop(self, token_hash: bytes) -> Session | None:
        return self.sessions.pop(token_hash, None)

    def delete_by_sid(self, sid: str) -> int:
        return self._delete(lambda s: s.sid == sid)

    def delete_by_sub(self, sub: str) -> int:
        return self._delete(lambda s: s.sub == sub)

    def delete_expired(self, now: datetime) -> int:
        return self._delete(lambda s: s.expires_at <= now)

    def move(self, from_sub: str, to_sub: str) -> int:
        moved = [h for h, s in self.sessions.items() if s.sub == from_sub]
        for token_hash in moved:
            self.sessions[token_hash] = replace(self.sessions[token_hash], sub=to_sub)
        return len(moved)

    def _delete(self, match) -> int:
        gone = [h for h, s in self.sessions.items() if match(s)]
        for token_hash in gone:
            del self.sessions[token_hash]
        return len(gone)


class FakeIdProvider:
    """id.voronin.app without the network: it remembers what `authorize_url` sent and, like the real one, gives
    tokens only for the right code, PKCE verifier, nonce and redirect URI. `profile` is who signs in next."""

    def __init__(self) -> None:
        self.profile = IdProfile(sub="sub-1", name="Ігор", picture=None, sid="sid-1", merged_subs=())
        self.authorized: list[dict[str, str | None]] = []
        self.logout_tokens: dict[str, LogoutClaims] = {}
        self.unavailable = False

    def authorize_url(
        self, state: str, nonce: str, code_challenge: str, redirect_uri: str, prompt: str | None = None
    ) -> str:
        if self.unavailable:
            raise IdError("id недоступний")
        self.authorized.append(
            {"state": state, "nonce": nonce, "code_challenge": code_challenge, "redirect_uri": redirect_uri}
        )
        return f"{ID}/oauth/v2/authorize?" + urlencode({"state": state, "redirect_uri": redirect_uri})

    def exchange(self, code: str, verifier: str, redirect_uri: str, nonce: str) -> IdTokens:
        if not self.authorized:
            raise IdError("id не починав входу")
        start = self.authorized[-1]
        if (
            code != "good-code"
            or code_challenge(verifier) != start["code_challenge"]
            or nonce != start["nonce"]
            or redirect_uri != start["redirect_uri"]
        ):
            raise IdError("id відмовив")
        return IdTokens(profile=self.profile, id_token=f"id-token-of-{self.profile.sub}")

    def verify_logout_token(self, token: str) -> LogoutClaims:
        claims = self.logout_tokens.get(token)
        if claims is None:
            raise IdError("logout_token не пройшов перевірку")
        return claims

    def end_session_url(self, id_token: str | None, post_logout_uri: str) -> str:
        params = {"client_id": "cid", "post_logout_redirect_uri": post_logout_uri}
        if id_token:
            params["id_token_hint"] = id_token
        return f"{ID}/oidc/v1/end_session?{urlencode(params)}"


@cache
def contract() -> JsonFormatContract:
    return JsonFormatContract.load(repo_contract_dir())


def make_settings(**env: str) -> Settings:
    return Settings.from_env(
        {
            "HOMEBREW_DATABASE_URL": "postgresql://x/y",
            "HOMEBREW_ID_CLIENT_ID": "cid",
            "HOMEBREW_LOGIN_KEY": LOGIN_KEY,
            **env,
        }
    )


def fake_deps(clock: FixedClock | None = None) -> Deps:
    return Deps(
        users=InMemoryUserStore(),
        sessions=InMemorySessionStore(),
        id_provider=FakeIdProvider(),
        entries=InMemoryEntryStore(),
        contract=contract(),
        library=InMemoryLibraryStore(),
        cards=InMemoryCardStore(),
        clock=clock or FixedClock(datetime.fromisoformat("2026-11-30T12:00:00+00:00")),
    )
