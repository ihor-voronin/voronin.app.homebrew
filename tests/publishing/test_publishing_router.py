"""The API for dnd-sheet (`/api/v1/library`, `/api/v1/versions/latest`) on fakes, with real Ed25519 tokens."""

import hashlib
import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from authoring.fakes import FixedClock, at
from dnd_keys import DROP, JWKS_URL, DndKey, FakeJwks, LocalJwks, follows, foreign_alg, hs256_with, unsigned
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from identity.identity_fakes import fake_deps, make_settings

from homebrew.authoring.application.service import VERSIONS_PER_QUERY
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import EntrySource
from homebrew.identity.domain.user import IdProfile
from homebrew.main import create_app
from homebrew.publishing.infrastructure.dnd_jwt import MAX_BYTES, DndJwtVerifier, UrllibJwksFetcher

BASE = "https://testserver"
PROBLEM = "application/problem+json"
SPELL = json.loads((Path(__file__).parent.parent / "authoring" / "fixtures" / "spell.json").read_text("utf-8"))
KEY = DndKey("k1")
NOW = at(2026, 11, 30, 12, 0)


class World:
    def __init__(self, *, configured: bool = True, fetcher: object | None = None, jwks_url: str = JWKS_URL) -> None:
        self.clock = FixedClock(NOW)
        self.deps = fake_deps(self.clock)
        self.jwks = FakeJwks(KEY)
        if configured:
            self.deps.dnd_verifier = DndJwtVerifier(
                jwks_url,
                http=fetcher or self.jwks,
                clock=self.clock,
                monotonic=follows(self.clock),
            )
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


def test_public_entry_is_in_the_library_of_its_saver() -> None:
    w = World()
    entry_id = w.published(visibility="public", show_author=True)
    assert w.bob.post(f"/api/v1/library/{entry_id}").status_code == 204

    entries = w.library(w.token(sub="sub-bob")).json()["entries"]

    assert [entry["id"] for entry in entries] == [entry_id]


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


@pytest.mark.parametrize("alg", ["RS256", "ES256"])
def test_other_asymmetric_alg_401_without_fetching(alg: str) -> None:
    w = World()

    assert_unauthorized(w.library(foreign_alg(alg, NOW, "k1")))
    assert w.jwks.calls == []


def test_huge_times_401_not_500() -> None:
    w = World()

    assert_unauthorized(w.library(w.token(exp=10**400)))
    assert_unauthorized(w.library(w.token(iat=10**400, exp=10**400 + 30)))


def test_every_401_is_the_same_answer() -> None:
    """Which check failed is never told: the whole problem body is the same, `instance` aside."""
    w = World()
    t = int(NOW.timestamp())
    bad_tokens = [
        w.token(iat=t - 200, exp=t - 140),
        w.token(aud="https://dnd.voronin.app"),
        w.token(iss="https://evil.example"),
        w.token(exp=t + 61),
        w.token(scope="openid"),
        w.token(sub=""),
        w.token(kid="unknown-kid"),
        w.token(exp=10**400),
        KEY.sign(NOW, kid=DROP),
        unsigned(NOW, "k1"),
        hs256_with(KEY.public_pem(), NOW, "k1"),
        foreign_alg("ES256", NOW, "k1"),
        DndKey("k1").sign(NOW),
        "garbage",
    ]
    answers = [w.library(token) for token in bad_tokens]
    answers += [
        w.dnd.get("/api/v1/library"),
        w.dnd.get("/api/v1/library", headers={"Authorization": "Basic abc"}),
        w.dnd.get("/api/v1/versions/latest?ids=", headers={"Authorization": "Bearer x.y.z"}),
    ]

    for response in answers:
        assert_unauthorized(response)
    bodies = [{key: value for key, value in r.json().items() if key != "instance"} for r in answers]
    assert all(body == bodies[0] for body in bodies)
    headers = [{name: r.headers[name] for name in ("www-authenticate", "cache-control")} for r in answers]
    assert all(header == headers[0] for header in headers)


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


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(b'{"keys": []}' + b" " * MAX_BYTES, id="over-64KB"),
        pytest.param(b'[{"keys": []}]', id="not-an-object"),
    ],
)
def test_bad_jwks_from_the_network_503(body: bytes) -> None:
    with LocalJwks(body) as server:
        w = World(fetcher=UrllibJwksFetcher(timeout=2.0), jwks_url=server.url)

        response = w.library()

    assert response.status_code == 503
    assert response.json()["code"] == "unavailable"


def test_failed_refetch_then_unknown_kid_503_not_401() -> None:
    w = World()
    assert w.library().status_code == 200
    w.jwks.down = True
    w.clock.current = NOW + timedelta(minutes=5)

    assert w.library(w.token(kid="k2")).status_code == 503
    w.clock.current += timedelta(seconds=10)
    assert w.library(w.token(kid="k3")).status_code == 503  # throttled, still unavailable
    assert w.library().status_code == 200  # the known key keeps working
    assert len(w.jwks.calls) == 2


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
    assert w.latest([",", " "]).json() == {}
    missing = w.dnd.get("/api/v1/versions/latest", headers={"Authorization": f"Bearer {w.token()}"})
    assert (missing.status_code, missing.json()) == (200, {})


