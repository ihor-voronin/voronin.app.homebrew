"""`GET /api/v1/catalog`: the anonymous first page, sign in for more, validation, names joined at query time, and the
catalog's rebuild at startup."""

import threading
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import get_args

import pytest
from authoring.fakes import FixedClock, at
from catalog.kind_facet_cases import CAROL, SEEDED, UNKNOWN_HANDLE, author_handles, resolved, seeded_rows
from fastapi.testclient import TestClient
from identity.identity_fakes import fake_deps, make_settings

from homebrew.catalog.api.router import Kind, Sort
from homebrew.catalog.application.service import PAGE_SIZE
from homebrew.catalog.domain.authors import HANDLE
from homebrew.catalog.domain.catalog import KINDS, SORTS, CatalogEntry, CatalogQuery
from homebrew.catalog.infrastructure.memory import InMemoryCatalogStore
from homebrew.catalog.infrastructure.postgres_catalog import POPULAR
from homebrew.db.migrate import default_directory as migrations_directory
from homebrew.identity.domain.user import IdProfile
from homebrew.main import create_app
from homebrew.shared.system_authors import OPEN_MATERIALS_SUB

ALICE = "sub-alice"


def entry(n: int, **changes: object) -> CatalogEntry:
    base = CatalogEntry(
        entry_id=f"hb-{n:010d}".translate(str.maketrans("01", "ab")),
        category="spell",
        name_uk=f"Закляття {n}",
        name_en=f"Spell {n}",
        facets={"level": 1, "school": "evocation"},
        author_sub=ALICE,
        show_author=True,
        latest_version=2,
        published_at=datetime(2026, 11, 1, tzinfo=UTC) + timedelta(minutes=n),
    )
    return replace(base, **changes)


class Site:
    def __init__(self, count: int = 1) -> None:
        deps = fake_deps(FixedClock(at(2026, 11, 30)))
        #: Who holds each entry in their library (the store's `library_count` counts all but the author).
        self.saves: dict[str, set[str]] = {}
        self.store = InMemoryCatalogStore(lambda entry_id: self.saves.get(entry_id, set()))
        deps.catalog_store = self.store
        self.app = create_app(make_settings(), deps=deps)
        self.auth = self.app.state.auth
        self.client = TestClient(self.app, base_url="https://testserver")
        self.sign_in(ALICE, "Аліса")  # the author exists; `client` itself stays anonymous until `login`
        for n in range(count):
            self.store.upsert(entry(n))

    def sign_in(self, sub: str, name: str) -> str:
        return self.auth.sign_in(IdProfile(sub, name, None, f"sid-{sub}"), "id-token")

    def login(self, sub: str = "sub-viewer", name: str = "Глядач") -> None:
        self.client.cookies.set("homebrew_session", self.sign_in(sub, name))

    def get(self, **params: object):
        return self.client.get("/api/v1/catalog", params={k: v for k, v in params.items() if v is not None})


def test_anonymous_first_page_has_items_total_and_pages() -> None:
    site = Site(count=PAGE_SIZE + 1)

    response = site.get()

    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    body = response.json()
    assert (body["page"], body["pages"], body["total"], len(body["items"])) == (1, 2, PAGE_SIZE + 1, PAGE_SIZE)
    first = body["items"][0]
    assert set(first) == {
        "id",
        "kind",
        "name_uk",
        "name_en",
        "line",
        "author",
        "author_handle",
        "version",
        "game_system",
        "added",
        "gives",
    }
    assert (first["kind"], first["version"], first["author"]) == ("spell", 2, "Аліса")
    assert HANDLE.fullmatch(first["author_handle"])
    assert first["game_system"] is None  # a user's entry has no system marker
    assert first["added"] is None  # nobody holds it
    assert first["gives"] is None  # a spell grants nothing


def test_an_open_material_result_names_its_game_system() -> None:
    site = Site(count=0)
    site.store.upsert(entry(1, game_system="a5e"))
    site.store.upsert(entry(2, game_system="5e-2014"))

    items = {item["name_uk"]: item["game_system"] for item in site.get().json()["items"]}

    assert items == {"Закляття 1": "a5e", "Закляття 2": "5e-2014"}


def test_anonymous_page_two_is_sign_in_required() -> None:
    site = Site(count=PAGE_SIZE + 1)

    response = site.get(page=2)

    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.headers["cache-control"] == "private, no-store"
    body = response.json()
    assert (body["code"], body["title"]) == ("sign_in_required", "Потрібно увійти")
    assert body["detail"] == "Увійдіть, щоб переглянути всі записи каталогу."
    assert body["instance"] == "/api/v1/catalog"


def test_signed_in_page_two_is_ok() -> None:
    site = Site(count=PAGE_SIZE + 1)
    site.login()

    response = site.get(page=2)

    assert response.status_code == 200
    assert (response.json()["page"], len(response.json()["items"])) == (2, 1)


