"""`DndJwtVerifier`: dnd-sheet's short Ed25519 tokens, checked against its JWKS (a fake fetcher, real keys)."""

import json
import threading
from datetime import timedelta

import pytest
from authoring.fakes import FixedClock, at
from dnd_keys import (
    DROP,
    JWKS_URL,
    DndKey,
    FakeJwks,
    LocalJwks,
    Monotonic,
    follows,
    foreign_alg,
    hs256_with,
    unsigned,
)

from homebrew.publishing.domain.errors import DndKeysUnavailable, InvalidDndToken
from homebrew.publishing.infrastructure.dnd_jwt import MAX_BYTES, DndJwtVerifier, UrllibJwksFetcher

NOW = at(2026, 11, 30, 12, 0)


@pytest.fixture(scope="module")
def k1() -> DndKey:
    return DndKey("k1")


@pytest.fixture(scope="module")
def k2() -> DndKey:
    return DndKey("k2")


def make(*keys: DndKey) -> tuple[DndJwtVerifier, FakeJwks, FixedClock]:
    """The throttle's monotonic time follows the test clock here; `test_throttle_*` separates the two."""
    jwks = FakeJwks(*keys)
    clock = FixedClock(NOW)
    verifier = DndJwtVerifier(JWKS_URL, http=jwks, clock=clock, monotonic=follows(clock))
    return verifier, jwks, clock


def test_valid_token_gives_sub(k1: DndKey) -> None:
    verifier, jwks, _ = make(k1)

    assert verifier.verify(k1.sign(NOW)) == "sub-bob"
    assert jwks.calls == [JWKS_URL]


def test_keys_are_cached(k1: DndKey) -> None:
    verifier, jwks, clock = make(k1)
    verifier.verify(k1.sign(NOW))
    clock.current = NOW + timedelta(hours=1)

    assert verifier.verify(k1.sign(clock.current, sub="sub-carol")) == "sub-carol"
    assert len(jwks.calls) == 1


def test_scope_among_others(k1: DndKey) -> None:
    verifier, _, _ = make(k1)

    assert verifier.verify(k1.sign(NOW, scope="openid library:read profile")) == "sub-bob"


def test_clock_leeway(k1: DndKey) -> None:
    verifier, _, clock = make(k1)
    token = k1.sign(NOW)

    clock.current = NOW + timedelta(seconds=85)  # 25 s past exp: within the 30 s leeway
    assert verifier.verify(token) == "sub-bob"
    clock.current = NOW + timedelta(seconds=95)  # 35 s past exp
    with pytest.raises(InvalidDndToken):
        verifier.verify(token)


def test_iat_slightly_ahead_is_fine(k1: DndKey) -> None:
    verifier, _, _ = make(k1)
    iat = int(NOW.timestamp()) + 20

    assert verifier.verify(k1.sign(NOW, iat=iat, exp=iat + 60)) == "sub-bob"


T = int(NOW.timestamp())


