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


def test_library_saves_reach_the_catalog_count_and_the_description_is_searchable() -> None:
    deps = fake_deps(FixedClock(at(2026, 11, 30)))
    library = deps.library
    deps.catalog_store = InMemoryCatalogStore(
        lambda entry_id: {sub for sub, saved in library.rows if saved == entry_id}  # type: ignore[attr-defined]
    )
    app = create_app(make_settings(), deps=deps)
    alice = TestClient(app, base_url="https://testserver")
    alice.cookies.set("homebrew_session", app.state.auth.sign_in(IdProfile("sub-alice", "Аліса", None, "s1"), "t"))
    bob = TestClient(app, base_url="https://testserver")
    bob.cookies.set("homebrew_session", app.state.auth.sign_in(IdProfile("sub-bob", "Боб", None, "s2"), "t"))
    entry_id = alice.post("/api/v1/entries", json={"category": "spell", "draft": SPELL}).json()["id"]
    alice.post(f"/api/v1/entries/{entry_id}/publish")
    alice.put(f"/api/v1/entries/{entry_id}/sharing", json={"visibility": "public", "show_author": True})

    def count() -> int:
        [row] = deps.catalog_store.search(CatalogQuery(), 24).items
        return row.library_count

    assert bob.post(f"/api/v1/library/{entry_id}").status_code == 204
    assert count() == 1
    assert alice.post(f"/api/v1/library/{entry_id}").status_code == 204  # one's own: a no-op, never counted
    assert count() == 1
    assert bob.delete(f"/api/v1/library/{entry_id}").status_code == 204
    assert count() == 0

    word = SPELL["text_uk"].split()[-1].strip(".")
    assert deps.catalog_store.search(CatalogQuery(q=word), 24).total == 0
    assert deps.catalog_store.search(CatalogQuery(q=word, in_text=True), 24).total == 1


ITEM = json.loads((Path(__file__).parents[1] / "authoring" / "fixtures" / "item.json").read_text("utf-8"))


def test_a_published_item_is_filtered_by_what_it_gives() -> None:
    """Authoring's real record, read through the adapter's `record_effects`: the facets, the chips, the filters."""
    deps = fake_deps(FixedClock(at(2026, 11, 30)))
    deps.catalog_store = InMemoryCatalogStore()
    app = create_app(make_settings(), deps=deps)
    client = TestClient(app, base_url="https://testserver")
    client.cookies.set("homebrew_session", app.state.auth.sign_in(IdProfile("sub-alice", "Аліса", None, "s"), "t"))
    goggles = {
        "format": 1,
        "grants": [{"id": "dark", "type": "sense", "sense": "darkvision", "range": 60}],
        "coverage": "full",
    }
    draft = ITEM | {"data": ITEM["data"] | {"effects": goggles}}
    entry_id = client.post("/api/v1/entries", json={"category": "item", "draft": draft}).json()["id"]
    assert client.post(f"/api/v1/entries/{entry_id}/publish").status_code == 200
    client.put(f"/api/v1/entries/{entry_id}/sharing", json={"visibility": "public", "show_author": True})

    [item] = client.get("/api/v1/catalog", params={"kind": "item", "effect": "sense", "attunement": "0"}).json()[
        "items"
    ]

    assert item["id"] == entry_id
    assert item["gives"]["coverage"] == "full"
    assert item["gives"]["grants"] == [{"type": "sense", "sense": "darkvision", "range": 60}]
    assert client.get("/api/v1/catalog", params={"tag": "senses"}).json()["total"] == 1
    assert client.get("/api/v1/catalog", params={"coverage": "none"}).json()["total"] == 0