@pytest.mark.parametrize("page", ["0", "-1", "abc", "1001", ""])
def test_bad_page_is_a_422_problem(page: str) -> None:
    site = Site()
    site.login()

    response = site.client.get("/api/v1/catalog", params={"page": page})

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "invalid"


def test_bad_page_is_422_for_anonymous_too() -> None:
    assert Site().get(page=1001).status_code == 422


@pytest.mark.parametrize("q", ["x" * 101, "a\x00b", "a\x07b", "a\x7fb"])
def test_bad_q_is_a_422_problem(q: str) -> None:
    response = Site().get(q=q)

    assert response.status_code == 422
    assert response.json()["code"] == "invalid"


def test_q_of_exactly_100_chars_and_padded_q_are_fine() -> None:
    site = Site()
    assert site.get(q="x" * 100).status_code == 200
    assert site.get(q=" " + "x" * 100 + " ").status_code == 200


def test_blank_q_is_no_query() -> None:
    site = Site(count=3)

    assert site.get(q="   ").json() == site.get().json()
    assert site.get(q="").json()["total"] == 3
    assert site.get(q="\t \n").json()["total"] == 3


def test_q_filters_by_name() -> None:
    site = Site(count=3)
    assert [item["name_uk"] for item in site.get(q="  Закляття 1 ").json()["items"]] == ["Закляття 1"]


def test_unknown_kind_is_422_and_known_kinds_filter() -> None:
    site = Site(count=2)
    site.store.upsert(entry(5, category="item", facets={"rarity": "rare"}, entry_id="hb-itemaaaaaa"))

    assert site.get(kind="monster").status_code == 422
    assert site.get(kind="rule").status_code == 422
    assert site.get(kind="item").json()["total"] == 1
    assert site.get(kind="spell").json()["total"] == 2


def test_level_only_with_spells_and_rarity_only_with_items() -> None:
    site = Site()

    assert site.get(level=1).status_code == 422  # no kind
    assert site.get(kind="item", level=1).status_code == 422
    assert site.get(kind="spell", rarity="rare").status_code == 422
    assert site.get(kind="spell", level=10).status_code == 422
    assert site.get(kind="spell", level=-1).status_code == 422
    assert site.get(kind="spell", level=1).json()["total"] == 1
    assert site.get(kind="spell", level=2).json()["total"] == 0
    assert site.get(kind="item", rarity="rare").json()["total"] == 0


def test_hidden_author_is_null() -> None:
    site = Site()
    site.store.upsert(entry(0, show_author=False))

    item = site.get().json()["items"][0]
    assert (item["author"], item["author_handle"]) == (None, None)


def test_unknown_author_is_null() -> None:
    site = Site()
    site.store.upsert(entry(0, author_sub="sub-gone"))

    item = site.get().json()["items"][0]
    assert (item["author"], item["author_handle"]) == (None, None)  # no name: nothing to group the entries under


def test_renamed_author_shows_the_new_name_without_a_catalog_refresh() -> None:
    site = Site()
    assert site.get().json()["items"][0]["author"] == "Аліса"

    site.sign_in(ALICE, "Аліса Нова")  # identity's user row is renamed; the catalog row is untouched

    assert site.get().json()["items"][0]["author"] == "Аліса Нова"


def test_names_are_asked_once_for_the_page() -> None:
    site = Site(count=5)
    site.store.upsert(entry(9, author_sub="sub-b"))
    asked: list[list[str]] = []
    original = site.app.state.catalog_names
    site.app.state.catalog_names = lambda subs: asked.append(sorted(subs)) or original(subs)

    site.get()

    assert asked == [[ALICE, "sub-b"]]


def test_no_names_are_asked_when_the_page_is_empty() -> None:
    site = Site(count=0)
    site.app.state.catalog_names = lambda subs: pytest.fail("asked")

    assert site.get().json()["items"] == []


def test_lines_follow_the_card_header() -> None:
    site = Site(count=0)
    site.store.upsert(entry(1, facets={"level": 1, "school": "evocation"}))
    site.store.upsert(entry(2, facets={"level": 0, "school": "illusion"}))
    site.store.upsert(entry(3, category="item", facets={"rarity": "very rare", "type": "ring"}))
    site.store.upsert(entry(4, category="species", facets={}))
    site.store.upsert(entry(5, category="item", facets={}))
    site.store.upsert(entry(6, facets={"level": 3}))

    lines = {item["name_uk"]: item["line"] for item in site.get().json()["items"]}

    assert lines == {
        "Закляття 1": "Закляття, 1-й рівень, втілення",
        "Закляття 2": "Закляття, замовляння, ілюзія",
        "Закляття 3": "Предмет, дуже рідкісний, перстень",
        "Закляття 4": "Вид",
        "Закляття 5": "Предмет",
        "Закляття 6": "Закляття, 3-й рівень",
    }


