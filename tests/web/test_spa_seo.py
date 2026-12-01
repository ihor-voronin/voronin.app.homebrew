"""SEO of the public catalog: `/catalog` and public cards are indexable, the sitemap lists them."""

import html
import json
import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from authoring.fakes import FixedClock, at
from fastapi import FastAPI
from fastapi.testclient import TestClient
from identity.identity_fakes import fake_deps, make_settings

from homebrew.catalog.infrastructure.memory import InMemoryCatalogStore
from homebrew.identity.domain.user import IdProfile
from homebrew.main import Deps, create_app
from homebrew.web import spa

BASE = "https://testserver"
FIXTURES = Path(__file__).parent.parent / "authoring" / "fixtures"
PUBLIC = "https://homebrew.voronin.app"
INDEX = (
    '<!doctype html><html lang="uk"><head><meta charset="utf-8">'
    "<!--app-head--><title>dev</title><!--/app-head-->"
    '</head><body><div id="root"></div></body></html>'
)


class World:
    def __init__(self, dist: Path) -> None:
        self.deps: Deps = fake_deps(FixedClock(at(2026, 11, 30)))
        self.deps.catalog_store = InMemoryCatalogStore()
        self.app = create_app(make_settings(HOMEBREW_SPA_DIST=str(dist)), deps=self.deps)
        self.anon = TestClient(self.app, base_url=BASE, raise_server_exceptions=False)
        token = self.app.state.auth.sign_in(IdProfile("sub-alice", "Аліса", None, "sid"), "id-token")
        self.alice = TestClient(self.app, base_url=BASE, raise_server_exceptions=False)
        self.alice.cookies.set("homebrew_session", token)

    def entry(self, visibility: str, *, publish: bool = True) -> str:
        draft = json.loads((FIXTURES / "spell.json").read_text(encoding="utf-8"))
        entry_id = self.alice.post("/api/v1/entries", json={"category": "spell", "draft": draft}).json()["id"]
        if publish:
            assert self.alice.post(f"/api/v1/entries/{entry_id}/publish").status_code == 200
        body = {"visibility": visibility, "show_author": True}
        assert self.alice.put(f"/api/v1/entries/{entry_id}/sharing", json=body).status_code == 200
        return entry_id


@pytest.fixture
def w(tmp_path: Path) -> World:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text(INDEX, encoding="utf-8")
    return World(tmp_path)


def robots(response) -> str | None:
    found = re.search(r'<meta name="robots" content="([^"]*)"', response.text)
    return html.unescape(found.group(1)) if found else None


def locs(response) -> list[str]:
    return re.findall(r"<loc>(.*?)</loc>", response.text)


def test_catalog_is_indexable(w: World) -> None:
    response = w.anon.get("/catalog")

    assert response.status_code == 200
    assert robots(response) is None
    assert "x-robots-tag" not in response.headers
    assert "<title>Каталог homebrew для D&amp;D 5e</title>" in response.text
    assert f'<link rel="canonical" href="{PUBLIC}/catalog">' in response.text
    assert re.search(r'<meta name="description" content="[^"]{80,}"', response.text)


@pytest.mark.parametrize(
    "query",
    [
        "q=x",
        "page=2",
        "kind=spell&q=",
        "sort=popular",
        "q=x&in_text=1",
        "kind=item&effect=sense&charges=1",
        "anything",
    ],
)
def test_catalog_with_a_query_is_noindex_follow_and_canonical(w: World, query: str) -> None:
    response = w.anon.get(f"/catalog?{query}")

    assert response.status_code == 200
    assert robots(response) == "noindex, follow"
    assert response.headers["x-robots-tag"] == "noindex, follow"
    assert f'<link rel="canonical" href="{PUBLIC}/catalog">' in response.text


def test_public_card_is_indexable(w: World) -> None:
    entry_id = w.entry("public")

    response = w.anon.get(f"/e/{entry_id}")

    assert response.status_code == 200
    assert robots(response) is None
    assert "x-robots-tag" not in response.headers
    assert f'<link rel="canonical" href="{PUBLIC}/e/{entry_id}">' in response.text


