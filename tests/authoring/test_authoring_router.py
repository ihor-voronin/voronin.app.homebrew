"""The authoring HTTP API on fakes: one happy path per route and the named error cases."""

import json
from datetime import timedelta
from pathlib import Path

import pytest
from authoring.fakes import FixedClock, at
from fastapi.testclient import TestClient
from identity.identity_fakes import fake_deps, make_settings

from homebrew.authoring.application.service import (
    MAX_ENTRIES_CREATED_PER_DAY,
    MAX_ENTRIES_PER_AUTHOR,
    MAX_PUBLISHES_PER_DAY,
)
from homebrew.authoring.domain.build import slot_tables
from homebrew.authoring.domain.dnd_reference import dnd_species, dnd_spells
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import HomebrewEntry
from homebrew.identity.domain.user import IdProfile
from homebrew.main import Deps, create_app
from homebrew.shared.ids import new_entry_id

BASE = "https://testserver"
PROBLEM = "application/problem+json"
FIXTURES = Path(__file__).parent / "fixtures"
IMMUTABLE = "public, max-age=31536000, immutable"
SHARING_PRIVATE = {"visibility": "private", "show_author": True}


def draft_of(category: str = "spell", **changes) -> dict:
    draft = json.loads((FIXTURES / f"{category}.json").read_text(encoding="utf-8"))
    return {**draft, **changes}


class World:
    def __init__(self) -> None:
        self.clock = FixedClock(at(2026, 11, 30))
        self.deps: Deps = fake_deps(self.clock)
        self.app = create_app(make_settings(), deps=self.deps)
        self.alice = self.client("sub-alice", "Аліса", "https://img/alice.png")
        self.bob = self.client("sub-bob", "Богдан")
        self.anon = TestClient(self.app, base_url=BASE)

    def client(self, sub: str, name: str, picture: str | None = None) -> TestClient:
        token = self.app.state.auth.sign_in(IdProfile(sub, name, picture, f"sid-{sub}"), "id-token")
        client = TestClient(self.app, base_url=BASE)
        client.cookies.set("homebrew_session", token)
        return client

    def create(self, client: TestClient | None = None, category: str = "spell", **changes) -> str:
        response = (client or self.alice).post(
            "/api/v1/entries", json={"category": category, "draft": draft_of(category, **changes)}
        )
        assert response.status_code == 201, response.text
        return response.json()["id"]

    def edit(self, entry_id: str, rev: int, **changes) -> None:
        response = self.alice.put(
            f"/api/v1/entries/{entry_id}/draft", json={"draft": draft_of(**changes), "draft_rev": rev}
        )
        assert response.status_code == 200, response.text

    def delete(self, entry_id: str) -> None:
        response = self.alice.delete(f"/api/v1/entries/{entry_id}")
        assert response.status_code == 204, response.text

    def publish(self, entry_id: str) -> dict:
        response = self.alice.post(f"/api/v1/entries/{entry_id}/publish")
        assert response.status_code == 200, response.text
        return response.json()


@pytest.fixture
def w() -> World:
    return World()


def assert_problem(response, status: int, code: str) -> dict:
    assert response.status_code == status, response.text
    assert response.headers["content-type"].startswith(PROBLEM)
    body = response.json()
    assert body["code"] == code
    assert body["status"] == status
    assert body["type"] == "about:blank"
    return body


# --- happy paths --------------------------------------------------------------------


def test_create_entry_201(w: World) -> None:
    response = w.alice.post("/api/v1/entries", json={"category": "spell", "draft": draft_of()})

    assert response.status_code == 201
    body = response.json()
    assert body["id"].startswith("hb-")
    assert body["draft_rev"] == 1


def test_get_draft_by_author(w: World) -> None:
    entry_id = w.create()

    response = w.alice.get(f"/api/v1/entries/{entry_id}/draft")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body == {
        "category": "spell",
        "draft": body["draft"],
        "draft_rev": 1,
        "latest_version": 0,
        "visibility": "link",
        "show_author": True,
    }
    assert body["draft"]["name_uk"] == draft_of()["name_uk"]


def test_put_draft_returns_new_rev(w: World) -> None:
    entry_id = w.create()

    response = w.alice.put(
        f"/api/v1/entries/{entry_id}/draft", json={"draft": draft_of(name_uk="Нова назва"), "draft_rev": 1}
    )

    assert response.status_code == 200
    assert response.json() == {"draft_rev": 2}
    assert w.alice.get(f"/api/v1/entries/{entry_id}/draft").json()["draft"]["name_uk"] == "Нова назва"