def test_line_words_are_the_cards_words() -> None:
    from homebrew.cards.domain import facts
    from homebrew.catalog.api import lines

    assert lines.KIND_UK == facts.CATEGORY_UK
    assert lines.SCHOOLS == facts.SCHOOLS
    assert lines.RARITIES == facts.RARITIES


def test_without_a_store_the_catalog_is_unavailable() -> None:
    app = create_app(make_settings(), deps=fake_deps())

    response = TestClient(app, base_url="https://testserver").get("/api/v1/catalog")

    assert response.status_code == 503
    assert response.json()["code"] == "unavailable"


# --- the startup rebuild ---------------------------------------------------------------------------------------------


def reconciling(*, reconcile: bool = True):
    deps = fake_deps(FixedClock(at(2026, 11, 30)))
    deps.catalog_store = InMemoryCatalogStore()
    deps.reconcile_catalog = reconcile
    return create_app(make_settings(), deps=deps), deps.catalog_store


def test_startup_reconciles_the_catalog() -> None:
    app, store = reconciling()
    store.upsert(entry(1))  # not public in authoring: removed by the reconcile

    with TestClient(app):
        assert wait_for(store.is_empty)


def test_startup_does_not_reconcile_unless_asked() -> None:
    app, store = reconciling(reconcile=False)
    store.upsert(entry(1))

    with TestClient(app):
        pass

    assert not store.is_empty()


def wait_for(condition, seconds: float = 5.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.01)
    return False


def test_a_failing_reconcile_does_not_stop_the_app(monkeypatch: pytest.MonkeyPatch, caplog) -> None:
    app, _ = reconciling()
    reported: list[BaseException] = []
    monkeypatch.setattr("homebrew.main.report_unhandled", reported.append)

    def broken() -> int:
        raise RuntimeError("database down")

    monkeypatch.setattr(app.state.catalog, "reconcile", broken)

    with TestClient(app) as client:
        assert wait_for(lambda: reported)
        assert client.get("/healthz").status_code == 200
        assert client.get("/api/v1/catalog").status_code == 200

    assert [str(error) for error in reported] == ["database down"]
    assert "catalog reconcile failed" in caplog.text


def test_the_app_is_ready_while_the_reconcile_still_runs(monkeypatch: pytest.MonkeyPatch, caplog) -> None:
    caplog.set_level("INFO", logger="homebrew.main")
    app, store = reconciling()
    store.upsert(entry(1))  # stale: the slow reconcile will remove it
    release = threading.Event()
    original = app.state.catalog.reconcile

    def slow() -> int:
        assert release.wait(10)
        return original()

    monkeypatch.setattr(app.state.catalog, "reconcile", slow)

    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200
        assert client.get("/api/v1/catalog").json()["total"] == 1  # served while it runs
        release.set()
        assert wait_for(store.is_empty)
        assert wait_for(lambda: "catalog reconciled: 0 public entries" in caplog.text)


def test_shutdown_during_a_running_reconcile_is_clean(monkeypatch: pytest.MonkeyPatch, caplog) -> None:
    app, _ = reconciling()
    started, release = threading.Event(), threading.Event()
    reported: list[BaseException] = []
    monkeypatch.setattr("homebrew.main.report_unhandled", reported.append)

    def stuck() -> int:
        started.set()
        release.wait(10)
        return 0

    monkeypatch.setattr(app.state.catalog, "reconcile", stuck)

    with TestClient(app):
        assert started.wait(5)
    # leaving the block (shutdown) did not wait for the thread, nor fail, nor report
    release.set()

    assert reported == []
    assert "catalog reconcile failed" not in caplog.text


# --- session edge cases, wildcards, headers --------------------------------------------------------------------------


def test_garbage_cookie_is_anonymous() -> None:
    site = Site(count=PAGE_SIZE + 1)
    site.client.cookies.set("homebrew_session", "garbage")

    assert site.get().status_code == 200
    assert site.get(page=2).status_code == 401


def test_expired_session_is_anonymous() -> None:
    site = Site(count=PAGE_SIZE + 1)
    site.login()
    assert site.get(page=2).status_code == 200

    site.app.state.clock.current += timedelta(days=365)

    assert site.get().status_code == 200
    assert site.get(page=2).status_code == 401


@pytest.mark.parametrize("q", ["%", "_", "\\", "%%", r"\%"])
def test_wildcard_q_does_not_match_everything_or_fail(q: str) -> None:
    site = Site(count=3)

    response = site.get(q=q)

    assert response.status_code == 200
    assert response.json()["total"] == 0


def test_unknown_rarity_is_422() -> None:
    site = Site()
    assert site.get(kind="item", rarity="foo").status_code == 422
    assert site.get(kind="item", rarity="Very Rare").json()["total"] == 0


