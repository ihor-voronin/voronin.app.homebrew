"""The API for dnd-sheet (`/api/v1/library`, `/api/v1/versions/latest`) on fakes, with real Ed25519 tokens."""

import hashlib
import json
from datetime import timedelta
from pathlib import Path

from authoring.fakes import FixedClock, at
from dnd_keys import JWKS_URL, DndKey, FakeJwks, hs256_with, unsigned
from fastapi.testclient import TestClient
from identity.identity_fakes import fake_deps, make_settings

from homebrew.identity.domain.user import IdProfile
from homebrew.main import create_app
from homebrew.publishing.infrastructure.dnd_jwt import DndJwtVerifier

BASE = "https://testserver"
PROBLEM = "application/problem+json"
SPELL = json.loads((Path(__file__).parent.parent / "authoring" / "fixtures" / "spell.json").read_text("utf-8"))
KEY = DndKey("k1")
NOW = at(2026, 11, 30, 12, 0)


class World:
    def __init__(self, *, configured: bool = True) -> None:
        self.clock = FixedClock(NOW)
        self.deps = fake_deps(self.clock)
        self.jwks = FakeJwks(KEY)
        if configured:
            self.deps.dnd_verifier = DndJwtVerifier(JWKS_URL, http=self.jwks, clock=self.clock)
        self.app = create_app(make_settings(), deps=self.deps)
        self.alice = self.client("sub-alice", "Аліса")
        self.bob = self.client("sub-bob", "Богдан")
        self.dnd = TestClient(self.app, base_url=BASE)

    def client(self, sub: str, name: str) -> TestClient:
        token = self.app.state.auth.sign_in(IdProfile(sub, name, None, f"sid-{sub}"), "id-token")
        client = TestClient(self.app, base_url=BASE)
        client.cookies.set("homebrew_session", token)
        return client

    def published(self, author: TestClient | None = None, name: str | None = None, **sharing) -> str:
        author = author or self.alice
        draft = {**SPELL, "name_uk": name or SPELL["name_uk"]}
        entry_id = author.post("/api/v1/entries", json={"category": "spell", "draft": draft}).json()["id"]
        assert author.post(f"/api/v1/entries/{entry_id}/publish").status_code == 200
        if sharing:
            assert author.put(f"/api/v1/entries/{entry_id}/sharing", json=sharing).status_code == 200
        return entry_id

    def republish(self, entry_id: str, name: str, author: TestClient | None = None) -> None:
        author = author or self.alice
        rev = author.get(f"/api/v1/entries/{entry_id}/draft").json()["draft_rev"]
        draft = {**SPELL, "name_uk": name}
        assert author.put(f"/api/v1/entries/{entry_id}/draft", json={"draft": draft, "draft_rev": rev}).is_success
        assert author.post(f"/api/v1/entries/{entry_id}/publish").json()["changed"] is True

    def token(self, **claims) -> str:
        return KEY.sign(self.clock.current, **claims)

    def library(self, token: str | None = None, **headers: str):
        auth = {"Authorization": f"Bearer {token or self.token()}"}
        return self.dnd.get("/api/v1/library", headers={**auth, **headers})

    def latest(self, ids: list[str], sub: str = "sub-bob"):
        query = ",".join(ids)
        return self.dnd.get(
            f"/api/v1/versions/latest?ids={query}", headers={"Authorization": f"Bearer {self.token(sub=sub)}"}
        )


def assert_unauthorized(response) -> None:
    assert response.status_code == 401
    assert response.headers["content-type"].startswith(PROBLEM)
    body = response.json()
    assert body["code"] == "unauthorized"
    assert body["title"] == "Запит не авторизовано"
    assert response.headers["www-authenticate"] == "Bearer"
    assert "entries" not in body


# --- the library ---------------------------------------------------------------------