def test_publish_returns_n_and_changed(w: World) -> None:
    entry_id = w.create()

    assert w.publish(entry_id) == {"n": 1, "changed": True}
    assert w.publish(entry_id) == {"n": 1, "changed": False}


def test_sharing_updates_visibility(w: World) -> None:
    entry_id = w.create()

    response = w.alice.put(f"/api/v1/entries/{entry_id}/sharing", json={"visibility": "private", "show_author": False})

    assert response.status_code == 200
    assert response.json() == {"visibility": "private", "show_author": False}
    draft = w.alice.get(f"/api/v1/entries/{entry_id}/draft").json()
    assert (draft["visibility"], draft["show_author"]) == ("private", False)


def test_fork_creates_a_copy_201(w: World) -> None:
    entry_id = w.create()

    response = w.alice.post(f"/api/v1/entries/{entry_id}/fork")

    assert response.status_code == 201
    body = response.json()
    assert body["id"] != entry_id
    assert body["draft_rev"] == 1
    assert w.alice.get(f"/api/v1/entries/{body['id']}/draft").status_code == 200


def test_delete_archives_204(w: World) -> None:
    entry_id = w.create()

    assert w.alice.delete(f"/api/v1/entries/{entry_id}").status_code == 204
    assert w.alice.delete(f"/api/v1/entries/{entry_id}").status_code == 204  # idempotent


def test_get_entry_shows_author_when_allowed(w: World) -> None:
    entry_id = w.create()
    w.publish(entry_id)
    w.edit(entry_id, 1, name_uk="Друга")
    w.publish(entry_id)

    response = w.anon.get(f"/api/v1/entries/{entry_id}")

    assert response.status_code == 200
    assert response.json() == {
        "id": entry_id,
        "category": "spell",
        "author": {"name": "Аліса", "picture": "https://img/alice.png"},
        "visibility": "link",
        "latest_version": 2,
        "versions": [1, 2],
        "source": None,  # a user's entry: no provenance
        "based_on": None,
    }


def test_get_entry_hides_author_unless_show_author(w: World) -> None:
    entry_id = w.create()
    w.alice.put(f"/api/v1/entries/{entry_id}/sharing", json={"visibility": "link", "show_author": False})

    other = w.bob.get(f"/api/v1/entries/{entry_id}").json()
    own = w.alice.get(f"/api/v1/entries/{entry_id}").json()

    assert other["author"] is None
    assert "show_author" not in other
    assert own["author"] is None
    assert own["show_author"] is False


def test_get_version_public_and_immutable_for_link(w: World) -> None:
    entry_id = w.create()
    w.publish(entry_id)

    response = w.anon.get(f"/api/v1/entries/{entry_id}/versions/1")

    assert response.status_code == 200
    assert response.headers["cache-control"] == IMMUTABLE
    body = response.json()
    assert set(body) == {"compendium", "mechanics"}
    assert body["compendium"]["id"] == f"homebrew/spell/{entry_id}"
    assert body["mechanics"] is None


def test_slot_tables_are_the_builders_own(w: World) -> None:
    response = w.anon.get("/api/v1/meta/slot-tables")

    assert response.status_code == 200
    assert response.json() == slot_tables()
    assert response.json()["spell_slots"]["1/2"][1] == [2, 0, 0, 0, 0, 0, 0, 0, 0]
    assert response.headers["cache-control"] == "public, max-age=3600"


def test_reference_spells_are_dnds_names_for_anyone(w: World) -> None:
    response = w.anon.get("/api/v1/reference/spells")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=86400"
    spells = response.json()
    assert spells == [{"name_uk": uk, "name_en": en} for uk, en in dnd_spells()]
    assert {"name_uk": "Благословення", "name_en": "Bless"} in spells


def test_reference_species_are_dnds_keys_with_the_numbers_a_subspecies_merges(w: World) -> None:
    response = w.anon.get("/api/v1/reference/species")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=86400"
    species = {item["key"]: item for item in response.json()}
    halfling = species["halfling"]
    assert halfling["name_en"] == "Halfling"
    assert halfling["name_uk"] is not None
    assert halfling["size"] == ["small"]
    assert halfling["speed"] == dnd_species("halfling")["speed"]
    assert halfling["ability_fixed"] == dnd_species("halfling")["ability_fixed"]
    assert "own_ability_fixed" not in halfling
    assert "source_id" not in halfling
    assert species["bullywug"]["name_uk"] is None