@pytest.mark.parametrize(
    "params",
    [{}, {"page": 2}, {"page": 0}, {"page": "abc"}, {"kind": "monster"}, {"q": "x" * 101}, {"level": 1}, {"q": "a\0"}],
)
def test_every_answer_is_never_cached(params: dict) -> None:
    response = Site(count=PAGE_SIZE + 1).get(**params)

    assert response.headers["cache-control"] == "private, no-store"


# --- description search, sorts, «додали N» ---------------------------------------------------------------------------


def test_added_is_shown_from_five_players_and_the_author_does_not_count() -> None:
    site = Site(count=1)
    first = entry(0).entry_id
    site.saves[first] = {ALICE, "sub-1", "sub-2", "sub-3", "sub-4"}  # the author and four players
    site.store.recount(first)
    assert site.get().json()["items"][0]["added"] is None

    site.saves[first].add("sub-5")
    site.store.recount(first)
    assert site.get().json()["items"][0]["added"] == 5


def test_popular_sort_puts_the_most_held_first_and_ties_newest_first() -> None:
    site = Site(count=4)  # entry 3 is the newest
    held = {1: 7, 2: 2}
    for n, players in held.items():
        site.saves[entry(n).entry_id] = {f"sub-{k}" for k in range(players)}
    site.store.recount_all()

    names = [item["name_uk"] for item in site.get(sort="popular").json()["items"]]

    assert names == ["Закляття 1", "Закляття 3", "Закляття 2", "Закляття 0"]  # 2 players: as none
    assert [item["added"] for item in site.get(sort="popular").json()["items"]] == [7, None, None, None]


def test_name_sort_follows_the_ukrainian_alphabet() -> None:
    site = Site(count=0)
    names = ["Йод", "Їжак", "Іній", "Єва", "Ешка", "Дуб", "Ґава", "Гуска", "В'язень", "Абетка"]
    for n, name in enumerate(names):
        site.store.upsert(entry(n, name_uk=name))

    found = [item["name_uk"] for item in site.get(sort="name").json()["items"]]

    assert found == ["Абетка", "В'язень", "Гуска", "Ґава", "Дуб", "Ешка", "Єва", "Іній", "Їжак", "Йод"]


def test_in_text_searches_descriptions_too_with_name_matches_first() -> None:
    site = Site(count=0)
    site.store.upsert(entry(1, name_uk="Полум'яний меч", text_uk="Клинок горить."))
    site.store.upsert(entry(2, name_uk="Крижаний щит", text_uk="Щит, що гасить полум'я."))  # newer

    assert [item["name_uk"] for item in site.get(q="полум'я").json()["items"]] == ["Полум'яний меч"]
    found = [item["name_uk"] for item in site.get(q="полум'я", in_text=1).json()["items"]]
    assert found == ["Полум'яний меч", "Крижаний щит"]
    assert site.get(q="гасить", in_text="true").json()["total"] == 1
    assert site.get(q="гасить", in_text=0).json()["total"] == 0


@pytest.mark.parametrize("params", [{"sort": "rating"}, {"sort": ""}, {"in_text": "maybe"}])
def test_unknown_sort_or_toggle_is_422(params: dict) -> None:
    response = Site().get(**params)
    assert response.status_code == 422
    assert response.headers["cache-control"] == "private, no-store"


def test_the_api_sorts_are_the_domains() -> None:
    assert get_args(Sort) == SORTS


def test_the_api_kinds_are_the_domains() -> None:
    assert get_args(Kind) == KINDS


# --- `GET /api/v1/catalog/kinds`: «Що є в каталозі» on the home page -------------------------------------------------


def test_kinds_are_what_the_anonymous_catalog_lists_for_each_kind() -> None:
    site = Site(count=3)  # three spells
    site.store.upsert(entry(10, category="item", facets={"rarity": "rare"}))
    site.store.upsert(entry(11, category="class", facets={}))

    response = site.client.get("/api/v1/catalog/kinds")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=300"  # the same for everyone: cached 5 minutes
    kinds = response.json()["kinds"]
    assert [row["kind"] for row in kinds] == list(KINDS)
    assert {row["kind"]: row["count"] for row in kinds} == {
        "class": 1,
        "subclass": 0,
        "species": 0,
        "background": 0,
        "feat": 0,
        "optionalfeature": 0,
        "spell": 3,
        "item": 1,
    }
    for row in kinds:
        assert row["count"] == site.get(kind=row["kind"]).json()["total"]


def test_kinds_are_the_same_for_a_signed_in_visitor() -> None:
    site = Site(count=PAGE_SIZE + 1)
    anonymous = site.client.get("/api/v1/catalog/kinds").json()
    site.login()

    assert site.client.get("/api/v1/catalog/kinds").json() == anonymous
    assert {row["kind"]: row["count"] for row in anonymous["kinds"]}["spell"] == PAGE_SIZE + 1


