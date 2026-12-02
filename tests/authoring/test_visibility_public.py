"""Visibility `public`: it grants everything `link` grants, announces itself as `SharingChanged`, and lists in
`public_entries` only when published and not archived."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from authoring.fakes import FixedClock, InMemoryEntryStore, RecordingBus, at
from fastapi.testclient import TestClient
from identity.identity_fakes import fake_deps, make_settings

from homebrew.authoring.application.service import AuthoringService
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import Visibility
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.identity.domain.user import IdProfile
from homebrew.main import create_app
from homebrew.shared.events import SharingChanged

BASE = "https://testserver"
FIXTURES = Path(__file__).parent / "fixtures"
SPELL = json.loads((FIXTURES / "spell.json").read_text("utf-8"))
ITEM = json.loads((FIXTURES / "item.json").read_text("utf-8"))
ALICE = "sub-alice"


class World:
    def __init__(self) -> None:
        self.deps = fake_deps(FixedClock(at(2026, 11, 30)))
        self.app = create_app(make_settings(), deps=self.deps)
        self.alice = self.client(ALICE, "Аліса")
        self.bob = self.client("sub-bob", "Богдан")
        self.anon = TestClient(self.app, base_url=BASE)

    def client(self, sub: str, name: str) -> TestClient:
        token = self.app.state.auth.sign_in(IdProfile(sub, name, None, f"sid-{sub}"), "id-token")
        client = TestClient(self.app, base_url=BASE)
        client.cookies.set("homebrew_session", token)
        return client


def test_public_is_shared_everywhere() -> None:
    w = World()
    entry_id = w.alice.post("/api/v1/entries", json={"category": "spell", "draft": SPELL}).json()["id"]
    assert w.alice.post(f"/api/v1/entries/{entry_id}/publish").status_code == 200
    body = {"visibility": "public", "show_author": True}
    assert w.alice.put(f"/api/v1/entries/{entry_id}/sharing", json=body).status_code == 200

    version = w.anon.get(f"/api/v1/entries/{entry_id}/versions/1")
    assert version.status_code == 200
    assert version.headers["cache-control"] == "public, max-age=31536000, immutable"
    png = w.anon.get(f"/api/v1/entries/{entry_id}/versions/1/card.png")
    assert png.status_code == 200
    assert png.headers["cache-control"] == "public, max-age=3600"
    assert w.bob.post(f"/api/v1/library/{entry_id}").status_code == 204
    [item] = w.bob.get("/api/v1/library/me").json()["items"]
    assert (item["id"], item["available"]) == (entry_id, True)
    assert w.deps.entries.get(entry_id).visibility.shared is True


def test_writes_on_someone_elses_public_entry_403() -> None:
    w = World()
    entry_id = w.alice.post("/api/v1/entries", json={"category": "spell", "draft": SPELL}).json()["id"]
    body = {"visibility": "public", "show_author": True}
    assert w.alice.put(f"/api/v1/entries/{entry_id}/sharing", json=body).status_code == 200

    response = w.bob.put(f"/api/v1/entries/{entry_id}/sharing", json={**body, "visibility": "private"})

    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"
    assert w.deps.entries.get(entry_id).visibility is Visibility.PUBLIC


def test_public_entry_keeps_the_published_name_while_the_draft_changes() -> None:
    service, _, _ = make_service()
    entry = service.create(ALICE, "spell", Draft.from_json(SPELL))
    service.publish(ALICE, entry.id)
    service.set_sharing(ALICE, entry.id, Visibility.PUBLIC, True)

    service.edit(ALICE, entry.id, Draft.from_json({**SPELL, "name_uk": "Чернетка"}), 1)

    assert service.public_entry(entry.id).name_uk == SPELL["name_uk"]


def test_shared_is_everything_but_private() -> None:
    assert [(v.value, v.shared) for v in Visibility] == [("private", False), ("link", True), ("public", True)]


def test_sharing_api_accepts_public_and_rejects_unknown() -> None:
    w = World()
    entry_id = w.alice.post("/api/v1/entries", json={"category": "spell", "draft": SPELL}).json()["id"]
    url = f"/api/v1/entries/{entry_id}/sharing"

    assert w.alice.put(url, json={"visibility": "public", "show_author": False}).status_code == 200
    assert w.deps.entries.get(entry_id).visibility is Visibility.PUBLIC
    assert w.alice.put(url, json={"visibility": "everyone", "show_author": False}).status_code == 422


def make_service() -> tuple[AuthoringService, InMemoryEntryStore, RecordingBus]:
    store, bus = InMemoryEntryStore(), RecordingBus()
    contract = JsonFormatContract.load(repo_contract_dir())
    return AuthoringService(store, contract, FixedClock(at(2026, 11, 30)), bus), store, bus


def test_set_sharing_publishes_sharing_changed() -> None:
    service, _, bus = make_service()
    entry = service.create(ALICE, "spell", Draft.from_json(SPELL))

    service.set_sharing(ALICE, entry.id, Visibility.PUBLIC, False)

    assert [(e.entry_id, e.visibility, e.show_author) for e in bus.of(SharingChanged)] == [(entry.id, "public", False)]


def test_public_entries_only_public_published_unarchived() -> None:
    service, _, _ = make_service()
    spell = Draft.from_json(SPELL)

    def entry(visibility: Visibility, *, publish: bool = True, archive: bool = False, draft: Draft = spell):
        made = service.create(ALICE, "spell", draft)
        if publish:
            service.publish(ALICE, made.id)
        service.set_sharing(ALICE, made.id, visibility, True)
        if archive:
            service.archive(ALICE, made.id)
        return made.id

    entry(Visibility.PRIVATE)
    entry(Visibility.LINK)
    entry(Visibility.PUBLIC, publish=False)
    entry(Visibility.PUBLIC, archive=True)
    wanted = entry(Visibility.PUBLIC)

    [found] = service.public_entries()
    assert found.id == wanted
    assert (found.category, found.latest_version, found.show_author) == ("spell", 1, True)
    assert (found.name_uk, found.name_en) == (SPELL["name_uk"], SPELL["name_en"])
    assert found.facets == {  # what the catalog's filters read, as the record has it
        "level": 2,
        "school": "evocation",
        "classes": ["sorcerer", "wizard"],
        "ritual": False,
        "concentration": False,
        "casting_time": "1 дія",
    }
    assert (found.text_uk, found.effects_record) == (None, None)  # the list loads no bodies
    one = service.public_entry(wanted)
    assert one == replace(found, text_uk=one.text_uk, effects_record=one.effects_record)
    assert one.text_uk  # one entry: its description too (the catalog searches it)
    assert one.effects_record == {"data": {}}  # and what its effect facets read (a spell: nothing)
    assert service.public_entry("hb-aaaaaaaaaa") is None
    assert service.public_entry("not-an-id") is None


@pytest.mark.parametrize("visibility", [Visibility.PRIVATE, Visibility.LINK])
def test_public_entry_is_none_once_not_public(visibility: Visibility) -> None:
    service, _, _ = make_service()
    entry = service.create(ALICE, "spell", Draft.from_json(SPELL))
    service.publish(ALICE, entry.id)
    service.set_sharing(ALICE, entry.id, Visibility.PUBLIC, True)
    assert service.public_entry(entry.id) is not None

    service.set_sharing(ALICE, entry.id, visibility, True)

    assert service.public_entry(entry.id) is None
    assert service.public_entries() == []


def test_item_facets() -> None:
    service, _, _ = make_service()
    entry = service.create(ALICE, "item", Draft.from_json(ITEM))
    service.publish(ALICE, entry.id)
    service.set_sharing(ALICE, entry.id, Visibility.PUBLIC, True)

    [found] = service.public_entries()

    assert found.facets == {"rarity": "uncommon", "type": "wondrous item"}
