"""`AuthService` on in-memory stores: sessions, sign-out, back-channel logout and merged id accounts."""

import hashlib
import json
from datetime import timedelta
from pathlib import Path

import pytest
from authoring.fakes import FixedClock, InMemoryEntryStore, RecordingBus, at
from identity.identity_fakes import FakeIdProvider, InMemorySessionStore, InMemoryUserStore, contract

from homebrew.authoring.application.service import AuthoringService
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import HomebrewEntry
from homebrew.identity.application.auth import AuthService
from homebrew.identity.domain.errors import IdError
from homebrew.identity.domain.pkce import code_challenge
from homebrew.identity.domain.ports import LogoutClaims
from homebrew.identity.domain.session import SESSION_TTL, Session, token_hash
from homebrew.identity.domain.user import IdProfile, User
from homebrew.shared.errors import Unauthorized
from homebrew.shared.events import AccountsMerged
from homebrew.shared.system_authors import OPEN_MATERIALS_NAME, OPEN_MATERIALS_SUB

SPELL = Path(__file__).resolve().parent.parent / "authoring" / "fixtures" / "spell.json"
REDIRECT = "https://homebrew.voronin.app/api/v1/auth/callback"


class World:
    def __init__(self) -> None:
        self.users = InMemoryUserStore()
        self.sessions = InMemorySessionStore()
        self.id = FakeIdProvider()
        self.clock = FixedClock(at(2026, 11, 30))
        self.bus = RecordingBus()
        self.auth = AuthService(self.users, self.sessions, self.id, self.clock, self.bus)


@pytest.fixture
def world() -> World:
    return World()


def profile(sub: str = "sub-1", *, name: str = "Ігор", sid: str | None = "sid-1", merged: tuple = ()) -> IdProfile:
    return IdProfile(sub=sub, name=name, picture="https://id.example/p.png", sid=sid, merged_subs=merged)


def test_sign_in_stores_only_the_hash_for_30_days(world: World) -> None:
    token = world.auth.sign_in(profile(), "id-token-1")

    assert len(token) >= 40
    [stored] = world.sessions.sessions.values()
    assert stored == Session(
        token_hash=hashlib.sha256(token.encode()).digest(),
        sub="sub-1",
        sid="sid-1",
        id_token="id-token-1",
        expires_at=at(2026, 11, 30) + timedelta(days=30),
    )
    assert token_hash(token) == stored.token_hash
    assert world.users.get("sub-1") == User("sub-1", "Ігор", "https://id.example/p.png")
    assert world.auth.current(token) == User("sub-1", "Ігор", "https://id.example/p.png")


def test_each_sign_in_is_a_new_session_and_the_newest_profile(world: World) -> None:
    first = world.auth.sign_in(profile(), "t1")
    second = world.auth.sign_in(profile(name="Ігор В."), "t2")

    assert first != second
    assert len(world.sessions.sessions) == 2
    assert world.auth.current(first).name == "Ігор В."


def test_current_ignores_unknown_and_expired_sessions(world: World) -> None:
    token = world.auth.sign_in(profile(), "t")

    assert world.auth.current(None) is None
    assert world.auth.current("") is None
    assert world.auth.current("not-a-session") is None
    world.clock.current += SESSION_TTL - timedelta(seconds=1)
    assert world.auth.current(token) is not None
    world.clock.current += timedelta(seconds=1)
    assert world.auth.current(token) is None
    with pytest.raises(Unauthorized):
        world.auth.require(token)


def test_sign_in_drops_expired_sessions(world: World) -> None:
    world.auth.sign_in(profile(), "old")
    world.clock.current += SESSION_TTL
    world.auth.sign_in(profile(), "new")

    assert [s.id_token for s in world.sessions.sessions.values()] == ["new"]


def test_sign_out_returns_the_id_token(world: World) -> None:
    token = world.auth.sign_in(profile(), "id-token-1")

    assert world.auth.sign_out(token) == "id-token-1"
    assert world.auth.current(token) is None
    assert world.auth.sign_out(token) is None
    assert world.auth.sign_out(None) is None


def test_logout_sid_ends_only_that_id_session(world: World) -> None:
    a = world.auth.sign_in(profile(sid="sid-1"), "t")
    b = world.auth.sign_in(profile(sid="sid-1"), "t")
    c = world.auth.sign_in(profile(sid="sid-2"), "t")

    assert world.auth.logout_sid("sid-1") == 2
    assert (world.auth.current(a), world.auth.current(b)) == (None, None)
    assert world.auth.current(c) is not None


def test_backchannel_logout_by_sid_or_by_sub(world: World) -> None:
    a = world.auth.sign_in(profile(sid="sid-1"), "t")
    b = world.auth.sign_in(profile(sid="sid-2"), "t")
    other = world.auth.sign_in(profile("sub-2", sid="sid-3"), "t")
    world.id.logout_tokens = {
        "by-sid": LogoutClaims(sid="sid-1", sub="sub-1"),
        "by-sub": LogoutClaims(sid=None, sub="sub-1"),
    }

    assert world.auth.backchannel_logout("by-sid") == 1
    assert world.auth.current(a) is None
    assert world.auth.current(b) is not None
    assert world.auth.backchannel_logout("by-sub") == 1
    assert world.auth.current(b) is None
    assert world.auth.current(other) is not None
    with pytest.raises(IdError):
        world.auth.backchannel_logout("forged")