@pytest.mark.parametrize(
    "claims",
    [
        pytest.param({"iat": T - 200, "exp": T - 140}, id="expired"),
        pytest.param({"iss": "https://evil.example"}, id="wrong-iss"),
        pytest.param({"iss": DROP}, id="no-iss"),
        pytest.param({"aud": "https://other.voronin.app"}, id="wrong-aud"),
        pytest.param({"aud": ["https://homebrew.voronin.app", "https://other.voronin.app"]}, id="aud-list"),
        pytest.param({"aud": DROP}, id="no-aud"),
        pytest.param({"exp": T + 61}, id="lifetime-over-60s"),
        pytest.param({"iat": T - 3600, "exp": T + 30}, id="lifetime-hour"),
        pytest.param({"exp": DROP}, id="no-exp"),
        pytest.param({"iat": DROP}, id="no-iat"),
        pytest.param({"iat": T + 45, "exp": T + 100}, id="iat-in-future"),
        pytest.param({"exp": T, "iat": T}, id="zero-lifetime"),
        pytest.param({"exp": "soon"}, id="exp-not-number"),
        pytest.param({"iat": True}, id="iat-bool"),
        pytest.param({"scope": DROP}, id="no-scope"),
        pytest.param({"scope": "library:write"}, id="other-scope"),
        pytest.param({"scope": "library:readx"}, id="scope-prefix"),
        pytest.param({"scope": ["library:read"]}, id="scope-list"),
        pytest.param({"sub": ""}, id="empty-sub"),
        pytest.param({"sub": "   "}, id="blank-sub"),
        pytest.param({"sub": DROP}, id="no-sub"),
        pytest.param({"sub": 42}, id="sub-not-string"),
        pytest.param({"nbf": T + 120}, id="not-before-future"),
        pytest.param({"nbf": 10**400}, id="nbf-huge"),
        pytest.param({"exp": 10**400}, id="exp-huge"),
        pytest.param({"iat": 10**400, "exp": 10**400 + 30}, id="iat-exp-huge"),
        pytest.param({"iat": -(10**400)}, id="iat-huge-negative"),
        pytest.param({"exp": 1e308, "iat": 1e308 - 30}, id="float-huge"),
    ],
)
def test_refused_claims(k1: DndKey, claims: dict) -> None:
    verifier, _, _ = make(k1)

    with pytest.raises(InvalidDndToken):
        verifier.verify(k1.sign(NOW, **claims))


def test_alg_none_refused_before_any_key_is_looked_at(k1: DndKey) -> None:
    verifier, jwks, _ = make(k1)

    with pytest.raises(InvalidDndToken):
        verifier.verify(unsigned(NOW, "k1"))
    assert jwks.calls == []


def test_hs256_with_public_key_as_secret_refused(k1: DndKey) -> None:
    verifier, jwks, _ = make(k1)
    for secret in (k1.public_pem(), k1.jwk()["x"].encode()):
        with pytest.raises(InvalidDndToken):
            verifier.verify(hs256_with(secret, NOW, "k1"))
    assert jwks.calls == []


@pytest.mark.parametrize("alg", ["RS256", "ES256"])
def test_other_asymmetric_algs_refused_before_any_key_is_looked_at(k1: DndKey, alg: str) -> None:
    verifier, jwks, _ = make(k1)

    with pytest.raises(InvalidDndToken):
        verifier.verify(foreign_alg(alg, NOW, "k1"))
    assert jwks.calls == []


def test_signed_by_another_key_with_same_kid_refused(k1: DndKey) -> None:
    impostor = DndKey("k1")
    verifier, _, _ = make(k1)

    with pytest.raises(InvalidDndToken):
        verifier.verify(impostor.sign(NOW))


def test_tampered_payload_refused(k1: DndKey) -> None:
    verifier, _, _ = make(k1)
    header, _, signature = k1.sign(NOW).split(".")
    _, other_payload, _ = k1.sign(NOW, sub="sub-alice").split(".")

    with pytest.raises(InvalidDndToken):
        verifier.verify(f"{header}.{other_payload}.{signature}")


def test_missing_kid_refused_without_fetching(k1: DndKey) -> None:
    verifier, jwks, _ = make(k1)

    with pytest.raises(InvalidDndToken):
        verifier.verify(k1.sign(NOW, kid=DROP))
    assert jwks.calls == []


@pytest.mark.parametrize("token", ["", "garbage", "a.b.c", "a.b"])
def test_garbage_refused_without_fetching(k1: DndKey, token: str) -> None:
    verifier, jwks, _ = make(k1)

    with pytest.raises(InvalidDndToken):
        verifier.verify(token)
    assert jwks.calls == []


def test_two_keys_with_the_same_kid_refused(k1: DndKey) -> None:
    twin = DndKey("k1")
    verifier, _, _ = make(k1, twin)

    with pytest.raises(InvalidDndToken):
        verifier.verify(k1.sign(NOW))