def test_version_of_private_entry_for_author_is_not_cacheable(w: World) -> None:
    entry_id = w.create()
    w.publish(entry_id)
    w.alice.put(f"/api/v1/entries/{entry_id}/sharing", json=SHARING_PRIVATE)

    response = w.alice.get(f"/api/v1/entries/{entry_id}/versions/1")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"


def test_mine_lists_states(w: World) -> None:
    fresh = w.create(name_uk="Нова")
    published = w.create(name_uk="Опублікована")
    w.publish(published)
    changed = w.create(name_uk="Змінена")
    w.publish(changed)
    w.edit(changed, 1, name_uk="Змінена ще")
    gone = w.create(name_uk="Видалена")
    w.alice.delete(f"/api/v1/entries/{gone}")
    w.create(w.bob, name_uk="Чужа")

    response = w.alice.get("/api/v1/mine")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    rows = {row["id"]: row for row in response.json()["entries"]}
    assert set(rows) == {fresh, published, changed}
    assert rows[fresh] == {
        "id": fresh,
        "category": "spell",
        "name_uk": "Нова",
        "visibility": "link",
        "show_author": True,
        "latest_version": 0,
        "draft_rev": 1,
        "state": "unpublished",
    }
    assert rows[published]["state"] == "published"
    assert rows[published]["latest_version"] == 1
    assert rows[changed]["state"] == "changed"
    assert rows[changed]["draft_rev"] == 2


def test_mine_state_returns_to_published_when_the_draft_returns_to_the_version(w: World) -> None:
    entry_id = w.create()
    w.publish(entry_id)
    w.edit(entry_id, 1, name_uk="Інша")
    w.edit(entry_id, 2)

    [row] = w.alice.get("/api/v1/mine").json()["entries"]

    assert row["state"] == "published"


# --- errors -------------------------------------------------------------------------


WRITE_ROUTES = [
    ("post", "/api/v1/entries"),
    ("put", "/api/v1/entries/hb-aaaaaaaaaa/draft"),
    ("post", "/api/v1/entries/hb-aaaaaaaaaa/publish"),
    ("put", "/api/v1/entries/hb-aaaaaaaaaa/sharing"),
    ("post", "/api/v1/entries/hb-aaaaaaaaaa/fork"),
    ("delete", "/api/v1/entries/hb-aaaaaaaaaa"),
]
READ_ROUTES = [("get", "/api/v1/mine"), ("get", "/api/v1/entries/hb-aaaaaaaaaa/draft")]


@pytest.mark.parametrize(("method", "path"), WRITE_ROUTES + READ_ROUTES)
def test_requires_sign_in(w: World, method: str, path: str) -> None:
    assert_problem(getattr(w.anon, method)(path), 401, "unauthorized")


def test_cross_site_write_403(w: World) -> None:
    response = w.alice.post(
        "/api/v1/entries",
        json={"category": "spell", "draft": draft_of()},
        headers={"Sec-Fetch-Site": "cross-site"},
    )

    assert_problem(response, 403, "cross_site")


@pytest.mark.parametrize("n", [0, -1, 2, 10**12])
def test_version_number_out_of_range_404(w: World, n: int) -> None:
    entry_id = w.create()
    w.publish(entry_id)

    assert_problem(w.anon.get(f"/api/v1/entries/{entry_id}/versions/{n}"), 404, "not_found")


def test_category_checked_before_the_draft(w: World) -> None:
    response = w.alice.post("/api/v1/entries", json={"category": "rule", "draft": {"bad": 1}})

    assert [p["path"] for p in assert_problem(response, 422, "invalid")["problems"]] == ["category"]


def test_stale_draft_409(w: World) -> None:
    entry_id = w.create()
    w.edit(entry_id, 1)

    response = w.alice.put(f"/api/v1/entries/{entry_id}/draft", json={"draft": draft_of(), "draft_rev": 1})

    body = assert_problem(response, 409, "stale_draft")
    assert body["title"] == "Запис змінено в іншій вкладці"
    assert body["detail"] == "Оновіть сторінку, щоб побачити останню версію."
    assert body["instance"] == f"/api/v1/entries/{entry_id}/draft"