def test_login_round_trip_through_the_provider(world: World) -> None:
    start = world.auth.start_login(REDIRECT)

    assert world.id.authorized == [
        {
            "state": start.state,
            "nonce": start.nonce,
            "code_challenge": code_challenge(start.verifier),
            "redirect_uri": REDIRECT,
        }
    ]
    assert len({start.state, start.nonce, start.verifier}) == 3
    token = world.auth.finish_login("good-code", start.verifier, start.nonce, REDIRECT)
    assert world.auth.current(token).sub == "sub-1"
    with pytest.raises(IdError):
        world.auth.finish_login("good-code", "other-verifier", start.nonce, REDIRECT)


def test_end_session_url_falls_back_to_the_site_when_id_is_down(world: World) -> None:
    assert "id_token_hint=t" in world.auth.end_session_url("t", "https://homebrew.voronin.app/")

    def down(id_token, post_logout_uri):
        raise IdError("id недоступний")

    world.id.end_session_url = down
    assert world.auth.end_session_url("t", "https://homebrew.voronin.app/") == "https://homebrew.voronin.app/"


def test_merged_subs_move_data(world: World) -> None:
    """Review Focus 4: what an account id merged into this one had in homebrew becomes this account's."""
    entries = InMemoryEntryStore()
    authoring = AuthoringService(entries, contract(), world.clock, world.bus)
    seen: list[tuple[bool, bool]] = []

    def on_merge(event: AccountsMerged) -> None:
        # Other contexts move their rows while both users exist (foreign keys hold).
        seen.append((world.users.get(event.from_sub) is not None, world.users.get(event.to_sub) is not None))
        authoring.reassign(event.from_sub, event.to_sub)

    world.bus.subscribe(AccountsMerged, on_merge)
    draft = Draft.from_json(json.loads(SPELL.read_text(encoding="utf-8")))
    old_token = world.auth.sign_in(profile("old-1", name="Старе імʼя", sid="sid-old"), "t-old")
    entries.create(HomebrewEntry(id="hb-aaaaaaaaaa", author_sub="old-1", category="spell", draft=draft))
    entries.create(HomebrewEntry(id="hb-bbbbbbbbbb", author_sub="someone", category="spell", draft=draft))

    token = world.auth.sign_in(profile("sub-1", merged=("old-1", "never-signed-in")), "t-new")

    assert [(e.from_sub, e.to_sub) for e in world.bus.of(AccountsMerged)] == [("old-1", "sub-1")]
    assert seen == [(True, True)]
    assert world.users.get("old-1") is None
    assert world.users.get("sub-1").name == "Ігор"
    assert world.auth.current(old_token) == world.auth.current(token)
    assert world.auth.current(old_token).sub == "sub-1"
    assert [e.id for e in entries.by_author("sub-1")] == ["hb-aaaaaaaaaa"]
    assert entries.by_author("old-1") == []
    assert entries.get("hb-bbbbbbbbbb").author_sub == "someone"

    # Signing in again with the same claim changes nothing more.
    world.auth.sign_in(profile("sub-1", merged=("old-1",)), "t-again")
    assert len(world.bus.of(AccountsMerged)) == 1


def test_merge_into_an_existing_user_keeps_the_newest_profile(world: World) -> None:
    world.auth.sign_in(profile("sub-1", name="Було"), "t")
    world.auth.sign_in(profile("old-1"), "t")

    world.auth.sign_in(profile("sub-1", name="Стало", merged=("old-1", "sub-1")), "t")

    assert set(world.users.users) == {"sub-1"}
    assert world.users.get("sub-1").name == "Стало"
    assert {s.sub for s in world.sessions.sessions.values()} == {"sub-1"}
    assert [(e.from_sub, e.to_sub) for e in world.bus.of(AccountsMerged)] == [("old-1", "sub-1")]


# --- the system author of open materials ------------------------------------------------------------------------


def test_the_open_materials_author_has_a_name_without_an_account(world: World) -> None:
    world.auth.sign_in(profile("sub-1"), "t")

    assert world.auth.user(OPEN_MATERIALS_SUB) == User(OPEN_MATERIALS_SUB, OPEN_MATERIALS_NAME)
    assert world.auth.names([OPEN_MATERIALS_SUB, "sub-1", "unknown"]) == {
        OPEN_MATERIALS_SUB: OPEN_MATERIALS_NAME,
        "sub-1": "Ігор",
    }


def test_the_name_comes_from_code_even_if_a_users_row_says_otherwise(world: World) -> None:
    """Production has a `users` row for it (entries reference users): what the site shows is still the code's."""
    world.users.upsert(User(OPEN_MATERIALS_SUB, "щось інше"))

    assert world.auth.user(OPEN_MATERIALS_SUB).name == OPEN_MATERIALS_NAME
    assert world.auth.names([OPEN_MATERIALS_SUB]) == {OPEN_MATERIALS_SUB: OPEN_MATERIALS_NAME}


def test_a_system_sub_cannot_sign_in(world: World) -> None:
    with pytest.raises(IdError):
        world.auth.sign_in(profile(OPEN_MATERIALS_SUB), "t")

    assert world.sessions.sessions == {}
    assert world.users.get(OPEN_MATERIALS_SUB) is None


def test_a_system_sub_is_never_merged_away(world: World) -> None:
    world.users.upsert(User(OPEN_MATERIALS_SUB, OPEN_MATERIALS_NAME))  # the row the migration inserts

    world.auth.sign_in(profile("sub-1", merged=(OPEN_MATERIALS_SUB,)), "t")

    assert world.bus.of(AccountsMerged) == []
    assert world.users.get(OPEN_MATERIALS_SUB) is not None