def test_a_published_spell_is_found_by_its_kind_facets() -> None:
    """Authoring's picks (`PublicEntry.facets`) made into the catalog's facets by the adapter (`kind_facets`)."""
    deps = fake_deps(FixedClock(at(2026, 11, 30)))
    deps.catalog_store = InMemoryCatalogStore()
    app = create_app(make_settings(), deps=deps)
    client = TestClient(app, base_url="https://testserver")
    client.cookies.set("homebrew_session", app.state.auth.sign_in(IdProfile("sub-alice", "Аліса", None, "s"), "t"))
    draft = SPELL | {"data": SPELL["data"] | {"school": "Evocation", "classes": ["sorcerer", "wizard"]}}
    entry_id = client.post("/api/v1/entries", json={"category": "spell", "draft": draft}).json()["id"]
    client.post(f"/api/v1/entries/{entry_id}/publish")
    client.put(f"/api/v1/entries/{entry_id}/sharing", json={"visibility": "public", "show_author": True})

    [row] = deps.catalog_store.search(CatalogQuery(kind="spell", classes="wizard", ritual=False), 24).items

    assert row.entry_id == entry_id
    assert {key: row.facets[key] for key in ("school", "classes", "ritual", "concentration")} == {
        "school": "evocation",
        "classes": ["sorcerer", "wizard"],
        "ritual": False,
        "concentration": False,
    }
    assert deps.catalog_store.search(CatalogQuery(source="players", system="5e-2014"), 24).total == 1
    assert deps.catalog_store.search(CatalogQuery(source="open"), 24).total == 0


def fixture(category: str) -> dict:
    return json.loads((Path(__file__).parents[1] / "authoring" / "fixtures" / f"{category}.json").read_text("utf-8"))


def test_published_entries_are_found_by_their_derived_facets() -> None:
    """Plan 2026-12-02-catalog-facets, Task 2: a spell's casting time (picked in SQL, `kind_facets`), a background's
    skills, a feat's abilities and a species' darkvision (read whole, `effect_facets`, with the mechanics record's
    keys from the slice)."""
    deps = fake_deps(FixedClock(at(2026, 11, 30)))
    deps.catalog_store = InMemoryCatalogStore()
    app = create_app(make_settings(), deps=deps)
    client = TestClient(app, base_url="https://testserver")
    client.cookies.set("homebrew_session", app.state.auth.sign_in(IdProfile("sub-alice", "Аліса", None, "s"), "t"))
    feat = fixture("feat")
    ability = {"id": "ability-1", "type": "ability", "choose": {"count": 1, "from": ["dex", "wis"]}, "mode": "bonus"}
    feat["data"] = feat["data"] | {"effects": {"format": 1, "grants": [ability | {"value": 1}], "coverage": "full"}}
    spell = SPELL | {"data": SPELL["data"] | {"casting_time": "1 бонусна дія"}}
    drafts = {"spell": spell, "background": fixture("background"), "feat": feat, "species": fixture("species")}
    for category, draft in drafts.items():
        created = client.post("/api/v1/entries", json={"category": category, "draft": draft})
        assert created.status_code == 201, created.json()
        entry_id = created.json()["id"]
        assert client.post(f"/api/v1/entries/{entry_id}/publish").status_code == 200
        shared = client.put(f"/api/v1/entries/{entry_id}/sharing", json={"visibility": "public", "show_author": True})
        assert shared.status_code == 200, shared.json()

    def found(**query: object) -> list[str]:
        return [row.category for row in deps.catalog_store.search(CatalogQuery(**query), 24).items]

    assert found(kind="spell", cast="bonus") == ["spell"]
    assert found(kind="spell", cast="action") == []
    assert found(kind="background", skill="stealth") == ["background"]  # the fixture's mechanics: stealth, insight
    assert found(kind="background", skill="history") == []
    assert found(kind="feat", ability="wis") == ["feat"]
    assert found(kind="feat", ability="str") == []
    assert found(kind="species", darkvision=True) == ["species"]  # the fixture's mechanics: darkvision 60
    for params in (
        {"kind": "spell", "cast": "bonus"},
        {"kind": "background", "skill": "insight"},
        {"kind": "feat", "ability": "dex"},
        {"kind": "species", "darkvision": "1"},
    ):
        assert client.get("/api/v1/catalog", params=params).json()["total"] == 1, params
