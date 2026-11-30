"""The library HTTP API on fakes."""

import json
from pathlib import Path

from authoring.fakes import FixedClock, at
from fastapi.testclient import TestClient
from identity.identity_fakes import fake_deps, make_settings

from homebrew.identity.domain.user import IdProfile
from homebrew.main import create_app

BASE = "https://testserver"
PROBLEM = "application/problem+json"
SPELL = json.loads((Path(__file__).parent.parent / "authoring" / "fixtures" / "spell.json").read_text("utf-8"))


class World:
    def __init__(self) -> None:
        self.deps = fake_deps(FixedClock(at(2026, 11, 30)))
        self.app = create_app(make_settings(), deps=self.deps)
        self.alice = self.client("sub-alice", "Аліса")
        self.bob = self.client("sub-bob", "Богдан")
        self.anon = TestClient(self.app, base_url=BASE)

    def client(self, sub: str, name: str) -> TestClient:
        token = self.app.state.auth.sign_in(IdProfile(sub, name, None, f"sid-{sub}"), "id-token")
        client = TestClient(self.app, base_url=BASE)
        client.cookies.set("homebrew_session", token)
        return client

    def published(self, **sharing) -> str:
        created = self.alice.post("/api/v1/entries", json={"category": "spell", "draft": SPELL})
        entry_id = created.json()["id"]
        assert self.alice.post(f"/api/v1/entries/{entry_id}/publish").status_code == 200
        if sharing:
            assert self.alice.put(f"/api/v1/entries/{entry_id}/sharing", json=sharing).status_code == 200
        return entry_id


def test_save_list_unsave() -> None:
    w = World()
    entry_id = w.published()

    assert w.bob.post(f"/api/v1/library/{entry_id}").status_code == 204
    items = w.bob.get("/api/v1/library/me").json()["items"]
    assert items == [
        {
            "id": entry_id,
            "category": "spell",
            "name_uk": SPELL["name_uk"],
            "author_name": "Аліса",
            "latest_version": 1,
            "origin": "saved",
            "available": True,
        }
    ]
    assert w.alice.get("/api/v1/library/me").json()["items"][0]["origin"] == "created"

    assert w.bob.delete(f"/api/v1/library/{entry_id}").status_code == 204
    assert w.bob.get("/api/v1/library/me").json() == {"items": []}


def test_private_is_not_found() -> None:
    w = World()
    entry_id = w.published(visibility="private", show_author=True)

    response = w.bob.post(f"/api/v1/library/{entry_id}")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith(PROBLEM)
    assert response.json()["code"] == "not_found"


def test_author_hidden_when_not_shown() -> None:
    w = World()
    entry_id = w.published(visibility="link", show_author=False)
    w.bob.post(f"/api/v1/library/{entry_id}")

    assert w.bob.get("/api/v1/library/me").json()["items"][0]["author_name"] is None


def test_needs_a_session() -> None:
    w = World()
    for response in (
        w.anon.get("/api/v1/library/me"),
        w.anon.post("/api/v1/library/hb-aaaaaaaaaa"),
        w.anon.delete("/api/v1/library/hb-aaaaaaaaaa"),
    ):
        assert response.status_code == 401
        assert response.json()["code"] == "unauthorized"


def test_cross_site_write_is_refused() -> None:
    w = World()
    entry_id = w.published()

    response = w.bob.post(f"/api/v1/library/{entry_id}", headers={"Sec-Fetch-Site": "cross-site"})

    assert response.status_code == 403
    assert response.json()["code"] == "cross_site"


def test_sign_in_with_merged_account_moves_saves() -> None:
    w = World()
    entry_id = w.published()
    w.bob.post(f"/api/v1/library/{entry_id}")
    w.client("sub-carol", "Карл").post(f"/api/v1/library/{entry_id}")  # both had the same save

    w.app.state.auth.sign_in(IdProfile("sub-carol", "Карл", None, "sid-2", ("sub-bob",)), "id-token")

    assert w.deps.library.saved("sub-carol") == [entry_id]
    assert w.deps.library.saved("sub-bob") == []