def test_private_entry_404_for_others(w: World) -> None:
    entry_id = w.create()
    w.publish(entry_id)
    w.alice.put(f"/api/v1/entries/{entry_id}/sharing", json=SHARING_PRIVATE)
    missing = assert_problem(w.bob.get("/api/v1/entries/hb-aaaaaaaaaa"), 404, "not_found")
    put = {"draft": draft_of(), "draft_rev": 1}

    for client in (w.bob, w.anon):
        for path in (f"/api/v1/entries/{entry_id}", f"/api/v1/entries/{entry_id}/versions/1"):
            body = assert_problem(client.get(path), 404, "not_found")
            assert body["detail"] == missing["detail"]
    assert_problem(w.bob.get(f"/api/v1/entries/{entry_id}/draft"), 404, "not_found")
    assert_problem(w.bob.put(f"/api/v1/entries/{entry_id}/draft", json=put), 404, "not_found")
    assert_problem(w.bob.put(f"/api/v1/entries/{entry_id}/sharing", json=SHARING_PRIVATE), 404, "not_found")
    assert_problem(w.bob.post(f"/api/v1/entries/{entry_id}/publish"), 404, "not_found")
    assert_problem(w.bob.post(f"/api/v1/entries/{entry_id}/fork"), 404, "not_found")
    assert_problem(w.bob.delete(f"/api/v1/entries/{entry_id}"), 404, "not_found")


def test_writes_on_someone_elses_link_entry_403(w: World) -> None:
    entry_id = w.create()
    put = {"draft": draft_of(), "draft_rev": 1}

    assert_problem(w.bob.put(f"/api/v1/entries/{entry_id}/draft", json=put), 403, "forbidden")
    assert_problem(w.bob.post(f"/api/v1/entries/{entry_id}/publish"), 403, "forbidden")
    assert_problem(w.bob.put(f"/api/v1/entries/{entry_id}/sharing", json=SHARING_PRIVATE), 403, "forbidden")
    assert_problem(w.bob.post(f"/api/v1/entries/{entry_id}/fork"), 403, "forbidden")
    assert_problem(w.bob.delete(f"/api/v1/entries/{entry_id}"), 403, "forbidden")
    assert_problem(w.bob.get(f"/api/v1/entries/{entry_id}/draft"), 404, "not_found")  # a read: nothing to reveal


def test_archived_entry_410_but_versions_readable(w: World) -> None:
    entry_id = w.create()
    w.publish(entry_id)
    w.alice.delete(f"/api/v1/entries/{entry_id}")

    assert_problem(w.anon.get(f"/api/v1/entries/{entry_id}"), 410, "gone")
    put = {"draft": draft_of(), "draft_rev": 1}
    assert_problem(w.alice.put(f"/api/v1/entries/{entry_id}/draft", json=put), 410, "gone")
    version = w.anon.get(f"/api/v1/entries/{entry_id}/versions/1")
    assert version.status_code == 200
    assert version.headers["cache-control"] == IMMUTABLE


def test_unknown_version_404(w: World) -> None:
    entry_id = w.create()

    assert_problem(w.anon.get(f"/api/v1/entries/{entry_id}/versions/1"), 404, "not_found")


def test_invalid_publish_422_lists_problems(w: World) -> None:
    entry_id = w.create(data={"level": 99})

    body = assert_problem(w.alice.post(f"/api/v1/entries/{entry_id}/publish"), 422, "invalid")

    assert body["problems"]
    for item in body["problems"]:
        assert set(item) == {"path", "message"}
        assert item["path"] and item["message"]
    assert w.alice.get(f"/api/v1/entries/{entry_id}").json()["latest_version"] == 0


def test_unavailable_subclass_spell_422_has_its_code(w: World) -> None:
    spells = {"mode": "prepared", "by_level": {"3": [{"homebrew": "hb-aaaaaaaaaa"}]}}
    entry_id = w.create(category="subclass", data={"class": "fighter", "level": 3, "subclass_spells": spells})

    body = assert_problem(w.alice.post(f"/api/v1/entries/{entry_id}/publish"), 422, "invalid")

    assert [(item["path"], item["code"]) for item in body["problems"]] == [
        ("data.subclass_spells.by_level.3", "subclass_spell_unavailable")
    ]


def test_malformed_draft_422_with_draft_path(w: World) -> None:
    response = w.alice.post("/api/v1/entries", json={"category": "spell", "draft": {"text_uk": "без назви"}})

    body = assert_problem(response, 422, "invalid")
    assert [p["path"] for p in body["problems"]] == ["draft"]
    entry_id = w.create()
    response = w.alice.put(f"/api/v1/entries/{entry_id}/draft", json={"draft": {"name_uk": 5}, "draft_rev": 1})
    assert [p["path"] for p in assert_problem(response, 422, "invalid")["problems"]] == ["draft"]


