"""Publishing stores the card; the card route reuses the version route's visibility and caching."""

import io
import json
import logging
from pathlib import Path

import pytest
from authoring.fakes import FixedClock, at
from fastapi.testclient import TestClient
from identity.identity_fakes import fake_deps, make_settings
from PIL import Image

from homebrew.cards.domain.facts import facts
from homebrew.identity.domain.user import IdProfile
from homebrew.main import Deps, create_app

BASE = "https://testserver"
FIXTURES = Path(__file__).parent.parent / "authoring" / "fixtures"
SHARED = "public, max-age=3600"


def draft_of(category: str = "spell") -> dict:
    return json.loads((FIXTURES / f"{category}.json").read_text(encoding="utf-8"))


class World:
    def __init__(self, deps: Deps | None = None) -> None:
        self.clock = FixedClock(at(2026, 11, 30))
        self.deps: Deps = deps or fake_deps(self.clock)
        self.app = create_app(make_settings(), deps=self.deps)
        self.alice = self.client("sub-alice", "Аліса")
        self.bob = self.client("sub-bob", "Богдан")
        self.anon = TestClient(self.app, base_url=BASE)

    def client(self, sub: str, name: str) -> TestClient:
        token = self.app.state.auth.sign_in(IdProfile(sub, name, None, f"sid-{sub}"), "id-token")
        client = TestClient(self.app, base_url=BASE)
        client.cookies.set("homebrew_session", token)
        return client

    def published(self, category: str = "spell") -> str:
        response = self.alice.post("/api/v1/entries", json={"category": category, "draft": draft_of(category)})
        assert response.status_code == 201, response.text
        entry_id = response.json()["id"]
        assert self.alice.post(f"/api/v1/entries/{entry_id}/publish").status_code == 200
        return entry_id

    def share(self, entry_id: str, visibility: str, show_author: bool = True) -> None:
        body = {"visibility": visibility, "show_author": show_author}
        assert self.alice.put(f"/api/v1/entries/{entry_id}/sharing", json=body).status_code == 200


@pytest.fixture
def w() -> World:
    return World()


def card_url(entry_id: str, n: int = 1) -> str:
    return f"/api/v1/entries/{entry_id}/versions/{n}/card.png"


def test_publish_stores_png(w: World) -> None:
    entry_id = w.published()

    stored = w.deps.cards.png(entry_id, 1)

    assert stored is not None
    assert Image.open(io.BytesIO(stored)).size == (750, 1050)


def test_failing_render_does_not_fail_publish(caplog: pytest.LogCaptureFixture) -> None:
    class Broken:
        def render(self, card) -> bytes:
            raise RuntimeError("boom")

    deps = fake_deps(FixedClock(at(2026, 11, 30)))
    deps.card_renderer = Broken()
    w = World(deps)

    with caplog.at_level(logging.ERROR):
        entry_id = w.published()  # asserts the publish answered 200

    assert w.deps.cards.png(entry_id, 1) is None
    assert "boom" in caplog.text


def test_card_route_cached_for_an_hour_not_immutable(w: World) -> None:
    entry_id = w.published()

    response = w.anon.get(card_url(entry_id))

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.headers["cache-control"] == SHARED
    assert Image.open(io.BytesIO(response.content)).size == (750, 1050)


def test_private_card_is_for_its_author_only(w: World) -> None:
    entry_id = w.published()
    w.share(entry_id, "private")

    own = w.alice.get(card_url(entry_id))
    assert own.status_code == 200
    assert own.headers["cache-control"] == "private, no-store"
    for other in (w.bob, w.anon):
        response = other.get(card_url(entry_id))
        assert response.status_code == 404
        assert response.headers["content-type"].startswith("application/problem+json")
        assert response.json()["code"] == "not_found"


def test_unknown_or_unpublished_version_is_404_problem(w: World) -> None:
    entry_id = w.published()

    for url in (card_url(entry_id, 2), card_url(entry_id, 0), card_url("hb-zzzzzzzzzz"), card_url(entry_id, 10**12)):
        response = w.anon.get(url)
        assert response.status_code == 404, url
        assert response.json()["code"] == "not_found"


def test_card_is_rendered_lazily_once_when_missing(w: World) -> None:
    entry_id = w.published()
    w.deps.cards.pngs.clear()
    saves = w.deps.cards.saves

    first = w.anon.get(card_url(entry_id))
    second = w.anon.get(card_url(entry_id))

    assert first.status_code == 200
    assert first.content == second.content
    assert w.deps.cards.saves == saves + 1


def test_show_author_false_card_has_no_author_and_change_drops_the_stored_card(w: World) -> None:
    entry_id = w.published()
    with_author = w.anon.get(card_url(entry_id)).content

    w.share(entry_id, "link", show_author=False)
    assert w.deps.cards.png(entry_id, 1) is None  # the stored card named the author

    assert w.anon.get(card_url(entry_id)).content != with_author


def test_a_species_card_names_its_languages_by_dnds_labels() -> None:
    drawn = []

    class Capturing:
        def render(self, card) -> bytes:
            drawn.append(card)
            return b"png"

    deps = fake_deps(FixedClock(at(2026, 11, 30)))
    deps.card_renderer = Capturing()
    w = World(deps)

    w.published("species")  # the fixture: `common` and one standard language of the player's choice

    values = {fact.label: fact.value for fact in facts(drawn[-1])}
    assert values["Мови"] == "Спільна, 1 на вибір"
