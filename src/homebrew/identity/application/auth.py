"""Sign-in through id.voronin.app and homebrew's own sessions.

Other contexts' api layers require a signed-in user with `AuthService.require(token)` on the token from the
`SESSION_COOKIE` cookie; it raises `Unauthorized`, which the API answers with a 401 problem.
"""

import secrets
from collections.abc import Iterable
from dataclasses import dataclass

from homebrew.identity.domain.errors import IdError
from homebrew.identity.domain.pkce import code_challenge
from homebrew.identity.domain.ports import IdProvider, SessionStore, UserStore
from homebrew.identity.domain.session import SESSION_TTL, Session, new_token, token_hash
from homebrew.identity.domain.user import IdProfile, User
from homebrew.shared.clock import Clock
from homebrew.shared.errors import Unauthorized
from homebrew.shared.events import AccountsMerged, EventBus
from homebrew.shared.system_authors import SYSTEM_AUTHORS, is_system

#: The signed-in user as other contexts' api layers type it (what `AuthService.require` returns).
CurrentUser = User

#: The session cookie (HttpOnly, SameSite=Lax, Path=/, host-only).
SESSION_COOKIE = "homebrew_session"


@dataclass(frozen=True)
class LoginStart:
    """Where to send the browser, and what the callback needs back (kept in the signed flow cookie)."""

    url: str
    state: str
    nonce: str
    verifier: str


class AuthService:
    def __init__(
        self, users: UserStore, sessions: SessionStore, id_provider: IdProvider, clock: Clock, bus: EventBus
    ) -> None:
        self._users = users
        self._sessions = sessions
        self._id = id_provider
        self._clock = clock
        self._bus = bus

    def start_login(self, redirect_uri: str) -> LoginStart:
        """Fresh `state`, `nonce` and PKCE verifier, and id's authorize URL for them. Raises `IdError`."""
        state, nonce, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(24), secrets.token_urlsafe(48)
        url = self._id.authorize_url(state, nonce, code_challenge(verifier), redirect_uri)
        return LoginStart(url, state, nonce, verifier)

    def finish_login(self, code: str, verifier: str, nonce: str, redirect_uri: str) -> str:
        """Exchanges the code at id and signs in; returns the raw session token. Raises `IdError`."""
        tokens = self._id.exchange(code, verifier, redirect_uri, nonce)
        return self.sign_in(tokens.profile, tokens.id_token)

    def sign_in(self, profile: IdProfile, id_token: str) -> str:
        """Creates or updates the user and opens a 30-day session; returns the raw token (only its hash is stored).

        Accounts id merged into this one (`merged_subs`) that have a homebrew user are folded in first. For each:
        the user of `profile.sub` exists (with the newest profile), `AccountsMerged` goes to the other contexts so
        they move their rows while both users exist (foreign keys), then the old user's sessions move and the old
        user is deleted. Every step is idempotent: an interrupted sign-in is completed by the next one.

        A system author (`homebrew.shared.system_authors`) never signs in and is never merged away: id does not issue
        such subs, and if one ever came, its entries must not change hands.
        """
        if is_system(profile.sub):
            raise IdError("Системний автор не може увійти")
        self._users.upsert(profile.user)
        for old in profile.merged_subs:
            if old == profile.sub or is_system(old) or self._users.get(old) is None:
                continue
            self._bus.publish(AccountsMerged(from_sub=old, to_sub=profile.sub))
            self._sessions.move(old, profile.sub)
            self._users.delete(old)
        now = self._clock.now()
        self._sessions.delete_expired(now)
        token = new_token()
        self._sessions.add(Session(token_hash(token), profile.sub, profile.sid, id_token, now + SESSION_TTL))
        return token

    def current(self, token: str | None) -> User | None:
        """The signed-in user, or `None` for no, an unknown or an expired session."""
        if not token:
            return None
        session = self._sessions.find(token_hash(token), self._clock.now())
        return None if session is None else self._users.get(session.sub)

    def user(self, sub: str) -> User | None:
        """Who a `sub` is (for other contexts that show an author's name and picture). A system author's name is
        the code's (`SYSTEM_AUTHORS`), whatever its `users` row says: that row exists only for the foreign keys."""
        if sub in SYSTEM_AUTHORS:
            return User(sub, SYSTEM_AUTHORS[sub])
        return self._users.get(sub)

    def names(self, subs: Iterable[str]) -> dict[str, str]:
        """Display name by `sub`, for many authors in one lookup (unknown subs are left out)."""
        wanted = list(dict.fromkeys(subs))
        accounts = [sub for sub in wanted if sub not in SYSTEM_AUTHORS]
        names = self._users.names(accounts) if accounts else {}
        names.update({sub: SYSTEM_AUTHORS[sub] for sub in wanted if sub in SYSTEM_AUTHORS})
        return names

    def require(self, token: str | None) -> User:
        user = self.current(token)
        if user is None:
            raise Unauthorized
        return user

    def sign_out(self, token: str | None) -> str | None:
        """Ends the session; returns its id_token for id's `id_token_hint`."""
        if not token:
            return None
        session = self._sessions.pop(token_hash(token))
        return None if session is None else session.id_token

    def end_session_url(self, id_token: str | None, post_logout_uri: str) -> str:
        """Sign-out at id; when id cannot be reached, straight back to `post_logout_uri`."""
        try:
            return self._id.end_session_url(id_token, post_logout_uri)
        except IdError:
            return post_logout_uri

    def logout_sid(self, sid: str) -> int:
        """Ends the sessions opened from id's session `sid`."""
        return self._sessions.delete_by_sid(sid)

    def backchannel_logout(self, logout_token: str) -> int:
        """id's back-channel logout: the sessions of its `sid`, or without one every session of `sub`.
        Raises `IdError` for a token that fails verification."""
        claims = self._id.verify_logout_token(logout_token)
        if claims.sid:
            return self.logout_sid(claims.sid)
        return self._sessions.delete_by_sub(claims.sub) if claims.sub else 0