def test_valid_token_returns_library() -> None:
    w = World()
    saved = w.published(name="Ланцюг Аліси")
    w.published(name="Приватне Аліси", visibility="private", show_author=True)  # not Bob's
    own = w.published(w.bob, name="Закляття Богдана", visibility="private", show_author=True)
    assert w.bob.post(f"/api/v1/library/{saved}").status_code == 204

    response = w.library()

    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-cache"
    entries = {entry["id"]: entry for entry in response.json()["entries"]}
    assert set(entries) == {saved, own}
    entry = entries[saved]
    assert set(entry) == {"id", "category", "version", "compendium", "mechanics"}
    assert entry["category"] == "spell"
    assert entry["version"] == 1
    assert entry["mechanics"] is None
    version = w.alice.get(f"/api/v1/entries/{saved}/versions/1").json()
    assert entry["compendium"] == version["compendium"]
    assert entry["compendium"]["license"] == "homebrew"
    assert entry["compendium"]["name_uk"] == "Ланцюг Аліси"

    pairs = sorted(f"{entry_id}@1" for entry_id in (saved, own))
    expected = hashlib.sha256("\n".join(pairs).encode()).hexdigest()
    assert response.headers["etag"] == f'"{expected}"'


def test_unknown_sub_empty_library() -> None:
    w = World()
    w.published()

    response = w.library(w.token(sub="sub-never-seen"))

    assert response.status_code == 200
    assert response.json() == {"entries": []}


def test_latest_version_is_given() -> None:
    w = World()
    entry_id = w.published(w.bob)
    w.republish(entry_id, "Друга версія", author=w.bob)

    [entry] = w.library().json()["entries"]

    assert entry["version"] == 2
    assert entry["compendium"]["name_uk"] == "Друга версія"


def test_unavailable_left_out() -> None:
    w = World()
    turned_private = w.published(name="Стане приватним")
    archived = w.published(name="Буде видалено")
    still_shared = w.published(name="Лишиться")
    for entry_id in (turned_private, archived, still_shared):
        assert w.bob.post(f"/api/v1/library/{entry_id}").status_code == 204
    assert w.alice.put(
        f"/api/v1/entries/{turned_private}/sharing", json={"visibility": "private", "show_author": True}
    ).is_success
    assert w.alice.delete(f"/api/v1/entries/{archived}").status_code == 204

    ids = [entry["id"] for entry in w.library().json()["entries"]]

    assert ids == [still_shared]
    # In homebrew itself Bob still sees them, greyed out.
    mine = {item["id"]: item["available"] for item in w.bob.get("/api/v1/library/me").json()["items"]}
    assert mine == {turned_private: False, archived: False, still_shared: True}


def test_etag_304() -> None:
    w = World()
    entry_id = w.published(w.bob)
    first = w.library()
    etag = first.headers["etag"]

    again = w.library(**{"If-None-Match": etag})
    assert again.status_code == 304
    assert again.content == b""
    assert again.headers["etag"] == etag
    assert again.headers["cache-control"] == "private, no-cache"

    assert w.library(**{"If-None-Match": f'"other", W/{etag}'}).status_code == 304
    assert w.library(**{"If-None-Match": '"other"'}).status_code == 200

    w.republish(entry_id, "Нова назва", author=w.bob)
    changed = w.library(**{"If-None-Match": etag})
    assert changed.status_code == 200
    assert changed.headers["etag"] != etag


def test_etag_is_per_content_not_per_order() -> None:
    w = World()
    a = w.published(w.bob, name="А")
    b = w.published(w.bob, name="Б")

    pairs = sorted([f"{a}@1", f"{b}@1"])
    assert w.library().headers["etag"] == f'"{hashlib.sha256(chr(10).join(pairs).encode()).hexdigest()}"'


# --- tokens --------------------------------------------------------------------------


def test_expired_401() -> None:
    w = World()
    iat = int(NOW.timestamp()) - 200

    assert_unauthorized(w.library(w.token(iat=iat, exp=iat + 60)))


def test_wrong_aud_401() -> None:
    w = World()

    assert_unauthorized(w.library(w.token(aud="https://dnd.voronin.app")))


def test_wrong_iss_401() -> None:
    w = World()

    assert_unauthorized(w.library(w.token(iss="https://id.voronin.app")))


def test_lifetime_over_60s_401() -> None:
    w = World()
    iat = int(NOW.timestamp())

    assert_unauthorized(w.library(w.token(iat=iat, exp=iat + 61)))