@pytest.mark.parametrize("visibility", ["link", "private"])
def test_link_and_private_cards_stay_noindex(w: World, visibility: str) -> None:
    entry_id = w.entry(visibility)

    response = w.alice.get(f"/e/{entry_id}")

    assert response.status_code == 200
    assert robots(response) == "noindex, nofollow"
    assert "noindex" in response.headers["x-robots-tag"]


def test_a_card_that_stops_being_public_is_noindex_again(w: World) -> None:
    entry_id = w.entry("public")
    assert robots(w.anon.get(f"/e/{entry_id}")) is None

    w.alice.put(f"/api/v1/entries/{entry_id}/sharing", json={"visibility": "link", "show_author": True})

    assert robots(w.anon.get(f"/e/{entry_id}")) == "noindex, nofollow"


def test_sitemap_lists_landing_catalog_and_public_cards_only(w: World) -> None:
    public_id = w.entry("public")
    w.entry("link")
    w.entry("private")

    response = w.anon.get("/sitemap.xml")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/xml")
    assert response.headers["cache-control"] == "public, max-age=3600"
    assert locs(response) == [f"{PUBLIC}/", f"{PUBLIC}/catalog", f"{PUBLIC}/licenses", f"{PUBLIC}/e/{public_id}"]
    assert "<lastmod>2026-11-30</lastmod>" in response.text


def test_sitemap_without_cards_has_the_static_pages(w: World) -> None:
    assert locs(w.anon.get("/sitemap.xml")) == [f"{PUBLIC}/", f"{PUBLIC}/catalog", f"{PUBLIC}/licenses"]


class FakeSource:
    """`n` public entries, newest first, without a store: only what a big catalog needs."""

    def __init__(self, n: int) -> None:
        self.n = n
        self.calls: list[tuple[int, int]] = []

    def __call__(self, offset: int, limit: int) -> list[tuple[str, datetime]]:
        self.calls.append((offset, limit))
        return [(f"hb-{i:010d}", datetime(2026, 1, 1, tzinfo=UTC)) for i in range(offset, min(self.n, offset + limit))]


def big(tmp_path: Path, n: int) -> tuple[TestClient, FakeSource]:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text(INDEX, encoding="utf-8")
    site = FastAPI()
    source = FakeSource(n)
    spa.install_spa(site, make_settings(HOMEBREW_SPA_DIST=str(tmp_path)), lambda request, entry_id: None, source)
    return TestClient(site, base_url=BASE), source


def test_over_fifty_thousand_urls_make_a_sitemap_index(tmp_path: Path) -> None:
    client, _ = big(tmp_path, 120_000)

    index = client.get("/sitemap.xml")

    assert "<sitemapindex" in index.text
    assert locs(index) == [f"{PUBLIC}/sitemap-{n}.xml" for n in (1, 2, 3)]
    first, last = client.get("/sitemap-1.xml"), client.get("/sitemap-3.xml")
    assert len(locs(first)) == 50_000
    assert locs(first)[:3] == [f"{PUBLIC}/", f"{PUBLIC}/catalog", f"{PUBLIC}/licenses"]
    assert len(locs(last)) == 120_000 - 2 * 49_997
    assert client.get("/sitemap-4.xml").status_code == 404
    assert client.get("/sitemap-0.xml").status_code == 404
    for name in ("99999999999999999999999", "1001", "abc", "-1", "%D9%A1"):  # never a huge offset or a 500
        assert client.get(f"/sitemap-{name}.xml").status_code == 404, name
    assert client.head("/sitemap-1.xml").status_code == 200
    assert client.head("/sitemap.xml").status_code == 200


def test_exactly_one_full_file_is_not_an_index(tmp_path: Path) -> None:
    client, _ = big(tmp_path, 49_997)

    response = client.get("/sitemap.xml")

    assert "<urlset" in response.text
    assert len(locs(response)) == 50_000
