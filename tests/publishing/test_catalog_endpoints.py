"""dnd's catalog (`GET /api/v1/dnd/catalog`) and record (`GET /api/v1/dnd/entries/{id}?version=n`) on fakes, with
real Ed25519 tokens; and the files dnd pins (`api/`): the list fixture is what the endpoint answers, and both
answers match their schemas."""

import json
from dataclasses import replace
from pathlib import Path

import jsonschema
import pytest
from authoring.fakes import Counting, FixedClock, at
from dnd_keys import DndKey, FakeJwks, follows
from fastapi.testclient import TestClient
from identity.identity_fakes import fake_deps, make_settings

from homebrew.authoring.application import service as authoring_service
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import EntrySource, source_entry_id
from homebrew.identity.domain.user import IdProfile
from homebrew.main import create_app
from homebrew.publishing.application.service import library_tag
from homebrew.publishing.infrastructure.dnd_jwt import DndJwtVerifier

BASE = "https://testserver"
PROBLEM = "application/problem+json"
REPO = Path(__file__).resolve().parents[2]
API = REPO / "api"
FIXTURES = REPO / "tests" / "authoring" / "fixtures"
KEY = DndKey("k1")
NOW = at(2026, 12, 1, 12, 0)
CATALOG = "dnd-catalog"
IMMUTABLE = "private, max-age=31536000, immutable"
#: Tome of Heroes' Alseid as the import would store it (an open material: public, credited).
ALSEID_SOURCE = EntrySource(
    source_key="species/toh/alseid",
    document_key="toh",
    document_title="Tome of Heroes",
    publisher="Kobold Press",
    authors="Kobold Press",
    game_system="5e-2014",
    license="OGL-1.0a",
    url="https://open5e.com/species/toh_alseid",
)


def fixture(category: str, **changes) -> dict:
    raw = json.loads((FIXTURES / f"{category}.json").read_text(encoding="utf-8"))
    return {**raw, **changes}


def species(name_uk: str, name_en: str, subrace_of: str | None = None, **changes) -> dict:
    """A base species, or a subspecies of `subrace_of` (size and speed from the parent)."""
    draft = fixture("species", name_uk=name_uk, name_en=name_en, **changes)
    if subrace_of is not None:
        draft["data"] = {**draft["data"], "subrace_of": subrace_of, "size": None, "speed": None}
        draft["mechanics"] = {**draft["mechanics"], "subrace_of": subrace_of, "size": [], "speed": None}
    return draft


def subclass(name_uk: str, name_en: str, dnd_class: str) -> dict:
    return fixture("subclass", name_uk=name_uk, name_en=name_en, data={"class": dnd_class, "level": 3})