def test_a_failing_count_is_never_cached() -> None:
    class Broken:
        def kinds(self) -> list[tuple[str, int]]:
            raise RuntimeError("database down")

    app = create_app(make_settings(), deps=fake_deps())
    app.state.catalog = Broken()

    response = TestClient(app, base_url="https://testserver", raise_server_exceptions=False).get(
        "/api/v1/catalog/kinds"
    )

    assert response.status_code == 500
    assert "no-store" in response.headers["cache-control"]
    assert "public" not in response.headers["cache-control"]


def test_without_a_store_the_kinds_are_unavailable() -> None:
    app = create_app(make_settings(), deps=fake_deps())

    response = TestClient(app, base_url="https://testserver").get("/api/v1/catalog/kinds")

    assert response.status_code == 503
    assert response.json()["code"] == "unavailable"
    assert response.headers["cache-control"] == "private, no-store"


def test_the_popular_index_is_on_the_very_expression_the_query_orders_by() -> None:
    migration = (migrations_directory() / "0007_catalog_search_popular.sql").read_text(encoding="utf-8")
    assert f"{POPULAR} DESC, published_at DESC, entry_id DESC" in migration


# --- effect facets (spec 2026-12-02-granted-effects §5.1, §5.3) ------------------------------------------------------

WAND = {
    "rarity": "rare",
    "type": "wand",
    "coverage": "full",
    "effects": ["action", "spell"],
    "tags": ["charges", "spells"],
    "spells": ["fireball"],
    "attunement": True,
    "charges": True,
    "base": "other",
    "gives": {
        "grants": [{"type": "spell", "spell": {"name_en": "Fireball"}}, {"type": "action", "name": "Іскра"}],
        "more": 1,
        "charges": {"max": 7, "on": "dawn"},
    },
}
PLATE = {
    "rarity": "uncommon",
    "type": "armor",
    "coverage": "partial",
    "effects": ["defense"],
    "tags": ["protection"],
    "spells": [],
    "attunement": False,
    "charges": False,
    "magic_bonus": 1,
    "base": "armor",
    "base_key": "plate",
    "gives": {"grants": [{"type": "defense", "mode": "resistance", "damage": ["fire"]}], "more": 0},
}
TOUGH = {"coverage": "none", "effects": [], "tags": [], "spells": []}


def effect_site() -> Site:
    site = Site(count=1)  # a spell: no effect facets
    site.store.upsert(entry(1, category="item", name_uk="Жезл", facets=WAND))
    site.store.upsert(entry(2, category="item", name_uk="Лати", facets=PLATE))
    site.store.upsert(entry(3, category="feat", name_uk="Витривалий", facets=TOUGH))
    return site


def found(site: Site, **params: object) -> list[str]:
    response = site.get(**params)
    assert response.status_code == 200, response.json()
    return [item["name_uk"] for item in response.json()["items"]]


def test_effect_filters_per_kind() -> None:
    site = effect_site()

    assert found(site, effect="spell") == ["Жезл"]
    assert found(site, coverage="none") == ["Витривалий"]  # «лише текст»; a spell never matches
    assert found(site, tag="protection") == ["Лати"]
    assert found(site, spell="Fireball") == ["Жезл"]  # a book spell by its English name, any case
    assert found(site, kind="item", attunement=1) == ["Жезл"]
    assert found(site, kind="item", attunement=0, charges=0) == ["Лати"]
    assert found(site, kind="item", magic_bonus=1, base="armor") == ["Лати"]
    assert found(site, kind="item", charges=1, coverage="partial") == []
    assert found(site, kind="feat", effect="spell") == []
    assert found(site, kind="item", effect="") == ["Лати", "Жезл"]  # blank: no filter


def test_a_row_says_what_it_gives() -> None:
    items = {item["name_uk"]: item for item in effect_site().get().json()["items"]}

    assert items["Жезл"]["gives"] == {
        "coverage": "full",
        "grants": WAND["gives"]["grants"],
        "more": 1,
        "charges": {"max": 7, "on": "dawn"},
        "base": "other",
        "base_key": None,
        "magic_bonus": None,
    }
    assert items["Лати"]["gives"]["coverage"] == "partial"
    assert (items["Лати"]["gives"]["base_key"], items["Лати"]["gives"]["magic_bonus"]) == ("plate", 1)
    assert items["Витривалий"]["gives"] is None  # «лише текст»: no badge, no chips
    assert items["Закляття 0"]["gives"] is None