def test_only_ed25519_signing_keys_are_used(k1: DndKey) -> None:
    verifier, jwks, _ = make(k1)
    jwks.keys = [
        {**k1.jwk(), "use": "enc"},
        {**k1.jwk(), "alg": "RS256"},
        {**k1.jwk(), "crv": "X25519"},
        {"kty": "RSA", "kid": "k1", "n": "AQAB", "e": "AQAB"},
        {"kty": "OKP", "crv": "Ed25519", "kid": "k1", "x": "not base64!"},
        "not a key",
    ]

    with pytest.raises(InvalidDndToken):
        verifier.verify(k1.sign(NOW))


def test_unknown_kid_refetches_at_most_once_a_minute(k1: DndKey, k2: DndKey) -> None:
    verifier, jwks, clock = make(k1)
    assert verifier.verify(k1.sign(NOW)) == "sub-bob"  # first fetch

    jwks.serve(k1, k2)  # dnd-sheet rotated its key, within the minute
    with pytest.raises(InvalidDndToken):
        verifier.verify(k2.sign(NOW))
    assert len(jwks.calls) == 1

    clock.current = NOW + timedelta(seconds=60)
    assert verifier.verify(k2.sign(clock.current)) == "sub-bob"  # refetched once
    assert verifier.verify(k1.sign(clock.current)) == "sub-bob"
    with pytest.raises(InvalidDndToken):
        verifier.verify(k2.sign(clock.current, kid="k3"))  # unknown again, within the minute: no fetch
    assert len(jwks.calls) == 2


def test_jwks_down_is_unavailable(k1: DndKey) -> None:
    verifier, jwks, clock = make(k1)
    jwks.down = True

    with pytest.raises(DndKeysUnavailable):
        verifier.verify(k1.sign(NOW))
    with pytest.raises(DndKeysUnavailable):  # no keys yet: still unavailable, without hammering dnd-sheet
        verifier.verify(k1.sign(NOW))
    assert len(jwks.calls) == 1

    jwks.down = False
    clock.current = NOW + timedelta(seconds=60)
    assert verifier.verify(k1.sign(clock.current)) == "sub-bob"


def test_jwks_down_on_rotation_keeps_known_keys(k1: DndKey, k2: DndKey) -> None:
    verifier, jwks, clock = make(k1)
    verifier.verify(k1.sign(NOW))
    jwks.down = True
    clock.current = NOW + timedelta(minutes=5)

    with pytest.raises(DndKeysUnavailable):
        verifier.verify(k2.sign(clock.current))
    assert verifier.verify(k1.sign(clock.current)) == "sub-bob"


def test_after_a_failed_refetch_unknown_kid_is_unavailable_until_a_fetch_succeeds(k1: DndKey, k2: DndKey) -> None:
    verifier, jwks, clock = make(k1)
    verifier.verify(k1.sign(NOW))
    jwks.down = True
    clock.current = NOW + timedelta(minutes=5)
    with pytest.raises(DndKeysUnavailable):
        verifier.verify(k2.sign(clock.current))

    clock.current += timedelta(seconds=30)  # within the throttle: no fetch, and still 503, not 401
    for kid in ("k2", "made-up"):
        with pytest.raises(DndKeysUnavailable):
            verifier.verify(k2.sign(clock.current, kid=kid))
    assert len(jwks.calls) == 2

    jwks.down = False
    jwks.serve(k1, k2)
    clock.current += timedelta(seconds=30)
    assert verifier.verify(k2.sign(clock.current)) == "sub-bob"  # refetched
    with pytest.raises(InvalidDndToken):  # the fetch worked: an unknown kid is a plain 401 again
        verifier.verify(k2.sign(clock.current, kid="made-up"))
    assert len(jwks.calls) == 3


