"""The catalog wired in `create_app`: authoring's real events feed the store through the authoring adapter."""

import json
from pathlib import Path

from authoring.fakes import FixedClock, at
from fastapi.testclient import TestClient
from identity.identity_fakes import fake_deps, make_settings

from homebrew.catalog.domain.catalog import CatalogQuery
from homebrew.catalog.infrastructure.memory import InMemoryCatalogStore
from homebrew.identity.domain.user import IdProfile
from homebrew.main import create_app

SPELL = json.loads((Path(__file__).parents[1] / "authoring" / "fixtures" / "spell.json").read_text("utf-8"))


def test_events_from_authoring_reach_the_catalog() -> None:
    deps = fake_deps(FixedClock(at(2026, 11, 30)))
    deps.catalog_store = InMemoryCatalogStore()
    app = create_app(make_settings(), deps=deps)
    token = app.state.auth.sign_in(IdProfile("sub-alice", "Аліса", None, "sid"), "id-token")
    client = TestClient(app, base_url="https://testserver")
    client.cookies.set("homebrew_session", token)

    entry_id = client.post("/api/v1/entries", json={"category": "spell", "draft": SPELL}).json()["id"]
    client.post(f"/api/v1/entries/{entry_id}/publish")
    assert deps.catalog_store.search(CatalogQuery(), 24).total == 0  # link: not in the catalog

    client.put(f"/api/v1/entries/{entry_id}/sharing", json={"visibility": "public", "show_author": True})
    [row] = deps.catalog_store.search(CatalogQuery(), 24).items
    assert (row.entry_id, row.category, row.author_sub, row.latest_version) == (entry_id, "spell", "sub-alice", 1)

    client.put(f"/api/v1/entries/{entry_id}/sharing", json={"visibility": "private", "show_author": True})
    assert deps.catalog_store.is_empty()

    client.put(f"/api/v1/entries/{entry_id}/sharing", json={"visibility": "public", "show_author": True})
    assert deps.catalog_store.search(CatalogQuery(), 24).total == 1
    client.delete(f"/api/v1/entries/{entry_id}")  # archive
    assert deps.catalog_store.is_empty()


def test_catalog_is_off_without_a_store() -> None:
    app = create_app(make_settings(), deps=fake_deps())
    assert app.state.catalog is None