@pytest.mark.parametrize(
    "params",
    [
        {"effect": "flight"},
        {"coverage": "maybe"},
        {"tag": "curse"},
        {"tag": "рух"},
        {"kind": "item", "attunement": "yes"},
        {"kind": "item", "charges": "2"},
        {"kind": "item", "magic_bonus": "4"},
        {"kind": "item", "magic_bonus": "+1"},
        {"kind": "item", "base": "boots"},
        {"spell": "hb-short"},
        {"spell": "<script>"},
        {"spell": "x" * 81},  # FastAPI's own 422, the same problem
        {"kind": "spell", "effect": "sense"},  # a spell grants nothing
        {"kind": "spell", "coverage": "none"},
        {"kind": "feat", "attunement": "1"},  # an item's filter on another kind
        {"kind": "species", "magic_bonus": "1"},
        {"attunement": "1"},  # an item's filter without a kind
        {"base": "armor"},
    ],
)
def test_an_unknown_effect_filter_or_one_the_kind_does_not_take_is_422(params: dict) -> None:
    response = effect_site().get(**params)

    assert response.status_code == 422
    assert response.json()["code"] == "invalid"
    assert response.headers["cache-control"] == "private, no-store"


def test_the_facets_index_is_in_migration_0008() -> None:
    migration = (migrations_directory() / "0008_catalog_effect_facets.sql").read_text(encoding="utf-8")
    assert "USING gin (facets jsonb_path_ops)" in migration


@pytest.mark.parametrize(
    ("charges", "expected"),
    [
        ({"max": "seven", "on": "dawn"}, {"max": None, "on": "dawn"}),
        ({"max": 3, "on": 5}, {"max": 3, "on": None}),
        ({"max": True, "on": None}, None),
        ("7", None),
        ([7], None),
    ],
)
def test_bad_stored_charges_are_left_out_never_a_500(charges: object, expected: object) -> None:
    site = Site(count=0)
    bad = WAND | {"gives": WAND["gives"] | {"charges": charges, "more": "1"}, "magic_bonus": "1", "base_key": 3}
    site.store.upsert(entry(1, category="item", name_uk="Жезл", facets=bad))

    response = site.get()

    assert response.status_code == 200
    [item] = response.json()["items"]
    assert item["gives"]["charges"] == expected
    assert (item["gives"]["more"], item["gives"]["magic_bonus"], item["gives"]["base_key"]) == (0, None, None)


# --- the kind filters, source and system (plan 2026-12-02-catalog-facets, Task 1) ------------------------------------


def kind_site() -> Site:
    site = Site(count=0)
    for seeded in seeded_rows():
        site.store.upsert(seeded)
    return site


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"kind": "spell", "school": "evocation"}, ["Моя іскра", "Вогняна куля"]),
        ({"kind": "spell", "class": "wizard"}, ["Виявлення магії", "Вогняна куля"]),  # a spell's lists
        ({"kind": "spell", "ritual": "1"}, ["Виявлення магії"]),
        ({"kind": "spell", "ritual": "0", "concentration": "1"}, ["Моя іскра"]),
        ({"kind": "item", "type": "ring"}, ["Перстень захисту"]),
        ({"kind": "subclass", "class": "barbarian"}, ["Шлях берсерка"]),  # a subclass's class
        ({"kind": "subclass", "class": "homebrew/class/hb-aaaaaaaaaa"}, ["Мисливець тіней"]),
        ({"kind": "species", "subrace": "sub"}, ["Лісовий ельф"]),
        ({"kind": "species", "size": "medium", "speed": "30"}, ["Ельф"]),
        ({"kind": "feat", "prerequisite": "1"}, ["Важкоброньований"]),
        ({"kind": "feat", "prerequisite": "0"}, ["Пильний"]),
        ({"kind": "optionalfeature", "feature_type": "eldritch invocation"}, ["Агонізуючий вибух"]),
        ({"system": "a5e"}, ["Виявлення магії"]),
        ({"kind": "item", "source": "players"}, ["Лати світанку"]),
        ({"kind": "spell", "source": "open", "system": "5e-2014"}, ["Вогняна куля"]),
        ({"kind": "spell", "school": ""}, ["Моя іскра", "Виявлення магії", "Вогняна куля"]),  # blank: no filter
        ({"kind": "spell", "cast": "bonus"}, ["Моя іскра"]),
        ({"kind": "spell", "cast": "action", "ritual": "1"}, ["Виявлення магії"]),
        ({"kind": "background", "skill": "history"}, ["Мудрець"]),
        ({"kind": "background", "skill": "insight", "source": "players"}, ["Нічний перевізник"]),
        ({"kind": "feat", "ability": "str"}, ["Важкоброньований"]),
        ({"kind": "species", "darkvision": "1"}, ["Ельф"]),
        ({"kind": "species", "darkvision": "0", "speed": "35"}, ["Лісовий ельф"]),
    ],
)
def test_kind_filters(params: dict, expected: list[str]) -> None:
    assert found(kind_site(), **params) == expected