def test_throttle_follows_monotonic_time_not_the_wall_clock(k1: DndKey, k2: DndKey) -> None:
    jwks = FakeJwks(k1)
    clock = FixedClock(NOW)
    ticks = Monotonic()
    verifier = DndJwtVerifier(JWKS_URL, http=jwks, clock=clock, monotonic=ticks)
    verifier.verify(k1.sign(NOW))
    jwks.serve(k1, k2)

    clock.current = NOW + timedelta(hours=1)  # the wall clock jumped; monotonic time did not
    with pytest.raises(InvalidDndToken):
        verifier.verify(k2.sign(clock.current))
    assert len(jwks.calls) == 1

    ticks.value += 60
    assert verifier.verify(k2.sign(clock.current)) == "sub-bob"
    assert len(jwks.calls) == 2


def test_known_kid_verifies_without_the_lock(k1: DndKey) -> None:
    """A refetch for an unknown kid (here: the lock held) never holds up tokens signed with a known key."""
    verifier, _, _ = make(k1)
    verifier.verify(k1.sign(NOW))
    results: list[str] = []

    with verifier._lock:  # as if a slow JWKS fetch were under way
        worker = threading.Thread(target=lambda: results.append(verifier.verify(k1.sign(NOW))), daemon=True)
        worker.start()
        worker.join(timeout=5)

    assert results == ["sub-bob"]


def test_bad_jwks_document_is_unavailable(k1: DndKey) -> None:
    verifier, jwks, _ = make(k1)
    jwks.get_json = lambda url: {"keys": "nope"}  # type: ignore[method-assign]

    with pytest.raises(DndKeysUnavailable):
        verifier.verify(k1.sign(NOW))


def test_not_configured_is_unavailable(k1: DndKey) -> None:
    jwks = FakeJwks(k1)
    verifier = DndJwtVerifier("", http=jwks, clock=FixedClock(NOW))

    with pytest.raises(DndKeysUnavailable):
        verifier.verify(k1.sign(NOW))
    assert jwks.calls == []


def test_urllib_fetcher_unreachable_is_unavailable() -> None:
    with pytest.raises(DndKeysUnavailable):
        UrllibJwksFetcher(timeout=2.0).get_json("http://127.0.0.1:9/.well-known/jwks.json")


def test_urllib_fetcher_reads_a_jwks(k1: DndKey) -> None:
    with LocalJwks(json.dumps({"keys": [k1.jwk()]}).encode()) as server:
        assert UrllibJwksFetcher().get_json(server.url) == {"keys": [k1.jwk()]}


def test_urllib_fetcher_ignores_proxy_settings(k1: DndKey, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("http_proxy", "HTTP_PROXY", "all_proxy", "ALL_PROXY"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)

    with LocalJwks(json.dumps({"keys": [k1.jwk()]}).encode()) as server:
        assert UrllibJwksFetcher(timeout=2.0).get_json(server.url) == {"keys": [k1.jwk()]}
        assert server.hits == 1


def test_urllib_fetcher_does_not_follow_redirects(k1: DndKey) -> None:
    with (
        LocalJwks(json.dumps({"keys": [k1.jwk()]}).encode()) as target,
        LocalJwks(b"", status=302, headers={"Location": target.url}) as redirecting,
    ):
        with pytest.raises(DndKeysUnavailable):
            UrllibJwksFetcher(timeout=2.0).get_json(redirecting.url)
        assert target.hits == 0


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(b'{"keys": []}' + b" " * MAX_BYTES, id="over-64KB"),
        pytest.param(b'[{"keys": []}]', id="array"),
        pytest.param(b'"keys"', id="string"),
        pytest.param(b"not json", id="not-json"),
    ],
)
def test_urllib_fetcher_refuses_bad_documents(body: bytes) -> None:
    with LocalJwks(body) as server, pytest.raises(DndKeysUnavailable):
        UrllibJwksFetcher(timeout=2.0).get_json(server.url)


def test_urllib_fetcher_error_status_is_unavailable() -> None:
    with LocalJwks(b"{}", status=500) as server, pytest.raises(DndKeysUnavailable):
        UrllibJwksFetcher(timeout=2.0).get_json(server.url)