def test_missing_scope_401() -> None:
    w = World()

    assert_unauthorized(w.library(w.token(scope="openid profile")))


def test_alg_none_401() -> None:
    w = World()

    assert_unauthorized(w.library(unsigned(NOW, "k1")))


def test_hs256_with_public_key_401() -> None:
    w = World()

    assert_unauthorized(w.library(hs256_with(KEY.public_pem(), NOW, "k1")))


def test_no_bearer_401_even_with_a_session_cookie() -> None:
    w = World()
    w.published(w.bob)

    assert_unauthorized(w.bob.get("/api/v1/library"))
    assert_unauthorized(w.dnd.get("/api/v1/library"))
    assert_unauthorized(w.dnd.get("/api/v1/library", headers={"Authorization": f"Basic {w.token()}"}))
    assert_unauthorized(w.dnd.get("/api/v1/library", headers={"Authorization": "Bearer "}))
    assert_unauthorized(w.dnd.get("/api/v1/versions/latest?ids=", headers={"Authorization": "Bearer x.y.z"}))


def test_bearer_scheme_is_case_insensitive() -> None:
    w = World()

    response = w.dnd.get("/api/v1/library", headers={"Authorization": f"bearer {w.token()}"})

    assert response.status_code == 200


def test_unknown_kid_refetch_once() -> None:
    w = World()
    assert w.library().status_code == 200  # keys fetched
    rotated = DndKey("k2")
    w.jwks.serve(KEY, rotated)
    w.clock.current = NOW + timedelta(minutes=5)

    assert w.library(rotated.sign(w.clock.current)).status_code == 200  # unknown kid: refetched once
    assert_unauthorized(w.library(rotated.sign(w.clock.current, kid="k3")))  # within the minute: no refetch
    assert w.library(rotated.sign(w.clock.current)).status_code == 200
    assert len(w.jwks.calls) == 2


def test_jwks_down_503() -> None:
    w = World()
    w.jwks.down = True

    response = w.library()

    assert response.status_code == 503
    assert response.headers["content-type"].startswith(PROBLEM)
    assert response.json()["code"] == "unavailable"
    assert response.headers["cache-control"] == "no-store"


def test_not_configured_503() -> None:
    w = World(configured=False)

    response = w.library()

    assert response.status_code == 503
    assert response.json()["code"] == "unavailable"
    assert w.latest([]).status_code == 503


# --- latest versions -----------------------------------------------------------------


def test_latest_versions_own_and_link_only() -> None:
    w = World()
    link = w.published()
    private_of_alice = w.published(visibility="private", show_author=True)
    own_private = w.published(w.bob, visibility="private", show_author=True)
    w.republish(link, "Друга версія")
    unknown = "hb-aaaaaaaaaa"

    response = w.latest([link, private_of_alice, own_private, unknown, "not-an-id", "HB-AAAAAAAAAA", link])

    assert response.status_code == 200
    assert response.json() == {link: 2, own_private: 1}
    assert response.headers["cache-control"] == "no-store"


def test_latest_versions_never_published_left_out() -> None:
    w = World()
    created = w.bob.post("/api/v1/entries", json={"category": "spell", "draft": SPELL}).json()["id"]

    assert w.latest([created]).json() == {}


def test_latest_versions_empty() -> None:
    w = World()

    assert w.latest([]).json() == {}


def test_latest_versions_over_200_is_422() -> None:
    w = World()
    ids = [f"hb-{i:010d}" for i in range(201)]

    response = w.latest(ids)

    assert response.status_code == 422
    assert response.headers["content-type"].startswith(PROBLEM)
    body = response.json()
    assert body["code"] == "invalid"
    assert body["problems"][0]["path"] == "ids"
    assert w.latest(ids[:200]).status_code == 200


def test_latest_versions_needs_a_token() -> None:
    w = World()
    entry_id = w.published()

    assert_unauthorized(w.alice.get(f"/api/v1/versions/latest?ids={entry_id}"))
    assert_unauthorized(
        w.dnd.get(
            f"/api/v1/versions/latest?ids={entry_id}",
            headers={"Authorization": f"Bearer {w.token(scope='library:write')}"},
        )
    )