def test_counts_of_the_seeded_catalog() -> None:
    site = kind_site()

    def total(**params: object) -> int:
        response = site.get(**params)
        assert response.status_code == 200, response.json()
        return response.json()["total"]

    assert total() == len(SEEDED)
    assert total(source="open") + total(source="players") == len(SEEDED)
    assert total(system="5e-2014") + total(system="a5e") + total(system="5e-2024") == len(SEEDED)
    assert total(system="5e-2014", source="players") == len([s for s in SEEDED if s.system is None])
    assert total(kind="spell", ritual=1) + total(kind="spell", ritual=0) == total(kind="spell") == 3
    assert total(kind="spell", concentration=1) + total(kind="spell", concentration=0) == 3
    assert total(kind="species", subrace="base") + total(kind="species", subrace="sub") == total(kind="species") == 2
    assert total(kind="feat", prerequisite=1) + total(kind="feat", prerequisite=0) == total(kind="feat") == 2
    casts = ("action", "bonus", "reaction", "longer", "other")
    assert sum(total(kind="spell", cast=cast) for cast in casts) == total(kind="spell") == 3
    assert total(kind="species", darkvision=1) + total(kind="species", darkvision=0) == total(kind="species")
    assert total(kind="background", skill="insight") + total(kind="background", skill="history") == 2


@pytest.mark.parametrize(
    "params",
    [
        {"kind": "spell", "school": "pyromancy"},
        {"kind": "spell", "school": "Evocation"},  # the key, as the page sends it
        {"kind": "spell", "class": "witch"},
        {"kind": "spell", "class": "homebrew/class/hb-short"},
        {"kind": "spell", "ritual": "yes"},
        {"kind": "spell", "concentration": "2"},
        {"kind": "item", "type": "boots"},
        {"kind": "species", "subrace": "half"},
        {"kind": "species", "size": "big"},
        {"kind": "species", "speed": "fast"},
        {"kind": "species", "speed": "121"},
        {"kind": "species", "speed": "-5"},
        {"kind": "species", "speed": "030"},
        {"kind": "feat", "prerequisite": "true"},
        {"kind": "optionalfeature", "feature_type": "spell"},
        {"kind": "spell", "cast": "ritual"},
        {"kind": "spell", "cast": "Action"},
        {"kind": "spell", "cast": "1 дія"},
        {"kind": "background", "skill": "juggling"},
        {"kind": "background", "skill": "sleight of hand"},
        {"kind": "feat", "ability": "strength"},
        {"kind": "feat", "ability": "any"},
        {"kind": "species", "darkvision": "60"},
        {"kind": "species", "darkvision": "true"},
        {"source": "homebrew"},
        {"system": "5e"},
        {"system": "pf2e", "kind": "spell"},
        # a filter of another kind, or without a kind
        {"kind": "item", "school": "evocation"},
        {"kind": "spell", "type": "ring"},
        {"kind": "class", "class": "wizard"},
        {"kind": "feat", "subrace": "base"},
        {"kind": "species", "prerequisite": "1"},
        {"kind": "spell", "feature_type": "maneuver"},
        {"kind": "background", "size": "medium"},
        {"kind": "item", "cast": "action"},
        {"kind": "feat", "skill": "history"},
        {"kind": "species", "skill": "history"},
        {"kind": "background", "ability": "str"},
        {"kind": "item", "ability": "str"},
        {"kind": "feat", "darkvision": "1"},
        {"kind": "subclass", "darkvision": "1"},
        {"cast": "action"},
        {"skill": "history"},
        {"ability": "str"},
        {"darkvision": "1"},
        {"school": "evocation"},
        {"class": "wizard"},
        {"type": "ring"},
        {"speed": "30"},
    ],
)
def test_an_unknown_kind_filter_value_or_one_the_kind_does_not_take_is_422(params: dict) -> None:
    response = kind_site().get(**params)

    assert response.status_code == 422, response.json()
    assert response.json()["code"] == "invalid"
    assert response.headers["cache-control"] == "private, no-store"


def test_the_item_line_is_rarity_type_and_base() -> None:
    site = Site(count=0)
    site.store.upsert(entry(1, category="item", facets={"rarity": "rare", "type": "ring"}))
    site.store.upsert(entry(2, category="item", facets={"rarity": "uncommon", "type": "armor", "base": "armor"}))
    site.store.upsert(entry(3, category="item", facets={"rarity": "rare", "type": "wondrous item", "base": "weapon"}))
    site.store.upsert(entry(4, category="item", facets={"type": "wand", "base": "other"}))
    site.store.upsert(entry(5, category="item", facets={"base": "shield"}))

    lines = {item["name_uk"]: item["line"] for item in site.get().json()["items"]}

    assert lines == {
        "Закляття 1": "Предмет, рідкісний, перстень",
        "Закляття 2": "Предмет, незвичайний, обладунок",  # the base says what the type says: once
        "Закляття 3": "Предмет, рідкісний, дивовижний предмет, зброя",
        "Закляття 4": "Предмет, паличка",  # «other»: no word
        "Закляття 5": "Предмет, щит",
    }