class World:
    def __init__(self) -> None:
        self.clock = FixedClock(NOW)
        self.deps = fake_deps(self.clock)
        self.deps.dnd_verifier = DndJwtVerifier(
            "http://dndsheet-app:8000/.well-known/jwks.json",
            http=FakeJwks(KEY),
            clock=self.clock,
            monotonic=follows(self.clock),
        )
        self.app = create_app(make_settings(), deps=self.deps)
        self.alice = self.client("sub-alice", "Аліса")
        self.dnd = TestClient(self.app, base_url=BASE)

    def client(self, sub: str, name: str) -> TestClient:
        token = self.app.state.auth.sign_in(IdProfile(sub, name, None, f"sid-{sub}"), "id-token")
        client = TestClient(self.app, base_url=BASE)
        client.cookies.set("homebrew_session", token)
        return client

    def entry(self, category: str, draft: dict, visibility: str = "public") -> str:
        """Alice's entry, published, then shared as `visibility` (private as created)."""
        entry_id = self.alice.post("/api/v1/entries", json={"category": category, "draft": draft}).json()["id"]
        published = self.alice.post(f"/api/v1/entries/{entry_id}/publish")
        assert published.status_code == 200, published.json()
        if visibility != "private":
            sharing = {"visibility": visibility, "show_author": True}
            assert self.alice.put(f"/api/v1/entries/{entry_id}/sharing", json=sharing).status_code == 200
        return entry_id

    def republish(self, entry_id: str, draft: dict) -> None:
        rev = self.alice.get(f"/api/v1/entries/{entry_id}/draft").json()["draft_rev"]
        assert self.alice.put(f"/api/v1/entries/{entry_id}/draft", json={"draft": draft, "draft_rev": rev}).is_success
        assert self.alice.post(f"/api/v1/entries/{entry_id}/publish").json()["changed"] is True

    def share(self, entry_id: str, visibility: str) -> None:
        sharing = {"visibility": visibility, "show_author": True}
        assert self.alice.put(f"/api/v1/entries/{entry_id}/sharing", json=sharing).status_code == 200

    def as_format_1(self, entry_id: str) -> None:
        """The latest version as wave 1's builder made it: no `data.homebrew.format`."""
        versions = self.deps.entries.versions[entry_id]
        latest = versions[-1]
        data = {key: value for key, value in latest.compendium["data"].items() if key != "homebrew"}
        versions[-1] = replace(latest, compendium={**latest.compendium, "data": data})

    def headers(self, sub: str = CATALOG, **extra: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {KEY.sign(self.clock.current, sub=sub)}", **extra}

    def catalog(self, query: str, sub: str = CATALOG, **extra: str):
        return self.dnd.get(f"/api/v1/dnd/catalog?{query}", headers=self.headers(sub, **extra))

    def record(self, entry_id: str, query: str, sub: str = CATALOG):
        return self.dnd.get(f"/api/v1/dnd/entries/{entry_id}?{query}", headers=self.headers(sub))


def listed(response) -> dict[str, dict]:
    assert response.status_code == 200, response.json()
    return {item["id"]: item for item in response.json()["entries"]}


def assert_invalid(response, path: str) -> None:
    assert response.status_code == 422
    assert response.headers["content-type"].startswith(PROBLEM)
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["code"] == "invalid"
    if path:
        assert [problem["path"] for problem in body["problems"]] == [path]


def schema(name: str) -> dict:
    return json.loads((API / name).read_text(encoding="utf-8"))


# --- the list --------------------------------------------------------------------------


def test_species_and_subspecies_are_listed_together_with_their_parents() -> None:
    w = World()
    parent = w.entry("species", species("Інеєрод", "Frostborn"))
    child = w.entry("species", species("Глибинний інеєрод", "Deep Frostborn", f"homebrew/species/{parent}"))
    on_dnd = w.entry("species", species("Степовий напіврослик", "Steppe Halfling", "halfling"))

    response = w.catalog("kind=species")

    entries = listed(response)
    assert list(entries) == sorted(entries)  # by id
    assert set(entries) == {parent, child, on_dnd}
    assert entries[parent] == {
        "id": parent,
        "category": "species",
        "version": 1,
        "name_uk": "Інеєрод",
        "name_en": "Frostborn",
        "game_system": None,
    }
    assert entries[child]["subrace_of"] == f"homebrew/species/{parent}"
    assert entries[on_dnd]["subrace_of"] == "halfling"
    assert response.headers["cache-control"] == "private, no-cache"
    assert response.headers["etag"] == f'"{library_tag([(parent, 1), (child, 1), (on_dnd, 1)])}"'


def test_the_list_leaves_out_link_private_archived_and_format_1_entries() -> None:
    w = World()
    shown = w.entry("species", species("Інеєрод", "Frostborn"))
    w.entry("species", species("Посиланий", "Linked"), visibility="link")
    w.entry("species", species("Приватний", "Private"), visibility="private")
    archived = w.entry("species", species("Видалений", "Deleted"))
    assert w.alice.delete(f"/api/v1/entries/{archived}").status_code == 204
    old = w.entry("species", species("Старий", "Old"))
    w.as_format_1(old)
    w.entry("subclass", subclass("Сторож гаю", "Grove Keeper", "fighter"))  # another kind

    assert set(listed(w.catalog("kind=species"))) == {shown}


def test_public_backgrounds_are_listed_whatever_their_format() -> None:
    """A background has no features, so its built record is format 1; the format rule is for the feature kinds."""
    w = World()
    shown = w.entry("background", fixture("background"))
    w.entry("background", fixture("background", name_uk="Лінк", name_en="Linked"), visibility="link")
    w.entry("background", fixture("background", name_uk="Приват", name_en="Private"), visibility="private")
    archived = w.entry("background", fixture("background", name_uk="Видалений", name_en="Deleted"))
    assert w.alice.delete(f"/api/v1/entries/{archived}").status_code == 204
    w.entry("species", species("Інеєрод", "Frostborn"))  # another kind

    response = w.catalog("kind=background")
    entries = listed(response)

    assert set(entries) == {shown}
    item = entries[shown]
    assert item["category"] == "background"
    assert item["version"] == 1
    assert "class" not in item
    assert "subrace_of" not in item
    jsonschema.validate(response.json(), schema("catalog.schema.json"))


def test_an_unpublished_background_is_not_listed() -> None:
    w = World()
    draft = w.alice.post("/api/v1/entries", json={"category": "background", "draft": fixture("background")})
    assert draft.status_code in (200, 201)
    assert listed(w.catalog("kind=background")) == {}


def test_an_unknown_kind_names_the_three_kinds() -> None:
    response = World().catalog("kind=spell")
    assert response.json()["problems"][0]["message"] == "kind має бути species, subclass або background"


def test_an_entry_on_a_parent_that_is_no_longer_public_is_left_out() -> None:
    """Controller's ruling: no cascade on the parent's side; the list checks the parent now."""
    w = World()
    parent = w.entry("species", species("Інеєрод", "Frostborn"))
    child = w.entry("species", species("Глибинний інеєрод", "Deep Frostborn", f"homebrew/species/{parent}"))
    w.share(parent, "link")

    assert set(listed(w.catalog("kind=species"))) == set()

    w.share(parent, "public")
    assert set(listed(w.catalog("kind=species"))) == {parent, child}


def test_subclasses_of_one_class() -> None:
    w = World()
    fighter = w.entry("subclass", subclass("Сторож гаю", "Grove Keeper", "fighter"))
    w.entry("subclass", subclass("Співець попелу", "Ash Singer", "bard"))
    klass = w.entry("class", fixture("class"))
    on_homebrew = w.entry("subclass", subclass("Шлях моху", "Path of Moss", f"homebrew/class/{klass}"))

    entries = listed(w.catalog("kind=subclass&class=fighter"))

    assert entries == {
        fighter: {
            "id": fighter,
            "category": "subclass",
            "version": 1,
            "name_uk": "Сторож гаю",
            "name_en": "Grove Keeper",
            "class": "fighter",
            "game_system": None,
        }
    }
    assert set(listed(w.catalog(f"kind=subclass&class=homebrew/class/{klass}"))) == {on_homebrew}
    w.share(klass, "private")
    assert listed(w.catalog(f"kind=subclass&class=homebrew/class/{klass}")) == {}
    assert listed(w.catalog("kind=subclass&class=wizard")) == {}


@pytest.mark.parametrize(
    ("query", "path"),
    [
        ("kind=subclass", "class"),
        ("kind=subclass&class=", "class"),
        ("kind=subclass&class=Fighter!", "class"),
        ("kind=subclass&class=homebrew/class/nope", "class"),
        ("kind=species&class=fighter", "class"),
        ("kind=background&class=wizard", "class"),
        ("kind=spell", "kind"),
        ("", "kind"),
    ],
)
def test_a_query_that_cannot_be_answered_is_422(query: str, path: str) -> None:
    assert_invalid(World().catalog(query), path)


def test_an_unchanged_list_is_304_and_a_new_entry_changes_the_tag() -> None:
    w = World()
    w.entry("species", species("Інеєрод", "Frostborn"))
    etag = w.catalog("kind=species").headers["etag"]

    again = w.catalog("kind=species", **{"If-None-Match": etag})

    assert again.status_code == 304
    assert again.content == b""
    assert again.headers["etag"] == etag
    assert again.headers["cache-control"] == "private, no-cache"
    w.entry("species", species("Вогнерід", "Fireborn"))
    assert w.catalog("kind=species", **{"If-None-Match": etag}).status_code == 200


def test_the_list_loads_no_version_body() -> None:
    w = World()
    parent = w.entry("species", species("Інеєрод", "Frostborn"))
    w.entry("species", species("Глибинний інеєрод", "Deep Frostborn", f"homebrew/species/{parent}"))
    counting = Counting(w.deps.entries)
    w.app.state.authoring._store = counting

    assert len(listed(w.catalog("kind=species"))) == 2

    assert dict(counting.calls) == {"public_entries": 1, "credits": 1}


def test_a_player_token_reads_the_same_list() -> None:
    w = World()
    entry_id = w.entry("species", species("Інеєрод", "Frostborn"))
    w.entry("species", species("Приватний", "Private"), visibility="private")

    assert set(listed(w.catalog("kind=species", sub="sub-alice"))) == {entry_id}  # not even the author's own


def test_no_token_is_401() -> None:
    w = World()
    for path in ("/api/v1/dnd/catalog?kind=species", "/api/v1/dnd/entries/hb-aaaaaaaaaa?version=1"):
        response = w.dnd.get(path)
        assert response.status_code == 401
        assert response.json()["code"] == "unauthorized"


def test_the_site_catalog_and_entry_routes_are_untouched() -> None:
    w = World()
    entry_id = w.entry("species", species("Інеєрод", "Frostborn"))

    site_catalog = w.alice.get("/api/v1/catalog?kind=species")
    assert site_catalog.json()["code"] == "unavailable"  # the site's catalog (no read model on fakes), not dnd's 401
    assert w.alice.get(f"/api/v1/entries/{entry_id}").json()["latest_version"] == 1


# --- the record ------------------------------------------------------------------------


def test_an_old_version_of_a_public_entry_is_served_for_good() -> None:
    w = World()
    entry_id = w.entry("species", species("Інеєрод", "Frostborn"))
    first = w.alice.get(f"/api/v1/entries/{entry_id}/versions/1").json()
    w.republish(entry_id, species("Інеєрод", "Frostborn", text_uk="Нові слова про інеєродів."))

    response = w.record(entry_id, "version=1")

    assert response.status_code == 200
    assert response.headers["cache-control"] == IMMUTABLE
    assert response.json() == {
        "id": entry_id,
        "category": "species",
        "version": 1,
        "compendium": first["compendium"],
        "mechanics": first["mechanics"],
    }
    assert w.record(entry_id, "version=2").json()["compendium"]["text_uk"] != first["compendium"]["text_uk"]
    jsonschema.validate(response.json(), schema("entry.schema.json"))


def test_a_public_spell_is_served_too() -> None:
    w = World()
    spell = w.entry("spell", fixture("spell"))

    response = w.record(spell, "version=1", sub="sub-alice")

    assert response.status_code == 200
    assert response.json()["category"] == "spell"
    assert response.json()["mechanics"] is None
    jsonschema.validate(response.json(), schema("entry.schema.json"))


def test_an_open_material_carries_its_credit() -> None:
    w = World()
    entry_id = w.app.state.authoring.import_entry(
        ALSEID_SOURCE, "species", Draft.from_json(species("Алсеїд", "Alseid"))
    ).entry_id

    body = w.record(entry_id, "version=1").json()

    assert body["source"]["document_key"] == "toh"
    assert body["source"]["document_short"] == "Tome of Heroes"
    assert "based_on" not in body
    jsonschema.validate(body, schema("entry.schema.json"))


@pytest.mark.parametrize(
    ("query", "status"),
    [("version=0", 422), ("version=x", 422), ("version=-1", 422), ("version=1.0", 422), ("", 422), ("version=2", 404)],
)
def test_a_version_out_of_range_is_refused(query: str, status: int) -> None:
    w = World()
    entry_id = w.entry("species", species("Інеєрод", "Frostborn"))

    response = w.record(entry_id, query)

    assert response.status_code == status
    assert response.headers["content-type"].startswith(PROBLEM)
    assert response.json()["code"] == ("invalid" if status == 422 else "not_found")
    assert response.headers["cache-control"] == "no-store"
    if status == 422:
        assert [problem["path"] for problem in response.json()["problems"]] == ["version"]


def test_a_huge_version_is_404_not_500() -> None:
    w = World()
    entry_id = w.entry("species", species("Інеєрод", "Frostborn"))

    response = w.record(entry_id, f"version={10**30}")

    assert response.status_code == 404
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("hidden_as", ["private", "link", "archived"])
def test_an_entry_no_longer_public_is_404_for_every_version(hidden_as: str) -> None:
    """Review focus 3: a version stays served only while its entry is public now."""
    w = World()
    entry_id = w.entry("species", species("Інеєрод", "Frostborn"))
    assert w.record(entry_id, "version=1").status_code == 200
    if hidden_as == "archived":
        assert w.alice.delete(f"/api/v1/entries/{entry_id}").status_code == 204
    else:
        w.share(entry_id, hidden_as)

    for sub in (CATALOG, "sub-alice"):  # its author's token too: public entries only
        response = w.record(entry_id, "version=1", sub=sub)
        assert response.status_code == 404
        assert response.json()["code"] == "not_found"
        assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("entry_id", ["hb-zzzzzzzzzz", "nope", "HB-AAAAAAAAAA"])
def test_an_unknown_entry_is_404(entry_id: str) -> None:
    response = World().record(entry_id, "version=1")

    assert response.status_code == 404
    assert response.headers["cache-control"] == "no-store"


def test_a_record_reads_one_summary_and_one_version() -> None:
    w = World()
    entry_id = w.entry("species", species("Інеєрод", "Frostborn"))
    counting = Counting(w.deps.entries)
    w.app.state.authoring._store = counting

    assert w.record(entry_id, "version=1").status_code == 200

    assert dict(counting.calls) == {"summaries": 1, "versions_of": 1, "credits": 1}


# --- what dnd pins (api/) ----------------------------------------------------------------


def _fixture_world(monkeypatch: pytest.MonkeyPatch) -> World:
    """The entries of `api/fixtures/catalog-species.json`: Alice's Mushroomfolk (three versions) with its Acid Cap
    subspecies, her Deep Halfling on dnd's halfling, and Tome of Heroes' Alseid as the import stores it."""
    ids = iter(["hb-g7ybfk2m4q", "hb-q2kc4w5zrt", "hb-d4nr6xh2ve"])
    monkeypatch.setattr(authoring_service, "new_entry_id", lambda: next(ids))
    w = World()
    mushroom = w.entry("species", species("Грибовик", "Mushroomfolk"))
    w.republish(mushroom, species("Грибовик", "Mushroomfolk", text_uk="Грибовики живуть у вологих печерах."))
    w.republish(mushroom, species("Грибовик", "Mushroomfolk", text_uk="Грибовики живуть у вологих лісах."))
    w.entry("species", species("Кислотна шапка", "Acid Cap", f"homebrew/species/{mushroom}"))
    w.entry("species", species("Глибинний напіврослик", "Deep Halfling", "halfling"))
    w.app.state.authoring.import_entry(ALSEID_SOURCE, "species", Draft.from_json(species("Алсеїд", "Alseid")))
    return w


def test_the_species_fixture_is_what_the_endpoint_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    w = _fixture_world(monkeypatch)

    answer = w.catalog("kind=species").json()

    assert answer == json.loads((API / "fixtures" / "catalog-species.json").read_text(encoding="utf-8"))
    assert source_entry_id(ALSEID_SOURCE.source_key) in {item["id"] for item in answer["entries"]}


def test_the_fixture_and_a_subclass_list_match_the_schema() -> None:
    catalog_schema = schema("catalog.schema.json")
    jsonschema.Draft202012Validator.check_schema(catalog_schema)
    jsonschema.Draft202012Validator.check_schema(schema("entry.schema.json"))
    fixture_body = json.loads((API / "fixtures" / "catalog-species.json").read_text(encoding="utf-8"))
    jsonschema.validate(fixture_body, catalog_schema)

    w = World()
    w.entry("subclass", subclass("Сторож гаю", "Grove Keeper", "fighter"))
    jsonschema.validate(w.catalog("kind=subclass&class=fighter").json(), catalog_schema)


def test_the_schema_refuses_text_or_mechanics_in_a_list_item() -> None:
    fixture_body = json.loads((API / "fixtures" / "catalog-species.json").read_text(encoding="utf-8"))
    item = {**fixture_body["entries"][0], "mechanics": {}}

    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"entries": [item]}, schema("catalog.schema.json"))