def test_unknown_category_422(w: World) -> None:
    response = w.alice.post("/api/v1/entries", json={"category": "monster", "draft": draft_of()})

    assert [p["path"] for p in assert_problem(response, 422, "invalid")["problems"]] == ["category"]


def test_draft_too_large_413(w: World) -> None:
    response = w.alice.post("/api/v1/entries", json={"category": "spell", "draft": draft_of(text_uk="я" * 200_000)})

    assert_problem(response, 413, "too_large")


def test_limits_429(w: World) -> None:
    for _ in range(MAX_ENTRIES_PER_AUTHOR):
        w.deps.entries.create(HomebrewEntry(new_entry_id(), "sub-alice", "spell", Draft.from_json(draft_of())))

    response = w.alice.post("/api/v1/entries", json={"category": "spell", "draft": draft_of()})

    body = assert_problem(response, 429, "limit")
    assert str(MAX_ENTRIES_PER_AUTHOR) in body["detail"]


def test_create_day_limit_429(w: World) -> None:
    for _ in range(MAX_ENTRIES_CREATED_PER_DAY):
        w.delete(w.create())  # archived entries still count: create-then-delete is capped too

    response = w.alice.post("/api/v1/entries", json={"category": "spell", "draft": draft_of()})

    body = assert_problem(response, 429, "limit")
    assert str(MAX_ENTRIES_CREATED_PER_DAY) in body["detail"]
    w.clock.current += timedelta(days=1)
    w.create()


def test_publish_limit_429(w: World) -> None:
    w.clock.current = at(2026, 11, 29)  # the entries are created over two days: creation has a daily cap too
    ids = [w.create(name_uk=f"Закляття {i}") for i in range(MAX_ENTRIES_CREATED_PER_DAY)]
    w.clock.current = at(2026, 11, 30)
    ids += [w.create(name_uk=f"Закляття {i}") for i in range(MAX_PUBLISHES_PER_DAY + 1 - len(ids))]
    for entry_id in ids[:MAX_PUBLISHES_PER_DAY]:
        w.publish(entry_id)

    body = assert_problem(w.alice.post(f"/api/v1/entries/{ids[-1]}/publish"), 429, "limit")

    assert str(MAX_PUBLISHES_PER_DAY) in body["detail"]
    w.clock.current += timedelta(days=1)
    w.publish(ids[-1])


def test_bad_sharing_body_422(w: World) -> None:
    entry_id = w.create()

    response = w.alice.put(f"/api/v1/entries/{entry_id}/sharing", json={"visibility": "everyone", "show_author": True})

    assert_problem(response, 422, "invalid")


def test_the_endpoint_serves_keys_with_labels_publicly(w: World) -> None:
    response = w.anon.get("/api/v1/reference/keys")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=86400"
    body = response.json()
    assert body["abilities"][0] == {"key": "str", "label": "Сила"}
    assert {"key": "darkvision", "label": "темний зір"} in body["senses"]
    assert {"key": "blinded", "label": "засліплений"} in body["conditions"]
    assert {"key": "acid", "label": "кислота"} in body["damage_types"]
    assert {"key": "athletics", "label": "Атлетика"} in body["skills"]
    assert {"key": "simple", "label": "проста зброя"} in body["weapons"]
    assert body["item_base"]["ammunition"][0] == {"key": "arrow", "label": "Стріли"}
    assert set(body["item_base"]) == {"armor", "shield", "weapon", "ammunition"}
    assert {"key": "saving_throws:dex", "label": "Рятівні кидки: Спритність"} in body["bonus_targets"]
    assert all(item["label"] != item["key"] for name, items in body.items() if name != "item_base" for item in items)


def test_an_effect_past_its_limit_is_saved_and_refused_at_its_field_on_publish(w: World) -> None:
    """The editor never cuts an effect's text: the draft saves it whole, publishing names it with `too_long`."""
    klass = draft_of("class")
    grant = {"id": "feat-a", "type": "feature", "name": "я" * 130, "text": "Текст."}
    klass["features"][0]["effects"] = {"format": 1, "grants": [grant], "coverage": "partial"}
    entry_id = w.create(category="class")

    saved = w.alice.put(f"/api/v1/entries/{entry_id}/draft", json={"draft": klass, "draft_rev": 1})
    published = w.alice.post(f"/api/v1/entries/{entry_id}/publish")

    assert saved.status_code == 200, saved.text
    body = assert_problem(published, 422, "invalid")
    assert {
        "path": "features.0.effects.grants.0.name",
        "message": "Не довше 120 символів: зараз 130, скоротіть на 10",
        "code": "too_long",
    } in body["problems"]