def test_item_line_words_are_the_cards_words() -> None:
    from homebrew.cards.domain import facts
    from homebrew.catalog.api import lines

    assert lines.ITEM_TYPES == facts.ITEM_TYPES
    assert lines.BASE_KINDS == facts.BASE_KINDS


# --- the author's handle (plan 2026-12-02-catalog-facets, Task 3, decision D3 as re-ruled) --------------------------

#: A well-shaped handle, the base of the wrong shapes.
SAMPLE = "aqwwsjyrioa"


def handles(site: Site, **params: object) -> dict[str, str | None]:
    response = site.get(**params)
    assert response.status_code == 200, response.json()
    return {item["name_uk"]: item["author_handle"] for item in response.json()["items"]}


def handles_of(site: Site) -> dict[str, str]:
    """`sub` → the handle the store gave that author (`kind_facet_cases.author_handles` checks them)."""
    return author_handles(site.store.search(CatalogQuery(), 1000).items)


def test_an_item_carries_its_authors_handle_only_when_the_author_is_shown() -> None:
    site = kind_site()
    by_author = handles_of(site)
    found_handles = handles(site)

    assert found_handles["Моя іскра"] == by_author[ALICE]
    assert (
        found_handles["Вогняна куля"] is None
    )  # the open materials: «source=open» covers them, a link would filter nothing
    assert found_handles["Тіньовий клинок"] is None  # Alice hides her name on this one
    assert found_handles["Мовчазний орден"] is None  # Carol hides hers everywhere
    assert {value for value in found_handles.values() if value} == {by_author[ALICE]}


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"author": ALICE, "kind": "spell"}, ["Моя іскра"]),  # the case names the author; the test puts the handle
        ({"author": ALICE, "kind": "class"}, []),  # her hidden entry never matches
        ({"author": ALICE, "kind": "item", "source": "players"}, ["Лати світанку"]),
        ({"author": OPEN_MATERIALS_SUB, "kind": "spell", "ritual": "1"}, ["Виявлення магії"]),
        ({"author": CAROL}, []),  # everything hidden: she has no handle to find
        ({"author": UNKNOWN_HANDLE}, []),  # unknown: 200 and nothing, handles are not enumerable
        ({"author": UNKNOWN_HANDLE, "kind": "feat"}, []),
        ({"author": "", "kind": "class"}, ["Мовчазний орден", "Тіньовий клинок"]),  # blank: no filter
    ],
)
def test_the_author_filter(params: dict, expected: list[str]) -> None:
    site = kind_site()
    assert found(site, **resolved(params, handles_of(site))) == expected


def test_the_author_filter_finds_every_shown_entry_of_theirs_and_nothing_else() -> None:
    site = kind_site()
    alice = handles_of(site)[ALICE]
    mine = [s.name for s in reversed(SEEDED) if s.author == ALICE and s.show]

    assert found(site, author=alice) == mine
    assert set(handles(site, author=alice).values()) == {alice}


def test_handles_are_stable_and_random_per_site() -> None:
    """The same store keeps a handle; another store (another database) gives the same author another one."""
    first, second = kind_site(), kind_site()

    assert handles(first) == handles(first)
    assert handles_of(first)[ALICE] != handles_of(second)[ALICE]


@pytest.mark.parametrize(
    "value",
    [
        ALICE,  # the raw sub is never a handle
        "a",
        SAMPLE[:-1],
        SAMPLE + "a",
        SAMPLE.upper(),
        "b" + SAMPLE[1:],
        "aqwwsjyrio1",
        "aqwwsjyrio=",
        "a" + "x" * 20,
    ],
)
def test_an_author_value_of_the_wrong_shape_is_422(value: str) -> None:
    response = kind_site().get(author=value)

    assert response.status_code == 422, response.json()
    assert response.json()["code"] == "invalid"
    assert "автор" in response.json()["detail"]
    assert ALICE not in response.text


def test_no_response_tells_an_authors_sub() -> None:
    """Shown, hidden, the open materials' author: no item, filter, count or error names a raw `sub`."""
    site = kind_site()
    site.login()
    by_author = handles_of(site)
    subs = {s.author for s in SEEDED}
    requests = [
        {},
        {"page": 2},
        {"kind": "class"},
        {"author": by_author[ALICE]},
        {"author": by_author[OPEN_MATERIALS_SUB]},
        {"author": UNKNOWN_HANDLE},
        {"author": ALICE},
        {"author": CAROL},
        {"kind": "class", "author": by_author[ALICE]},
        {"q": "клинок"},
        {"sort": "name"},
    ]
    bodies = [site.get(**params).text for params in requests]
    bodies.append(site.client.get("/api/v1/catalog/kinds").text)

    assert {ALICE, CAROL, OPEN_MATERIALS_SUB} <= subs
    for body in bodies:
        assert not [sub for sub in subs if sub in body], body