def test_own_archived_entries_left_out_of_library() -> None:
    w = World()
    kept = w.published(w.bob, name="Лишиться")
    gone = w.published(w.bob, name="Видалю")
    assert w.bob.delete(f"/api/v1/entries/{gone}").status_code == 204

    assert [entry["id"] for entry in w.library().json()["entries"]] == [kept]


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


# --- the library streamed (N1) -------------------------------------------------------


def test_library_body_is_what_json_response_renders() -> None:
    w = World()
    count = VERSIONS_PER_QUERY * 2 + 3  # several batches of version bodies
    own = [w.published(w.bob, name=f"Закляття «{n}» ✓") for n in range(count)]
    w.republish(own[0], "Друга версія", author=w.bob)

    response = w.library()

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    entries = response.json()["entries"]
    assert [entry["id"] for entry in entries] == sorted(own)  # the library's order (created at one moment: by id)
    # Byte for byte what the whole list through `JSONResponse` gave before it was streamed.
    assert response.content == JSONResponse({"entries": entries}).body


def test_empty_library_body() -> None:
    w = World()

    response = w.library()

    assert response.content == b'{"entries":[]}'
    assert response.headers["content-type"] == "application/json"


def test_a_failure_mid_stream_is_reported_and_never_a_valid_short_list(monkeypatch) -> None:
    w = World()
    for n in range(VERSIONS_PER_QUERY + 1):
        w.published(w.bob, name=f"Закляття {n}")
    store = w.deps.entries
    real = store.versions_of
    calls: list[int] = []

    def fails_the_second_time(wanted):
        calls.append(len(wanted))
        if len(calls) == 2:
            raise RuntimeError("the database went away")
        return real(wanted)

    monkeypatch.setattr(store, "versions_of", fails_the_second_time)
    reported: list[BaseException] = []
    monkeypatch.setattr("homebrew.publishing.api.router.report_unhandled", reported.append)
    client = TestClient(w.app, base_url=BASE, raise_server_exceptions=False)

    response = client.get("/api/v1/library", headers={"Authorization": f"Bearer {w.token()}"})

    # The status line went out with the first chunk; the body stops without its end, so it never parses as a
    # (shorter) library. Over a real connection the server drops it without the last chunk: an incomplete read.
    assert response.content.startswith(b'{"entries":[{')
    with pytest.raises(json.JSONDecodeError):
        json.loads(response.content)
    assert [type(error) for error in reported] == [RuntimeError]


# --- the credit of open materials ----------------------------------------------------


OPEN_SOURCE = EntrySource(
    source_key="spells/deepm/a",
    document_key="deepm",
    document_title="Deep Magic for 5th Edition",
    publisher="Kobold Press",
    authors="Dan Dillon, Chris Harris",
    game_system="5e-2014",
    license="OGL-1.0a",
    url="https://open5e.com/spells/deepm_a",
)
CREDIT = {
    "document_key": "deepm",
    "document_title": "Deep Magic for 5th Edition",
    "document_short": "Deep Magic",
    "publisher": "Kobold Press",
    "authors": "Dan Dillon, Chris Harris",
    "game_system": "5e-2014",
    "license": "OGL-1.0a",
    "url": "https://open5e.com/spells/deepm_a",
}


def imported(w: World, source: EntrySource = OPEN_SOURCE) -> str:
    return w.app.state.authoring.import_entry(source, "spell", Draft.from_json(SPELL)).entry_id


def test_the_library_credits_open_materials_and_forks_of_them_only() -> None:
    w = World()
    material = imported(w)
    assert w.bob.post(f"/api/v1/library/{material}").status_code == 204
    fork = w.bob.post(f"/api/v1/entries/{material}/fork").json()["id"]
    assert w.bob.post(f"/api/v1/entries/{fork}/publish").status_code == 200
    own = w.published(w.bob, name="Своє")

    entries = {entry["id"]: entry for entry in w.library().json()["entries"]}

    assert entries[material]["source"] == CREDIT
    assert "based_on" not in entries[material]
    assert entries[fork]["based_on"] == CREDIT
    assert "source" not in entries[fork]
    assert set(entries[own]) == {"id", "category", "version", "compendium", "mechanics"}  # byte for byte as before


def test_the_etag_changes_with_a_credit_and_stays_without_one() -> None:
    w = World()
    own = w.published(w.bob)
    plain = w.library().headers["etag"]
    assert plain == f'"{hashlib.sha256(f"{own}@1".encode()).hexdigest()}"'  # no credit: the tag as it always was

    material = imported(w)
    assert w.bob.post(f"/api/v1/library/{material}").status_code == 204
    with_material = w.library().headers["etag"]
    # A provenance correction, no new version: dnd-sheet must not keep the old credit from its cache.
    imported(w, replace(OPEN_SOURCE, document_title="Deep Magic"))
    corrected = w.library(**{"If-None-Match": with_material})

    assert corrected.status_code == 200
    assert corrected.headers["etag"] != with_material
    material_entry = next(entry for entry in corrected.json()["entries"] if entry["id"] == material)
    assert material_entry["source"]["document_title"] == "Deep Magic"
    assert material_entry["version"] == 1
