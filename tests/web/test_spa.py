"""The SPA's server side: index.html per route with its head, assets, robots/sitemap and the brand's status pages.

The tests use a tiny fixture `dist/`, never a real build."""

import html
import json
import re
from pathlib import Path

import pytest
from authoring.fakes import FixedClock, at
from fastapi.testclient import TestClient
from identity.identity_fakes import fake_deps, make_settings

from homebrew.identity.domain.user import IdProfile
from homebrew.main import Deps, create_app

BASE = "https://testserver"
FIXTURES = Path(__file__).parent.parent / "authoring" / "fixtures"
PUBLIC = "https://homebrew.voronin.app"
INDEX = (
    '<!doctype html><html lang="uk"><head><meta charset="utf-8">'
    "<!--app-head--><title>dev</title><!--/app-head-->"
    '<script type="module" src="/assets/app-abc123.js"></script></head>'
    '<body><div id="root"></div></body></html>'
)


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    (tmp_path / "assets" / "brand").mkdir(parents=True)
    (tmp_path / "index.html").write_text(INDEX, encoding="utf-8")
    (tmp_path / "assets" / "app-abc123.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "assets" / "brand" / "og.png").write_bytes(b"\x89PNG fake")
    (tmp_path / "secret.txt").write_text("not for the web", encoding="utf-8")
    return tmp_path


class World:
    def __init__(self, dist: Path, **env: str) -> None:
        self.deps: Deps = fake_deps(FixedClock(at(2026, 11, 30)))
        self.app = create_app(make_settings(HOMEBREW_SPA_DIST=str(dist), **env), deps=self.deps)
        self.anon = TestClient(self.app, base_url=BASE, raise_server_exceptions=False)
        self.alice = self.client("sub-alice", "Аліса")
        self.bob = self.client("sub-bob", "Богдан")

    def client(self, sub: str, name: str) -> TestClient:
        token = self.app.state.auth.sign_in(IdProfile(sub, name, None, f"sid-{sub}"), "id-token")
        client = TestClient(self.app, base_url=BASE, raise_server_exceptions=False)
        client.cookies.set("homebrew_session", token)
        return client

    def created(self, category: str = "spell", *, publish: bool = True, name: str | None = None) -> str:
        draft = json.loads((FIXTURES / f"{category}.json").read_text(encoding="utf-8"))
        if name is not None:
            draft["name_uk"] = name
        response = self.alice.post("/api/v1/entries", json={"category": category, "draft": draft})
        assert response.status_code == 201, response.text
        entry_id = response.json()["id"]
        if publish:
            assert self.alice.post(f"/api/v1/entries/{entry_id}/publish").status_code == 200
        return entry_id


@pytest.fixture
def w(dist: Path) -> World:
    return World(dist)


def meta(page: str, key: str, attr: str = "property") -> str | None:
    found = re.search(rf'<meta {attr}="{re.escape(key)}" content="([^"]*)"', page)
    return html.unescape(found.group(1)) if found else None


def title(page: str) -> str:
    found = re.findall(r"<title>(.*?)</title>", page)
    assert len(found) == 1, found
    return html.unescape(found[0])


def json_ld(page: str) -> dict:
    found = re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    assert found, "no JSON-LD"
    return json.loads(found.group(1))


def is_noindex(response) -> bool:
    page = response.text
    return "noindex" in (meta(page, "robots", "name") or "") and "noindex" in response.headers.get("x-robots-tag", "")


def test_og_meta_for_entry_page(w: World) -> None:
    entry_id = w.created("spell")

    response = w.anon.get(f"/e/{entry_id}")

    assert response.status_code == 200
    page = response.text
    assert title(page) == "Іскристий ланцюг — homebrew закляття для D&D 5e"
    assert meta(page, "og:title") == "Іскристий ланцюг"
    image = f"{PUBLIC}/api/v1/entries/{entry_id}/versions/1/card.png"
    assert meta(page, "og:image") == image
    assert meta(page, "og:image:alt")
    assert meta(page, "og:url") == f"{PUBLIC}/e/{entry_id}"
    assert meta(page, "og:locale") == "uk_UA"
    assert f'<link rel="canonical" href="{PUBLIC}/e/{entry_id}">' in page
    data = json_ld(page)
    assert data["@type"] == "CreativeWork"
    assert data["name"] == "Іскристий ланцюг"
    assert data["image"] == image
    assert data["inLanguage"] == "uk"
    assert data["author"] == {"@type": "Person", "name": "Аліса"}
    assert is_noindex(response)
    assert '<div id="root">' in page  # still the SPA


def test_entry_page_names_the_author_only_when_shown(w: World) -> None:
    entry_id = w.created("item")
    body = {"visibility": "link", "show_author": False}
    assert w.alice.put(f"/api/v1/entries/{entry_id}/sharing", json=body).status_code == 200

    page = w.anon.get(f"/e/{entry_id}").text

    assert title(page).endswith("— homebrew предмет для D&D 5e")
    assert "author" not in json_ld(page)
    assert "Аліса" not in page


def test_entry_name_cannot_break_out_of_the_page(w: World) -> None:
    entry_id = w.created("spell", name='</script><script>alert(1)</script> "x" & <b>')

    page = w.anon.get(f"/e/{entry_id}").text

    assert "<script>alert(1)" not in page
    assert "<b>" not in page
    assert json_ld(page)["name"] == '</script><script>alert(1)</script> "x" & <b>'
    assert title(page).startswith('</script><script>alert(1)</script> "x" & <b> — homebrew закляття')


def test_unpublished_entry_page_does_not_leak_the_draft_name(w: World) -> None:
    entry_id = w.created("spell", publish=False)

    anon = w.anon.get(f"/e/{entry_id}")
    owner = w.alice.get(f"/e/{entry_id}")

    assert anon.status_code == 200
    assert "Іскристий" not in anon.text
    assert meta(anon.text, "og:image") == f"{PUBLIC}/assets/brand/og.png"
    assert "Іскристий" in owner.text  # the author sees their own draft's name


def test_private_entry_page_is_404_for_others_and_200_for_its_author(w: World) -> None:
    entry_id = w.created("spell")
    body = {"visibility": "private", "show_author": True}
    assert w.alice.put(f"/api/v1/entries/{entry_id}/sharing", json=body).status_code == 200

    assert w.anon.get(f"/e/{entry_id}").status_code == 404
    assert w.bob.get(f"/e/{entry_id}").status_code == 404
    mine = w.alice.get(f"/e/{entry_id}")
    assert mine.status_code == 200
    assert "private" in mine.headers["cache-control"]


@pytest.mark.parametrize("entry_id", ["hb-aaaaaaaaaa", "hb-short", "../etc/passwd", "HB-AAAAAAAAAA"])
def test_unknown_entry_page_is_branded_404(w: World, entry_id: str) -> None:
    response = w.anon.get(f"/e/{entry_id}")

    assert response.status_code == 404
    assert "Такого запису в майстерні немає" in response.text


def test_archived_card_page_410(w: World) -> None:
    entry_id = w.created("spell")
    assert w.alice.delete(f"/api/v1/entries/{entry_id}").status_code == 204

    response = w.anon.get(f"/e/{entry_id}")

    assert response.status_code == 410
    assert "Цю сторінку видалено" in response.text
    assert is_noindex(response) or "noindex" in response.headers["x-robots-tag"]


def test_landing_is_indexable(w: World) -> None:
    response = w.anon.get("/")

    assert response.status_code == 200
    page = response.text
    assert "noindex" not in page
    assert "x-robots-tag" not in response.headers
    assert 40 <= len(title(page)) <= 60
    assert 120 <= len(meta(page, "description", "name") or "") <= 160
    assert meta(page, "og:image") == f"{PUBLIC}/assets/brand/og.png"
    assert meta(page, "og:image:width") == "1200"
    assert f'<link rel="canonical" href="{PUBLIC}/">' in page
    assert json_ld(page)["@type"] == "WebApplication"
    assert w.anon.get("/assets/brand/og.png").content == b"\x89PNG fake"


@pytest.mark.parametrize("path", ["/library", "/new", "/e/hb-aaaaaaaaaa/edit"])
def test_library_noindex(w: World, path: str) -> None:
    response = w.anon.get(path)

    assert response.status_code == 200
    assert is_noindex(response)
    assert "canonical" not in response.text
    assert '<div id="root">' in response.text
    assert title(response.text).endswith("homebrew.voronin.app")


def test_robots_and_sitemap(w: World) -> None:
    robots = w.anon.get("/robots.txt")
    sitemap = w.anon.get("/sitemap.xml")

    assert robots.status_code == 200
    assert robots.headers["content-type"].startswith("text/plain")
    lines = robots.text.splitlines()
    assert "User-agent: *" in lines
    for private in ("/api/", "/library", "/new", "/e/*/edit"):
        assert f"Disallow: {private}" in lines
    assert f"Sitemap: {PUBLIC}/sitemap.xml" in lines
    assert sitemap.status_code == 200
    assert sitemap.headers["content-type"].startswith("application/xml")
    assert re.findall(r"<loc>(.*?)</loc>", sitemap.text) == [f"{PUBLIC}/", f"{PUBLIC}/catalog", f"{PUBLIC}/licenses"]


def consent_tags(page: str) -> list[str]:
    return re.findall(r"<script[^>]*consent\.js[^>]*></script>", page)


def test_consent_script_only_with_a_ga_id(dist: Path) -> None:
    for path in ("/", "/library", "/new", "/e/hb-abcdefghij/edit"):
        plain = World(dist).anon.get(path).text
        assert "consent.js" not in plain
        assert "googletagmanager" not in plain
        assert "G-" not in plain

    configured = World(dist, HOMEBREW_GA_ID="G-TEST123")
    (tag,) = consent_tags(configured.anon.get("/").text)
    assert tag == (
        '<script defer src="/assets/brand/consent.js" data-ga="G-TEST123"'
        ' data-privacy="https://id.voronin.app/privacy" data-pageview="manual"></script>'
    )
    # The id is the config's, never hard-coded; a blank one is no id.
    assert not consent_tags(World(dist, HOMEBREW_GA_ID="  ").anon.get("/").text)


def test_consent_script_is_on_every_app_screen_in_manual_page_view_mode(dist: Path) -> None:
    """The SPA sends every page_view itself (templated, after consent): no automatic one, no `data-path`, and no real
    entry id in the tag. Card pages are the same SPA, so they are manual too."""
    world = World(dist, HOMEBREW_GA_ID="G-TEST123")
    entry_id = world.created()
    for path in ("/", "/library", "/new", f"/e/{entry_id}", f"/e/{entry_id}/edit"):
        response = (world.anon if path == "/" else world.alice).get(path)
        assert response.status_code == 200, path
        (tag,) = consent_tags(response.text)
        assert 'data-pageview="manual"' in tag, path
        assert "data-path" not in tag, path
        assert entry_id not in tag, path


def test_consent_js_is_served_from_the_same_origin(dist: Path) -> None:
    (dist / "assets" / "brand" / "consent.js").write_text("window.VoConsent = {}", encoding="utf-8")
    response = World(dist, HOMEBREW_GA_ID="G-TEST123").anon.get("/assets/brand/consent.js")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/javascript")
    assert response.headers["cache-control"] == "public, max-age=86400"


def test_status_pages_never_load_analytics(dist: Path) -> None:
    world = World(dist, HOMEBREW_GA_ID="G-TEST123")
    for response in (
        world.anon.get("/nope"),  # 404
        world.anon.get("/e/hb-aaaaaaaaaa"),  # an unknown card: the id stays home
        world.anon.post("/library"),  # 405
    ):
        assert "vo-status-page" in response.text
        assert "consent.js" not in response.text
        assert "G-TEST123" not in response.text


def test_umami_is_gone(dist: Path) -> None:
    world = World(dist, HOMEBREW_UMAMI_WEBSITE_ID="site-123", HOMEBREW_GA_ID="G-TEST123")
    for path in ("/", "/library"):
        text = world.anon.get(path).text
        assert "umami" not in text.lower()
        assert "stats.voronin.app" not in text
    assert not hasattr(world.app.state, "umami")


def test_unknown_path_is_branded_404(w: World) -> None:
    response = w.anon.get("/kb/spells/fireball")

    assert response.status_code == 404
    assert "text/html" in response.headers["content-type"]
    assert "Такого запису в майстерні немає" in response.text
    assert "vo-status-page" in response.text
    assert "noindex" in response.headers["x-robots-tag"]
    assert "no-store" not in response.headers.get("cache-control", "")


def test_print_is_gone_a_branded_404(w: World) -> None:
    # There is no print page: cards are shared as a link or a PNG.
    response = w.anon.get("/print?ids=hb-aaaaaaaaaa")

    assert response.status_code == 404
    assert "vo-status-page" in response.text
    assert "Disallow: /print" not in w.anon.get("/robots.txt").text


def test_wrong_method_outside_api_is_a_branded_page_with_its_status(w: World) -> None:
    response = w.anon.post("/library")

    assert response.status_code == 405
    assert "vo-status-page" in response.text
    assert "noindex" in response.headers["x-robots-tag"]


def test_server_error_outside_api_is_the_brand_500_without_details(dist: Path) -> None:
    world = World(dist, HOMEBREW_GA_ID="G-TEST123")

    @world.app.get("/boom")
    def boom() -> None:
        raise RuntimeError("password=hunter2 in a stack trace")

    response = world.anon.get("/boom")

    assert response.status_code == 500
    assert "vo-status-page" in response.text
    assert "hunter2" not in response.text
    assert response.headers["cache-control"] == "no-store"
    assert "noindex" in response.headers["x-robots-tag"]
    assert "consent.js" not in response.text  # no analytics on 5xx
    assert 'data-fill="request"' not in response.text  # the request-id row is dropped


def test_unauthorized_outside_api_is_the_401_page_leading_to_sign_in(w: World) -> None:
    @w.app.get("/needs-sign-in")
    def needs_sign_in() -> None:
        from homebrew.shared.errors import Unauthorized

        raise Unauthorized

    response = w.anon.get("/needs-sign-in")

    assert response.status_code == 401
    assert 'href="/api/v1/auth/login?return_to=%2Fneeds-sign-in"' in response.text
    assert 'href="/login"' not in response.text


def test_api_error_is_problem_json(w: World) -> None:
    missing = w.anon.get("/api/v1/entries/hb-aaaaaaaaaa")
    nothing = w.anon.get("/api/v1/nothing")
    wrong = w.anon.get("/api/v1/me")

    for response, status in ((missing, 404), (nothing, 404), (wrong, 401)):
        assert response.status_code == status
        assert response.headers["content-type"] == "application/problem+json"
        assert response.json()["status"] == status
        assert "vo-status-page" not in response.text


def test_assets_are_immutable_and_the_brand_files_are_not(w: World) -> None:
    script = w.anon.get("/assets/app-abc123.js")
    brand = w.anon.get("/assets/brand/og.png")

    assert script.status_code == 200
    assert script.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert script.headers["content-type"].startswith(("text/javascript", "application/javascript"))
    assert brand.status_code == 200
    assert "immutable" not in brand.headers["cache-control"]
    assert w.anon.get("/assets/missing.js").status_code == 404


@pytest.mark.parametrize("path", ["/assets/../secret.txt", "/assets/%2e%2e/secret.txt", "/assets/..%2fsecret.txt"])
def test_assets_do_not_leave_the_assets_directory(w: World, path: str) -> None:
    response = w.anon.get(path)

    assert response.status_code == 404
    assert "not for the web" not in response.text


def test_index_is_not_cached_forever(w: World) -> None:
    assert w.anon.get("/").headers["cache-control"] == "no-cache"


def test_without_a_build_the_app_pages_are_404_but_the_service_still_runs() -> None:
    app = create_app(make_settings(), deps=fake_deps())
    client = TestClient(app, base_url=BASE)

    assert client.get("/healthz").status_code == 200
    assert client.get("/").status_code == 404
    assert client.get("/robots.txt").status_code == 200
