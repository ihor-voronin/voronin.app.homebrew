"""Serves the single-page app (`HOMEBREW_SPA_DIST`, the Vite build in `frontend/dist`) with a head that suits each
route, plus `/assets/*`, `robots.txt` and `sitemap.xml`.

`index.html` carries a marked region (`<!--app-head--> … <!--/app-head-->`) that is replaced per request with the
page's `<title>`, description, `robots`, canonical, Open Graph tags, JSON-LD and, when configured, the browser's
error-reporting block. The consent banner's script (`HOMEBREW_GA_ID`) goes at the end of `<body>`.
So search engines and link previews (Telegram, Discord) see the real head without running any JavaScript.

SEO rules (brand `docs/guide/seo.md`, `docs/projects/homebrew.md`): indexed are the landing page `/`, `/catalog`
(without a query: with one it is `noindex, follow` and its canonical is `/catalog`), `/licenses` and the card pages
of public entries; everything else is `noindex` (`<meta name="robots">` and `X-Robots-Tag`), cards by link included.
`sitemap.xml` lists them all (a sitemap index of `/sitemap-N.xml` above 50 000 URLs). A card page
`/e/{id}` has the title «<Назва> — homebrew <тип> для D&D 5e», the card PNG as `og:image` and `CreativeWork` JSON-LD.

Unknown paths, and an unknown, private-to-others or malformed `/e/{id}`, answer the brand's 404 page; an archived
entry the 410 page. This module never handles `/api`. It imports no bounded context (an import-linter contract):
what the entry page needs comes from `EntryPages`, and the sitemap's cards from `SitemapUrls`: callables
`homebrew.main` wires from the authoring service and the catalog store.
"""

import json
import logging
import mimetypes
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html import escape
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse

from homebrew.settings import Settings
from homebrew.web.analytics import consent_tag
from homebrew.web.errors import sentry_script
from homebrew.web.status_pages import status_page

logger = logging.getLogger("homebrew.web")

ENTRY_ID = re.compile(r"^hb-[a-z2-7]{10}$")
HEAD_REGION = re.compile(r"<!--app-head-->.*?<!--/app-head-->", re.DOTALL)
SITE = "homebrew.voronin.app"
BRAND_OG = "/assets/brand/og.png"
BRAND_PREFIX = "brand/"
IMMUTABLE = "public, max-age=31536000, immutable"
#: The brand's files keep their names across versions, so they cannot be immutable.
BRAND_CACHE = "public, max-age=86400"
SITE_CACHE = {"Cache-Control": "public, max-age=3600"}
SUMMARY_LENGTH = 155
#: The sitemap protocol's cap per file. The first file also carries the landing, `/catalog` and `/licenses`.
SITEMAP_MAX_URLS = 50_000
#: More files than this is not a sitemap anyone has (50 million URLs); numbers above it are a 404 without a query.
SITEMAP_MAX_FILES = 1000
SITEMAP_STATIC_PAGES = ("/", "/catalog", "/licenses")
SITEMAP_CARDS_PER_FILE = SITEMAP_MAX_URLS - len(SITEMAP_STATIC_PAGES)
NOINDEX_FOLLOW = "noindex, follow"
NOINDEX_NOFOLLOW = "noindex, nofollow"
#: The card PNG is drawn at 750 x 1050 (portrait), the landing's image is the brand's 1200 x 630.
CARD_SIZE = (750, 1050)
BRAND_OG_SIZE = (1200, 630)

#: «<тип>» of the title «<Назва> — homebrew <тип> для D&D 5e».
KIND_UK = {
    "class": "клас",
    "subclass": "підклас",
    "species": "вид",
    "background": "передісторія",
    "feat": "риса",
    "optionalfeature": "додаткова риса",
    "spell": "закляття",
    "item": "предмет",
}
MEDIA_TYPES = {
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".css": "text/css",
    ".svg": "image/svg+xml",
    ".json": "application/json",
    ".map": "application/json",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".png": "image/png",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
}

LANDING_TITLE = f"{SITE} — конструктор homebrew для D&D 5e"
LANDING_DESCRIPTION = (
    "Власні класи, види, закляття й предмети для D&D 5e у форматі довідника dnd.voronin.app: "
    "створіть запис, опублікуйте картку й додайте її персонажу."
)

#: Pages of the app that are not indexed: path, title, description.
PRIVATE_PAGES = {
    "/library": ("Моє homebrew", "Ваші записи й збережене з homebrew: закляття, предмети, класи для D&D 5e."),
    "/new": ("Новий запис", "Створіть власне homebrew для D&D 5e: закляття, предмет, клас, вид чи іншу річ."),
}
CATALOG_TITLE = "Каталог homebrew для D&D 5e"
CATALOG_DESCRIPTION = (
    "Каталог публічного homebrew для D&D 5e: класи, види, закляття, предмети та інші записи спільноти "
    "з готовими картками. Шукайте за назвою й додавайте до персонажа."
)
LICENSES_TITLE = "Ліцензії"
LICENSES_DESCRIPTION = (
    "Ліцензії відкритих матеріалів, перекладених на homebrew.voronin.app: повний текст Open Game License 1.0a, "
    "повідомлення Section 15 і атрибуції кожної книги."
)
EDIT_PAGE = ("Редактор", "Редактор запису homebrew для D&D 5e з живим переглядом картки.")


class EntryGone(Exception):
    """The entry was archived (deleted): its page is a 410."""


@dataclass(frozen=True)
class EntryPage:
    """What the head of `/e/{id}` needs. `name` is `None` when there is nothing the reader may see by name (an
    unpublished entry of someone else); `version` is the latest published number, 0 when none."""

    entry_id: str
    category: str
    name: str | None
    summary: str | None
    version: int
    author: str | None
    published_at: datetime | None
    #: Public and published (so listed in the catalog): the only card pages that are indexed.
    public: bool = False


#: Looks an entry page up for the request's viewer: `None` for unknown or private-to-others (404), raises
#: `EntryGone` for an archived one.
EntryPages = Callable[[Request, str], EntryPage | None]

#: `(offset, limit)` -> `(entry id, published at)` of listed entries, newest first (the catalog store's `sitemap`).
SitemapUrls = Callable[[int, int], list[tuple[str, datetime]]]


@dataclass(frozen=True)
class Head:
    title: str
    #: `og:title`: the title without the service's name (that is `og:site_name`).
    og_title: str
    description: str
    image: str
    image_size: tuple[int, int]
    image_alt: str
    indexable: bool = False
    #: The `robots` content of a page that is not indexed.
    robots: str = NOINDEX_NOFOLLOW
    canonical: str | None = None
    json_ld: dict | None = None
    extra: list[str] = field(default_factory=list)


def _attr(value: str) -> str:
    return escape(value, quote=True)


def _json_ld(data: dict) -> str:
    """JSON that cannot close its own `<script>` (`<`, `>` and `&` are escaped as `\\u00XX`)."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    text = text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return f'<script type="application/ld+json">{text}</script>'


def render_head(head: Head, analytics: str) -> str:
    lines = [
        f"<title>{escape(head.title, quote=False)}</title>",
        f'<meta name="description" content="{_attr(head.description)}">',
    ]
    if not head.indexable:
        lines.append(f'<meta name="robots" content="{head.robots}">')
    if head.canonical:
        lines.append(f'<link rel="canonical" href="{_attr(head.canonical)}">')
    width, height = head.image_size
    lines += [
        '<meta property="og:type" content="website">',
        '<meta property="og:site_name" content="homebrew · voronin.app">',
        '<meta property="og:locale" content="uk_UA">',
    ]
    if head.canonical:
        lines.append(f'<meta property="og:url" content="{_attr(head.canonical)}">')
    lines += [
        f'<meta property="og:title" content="{_attr(head.og_title)}">',
        f'<meta property="og:description" content="{_attr(head.description)}">',
        f'<meta property="og:image" content="{_attr(head.image)}">',
        f'<meta property="og:image:width" content="{width}">',
        f'<meta property="og:image:height" content="{height}">',
        f'<meta property="og:image:alt" content="{_attr(head.image_alt)}">',
        f'<meta name="twitter:card" content="{"summary_large_image" if width > height else "summary"}">',
    ]
    if head.json_ld:
        lines.append(_json_ld(head.json_ld))
    if analytics:
        lines.append(analytics)
    return "\n    ".join(lines)


def summarize(text: str | None) -> str | None:
    flat = " ".join((text or "").split())
    if not flat:
        return None
    return flat if len(flat) <= SUMMARY_LENGTH else flat[: SUMMARY_LENGTH - 1].rstrip() + "…"


def no_sitemap_urls(offset: int, limit: int) -> list[tuple[str, datetime]]:
    return []


def install_spa(
    app: FastAPI, settings: Settings, entry_pages: EntryPages, sitemap_urls: SitemapUrls = no_sitemap_urls
) -> None:
    """Registers the SPA's routes. Without `HOMEBREW_SPA_DIST` (or a build in it) the app's pages are 404 and
    only `robots.txt` and the sitemap are served."""
    public = settings.public_url.rstrip("/")
    # The page head's browser error reporting, when configured; the consent banner's script, when configured, goes
    # at the end of the body (see `web/analytics.py`).
    analytics = sentry_script(settings)
    consent = consent_tag(settings)
    dist = settings.spa_dist
    index = _read_index(dist)
    brand_og = f"{public}{BRAND_OG}"

    def page(head: Head, *, cache: str = "no-cache") -> Response:
        assert index is not None
        body = HEAD_REGION.sub(lambda _: render_head(head, analytics), index, count=1)
        if consent:
            body = _with_consent(body, consent)
        headers = {"Cache-Control": cache}
        if not head.indexable:
            headers["X-Robots-Tag"] = head.robots
        return HTMLResponse(body, headers=headers)

    def private(title: str, description: str) -> Head:
        return Head(f"{title} · {SITE}", title, description, brand_og, BRAND_OG_SIZE, SITE)

    if index is not None:

        @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
        def landing() -> Response:
            head = Head(
                LANDING_TITLE,
                "Конструктор homebrew для D&D 5e",
                LANDING_DESCRIPTION,
                brand_og,
                BRAND_OG_SIZE,
                "homebrew.voronin.app: конструктор homebrew для D&D 5e",
                indexable=True,
                canonical=f"{public}/",
                json_ld={
                    "@context": "https://schema.org",
                    "@type": "WebApplication",
                    "name": SITE,
                    "url": f"{public}/",
                    "description": LANDING_DESCRIPTION,
                    "inLanguage": "uk",
                    "applicationCategory": "GameApplication",
                    "operatingSystem": "Web",
                    "isAccessibleForFree": True,
                },
            )
            return page(head)

        @app.api_route("/catalog", methods=["GET", "HEAD"], include_in_schema=False)
        def catalog_page(request: Request) -> Response:
            # Filters and pages are the same page for a search engine: only the bare `/catalog` is indexed.
            head = Head(
                CATALOG_TITLE,
                CATALOG_TITLE,
                CATALOG_DESCRIPTION,
                brand_og,
                BRAND_OG_SIZE,
                SITE,
                indexable=not request.url.query,
                robots=NOINDEX_FOLLOW,
                canonical=f"{public}/catalog",
            )
            return page(head)

        @app.api_route("/licenses", methods=["GET", "HEAD"], include_in_schema=False)
        def licenses_page() -> Response:
            # Indexed: it is where every card's «Ліцензія» and the OGL's Section 15 point.
            head = Head(
                f"{LICENSES_TITLE} · {SITE}",
                LICENSES_TITLE,
                LICENSES_DESCRIPTION,
                brand_og,
                BRAND_OG_SIZE,
                SITE,
                indexable=True,
                canonical=f"{public}/licenses",
            )
            return page(head)

        for path, (title, description) in PRIVATE_PAGES.items():

            def make(title: str = title, description: str = description) -> Callable[[], Response]:
                return lambda: page(private(title, description))

            app.add_api_route(path, make(), methods=["GET", "HEAD"], include_in_schema=False)

        @app.api_route("/e/{entry_id}/edit", methods=["GET", "HEAD"], include_in_schema=False)
        def edit_page(entry_id: str, request: Request) -> Response:
            if not ENTRY_ID.fullmatch(entry_id):
                return status_page(request, 404)
            return page(private(*EDIT_PAGE))

        @app.api_route("/e/{entry_id}", methods=["GET", "HEAD"], include_in_schema=False)
        def card_page(entry_id: str, request: Request) -> Response:
            if not ENTRY_ID.fullmatch(entry_id):
                return status_page(request, 404)
            try:
                found = entry_pages(request, entry_id)
            except EntryGone:
                return status_page(request, 410)
            if found is None:
                return status_page(request, 404)
            return page(_entry_head(found, public, brand_og), cache="private, no-cache")

        assert dist is not None
        assets = (dist / "assets").resolve()

        @app.get("/assets/{path:path}", include_in_schema=False)
        def asset(path: str) -> Response:
            file = (assets / path).resolve()
            if not file.is_relative_to(assets) or not file.is_file():
                raise HTTPException(404)
            cache = BRAND_CACHE if path.startswith(BRAND_PREFIX) else IMMUTABLE
            media = MEDIA_TYPES.get(file.suffix.lower()) or mimetypes.guess_type(file.name)[0]
            return FileResponse(file, media_type=media, headers={"Cache-Control": cache})

    @app.get("/robots.txt", include_in_schema=False)
    def robots() -> Response:
        # Cards stay crawlable so that their `noindex` is seen; the working screens are closed.
        body = "\n".join(
            [
                "User-agent: *",
                "Disallow: /api/",
                "Disallow: /library",
                "Disallow: /new",
                "Disallow: /e/*/edit",
                "",
                f"Sitemap: {public}/sitemap.xml",
                "",
            ]
        )
        return Response(body, media_type="text/plain; charset=utf-8", headers=SITE_CACHE)

    _install_sitemap(app, public, sitemap_urls)


def _with_consent(page: str, tag: str) -> str:
    end = page.rfind("</body>")
    return page + tag if end < 0 else f"{page[:end]}{tag}{page[end:]}"


def _read_index(dist: Path | None) -> str | None:
    if dist is None:
        return None
    path = dist / "index.html"
    if not path.is_file():
        logger.warning("HOMEBREW_SPA_DIST %s has no index.html: the app's pages are not served", dist)
        return None
    text = path.read_text(encoding="utf-8")
    if not HEAD_REGION.search(text):
        raise RuntimeError(f"{path} has no <!--app-head--> region: the build is not this app's")
    return text


def _entry_head(found: EntryPage, public: str, brand_og: str) -> Head:
    kind = KIND_UK.get(found.category, "запис")
    url = f"{public}/e/{found.entry_id}"
    if found.name is None or found.version < 1:
        # Nothing published to show (or to show a stranger): a plain title, the brand's image, no JSON-LD.
        name = found.name or "Запис"
        return Head(
            f"{name} — homebrew {kind} для D&D 5e",
            name,
            f"Запис homebrew для D&D 5e на {SITE}: ще не опублікований.",
            brand_og,
            BRAND_OG_SIZE,
            SITE,
            canonical=url,
        )
    image = f"{public}/api/v1/entries/{found.entry_id}/versions/{found.version}/card.png"
    description = found.summary or f"{kind.capitalize()} homebrew для D&D 5e: картка на {SITE}."
    data: dict = {
        "@context": "https://schema.org",
        "@type": "CreativeWork",
        "name": found.name,
        "description": description,
        "url": url,
        "image": image,
        "inLanguage": "uk",
        "genre": f"homebrew {kind}",
        "isAccessibleForFree": True,
    }
    if found.author:
        data["author"] = {"@type": "Person", "name": found.author}
    if found.published_at:
        data["dateModified"] = found.published_at.isoformat()
    return Head(
        f"{found.name} — homebrew {kind} для D&D 5e",
        found.name,
        description,
        image,
        CARD_SIZE,
        f"Картка: {found.name}",
        indexable=found.public,
        canonical=url,
        json_ld=data,
    )


def _install_sitemap(app: FastAPI, public: str, sitemap_urls: SitemapUrls) -> None:
    def xml(body: str) -> Response:
        return Response(
            f'<?xml version="1.0" encoding="UTF-8"?>\n{body}', media_type="application/xml", headers=SITE_CACHE
        )

    def urlset(number: int) -> str:
        """File `number` (from 1): the pages the catalog lists, newest first; the first file starts with the
        landing, `/catalog` and `/licenses` (no `lastmod` for them: no true date)."""
        urls = (
            [f"  <url><loc>{escape(public)}{path}</loc></url>" for path in SITEMAP_STATIC_PAGES] if number == 1 else []
        )
        for entry_id, published_at in sitemap_urls((number - 1) * SITEMAP_CARDS_PER_FILE, SITEMAP_CARDS_PER_FILE):
            day = published_at.astimezone(UTC).date().isoformat()
            urls.append(f"  <url><loc>{escape(public)}/e/{entry_id}</loc><lastmod>{day}</lastmod></url>")
        return '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(urls) + "\n</urlset>\n"

    @app.api_route("/sitemap.xml", methods=["GET", "HEAD"], include_in_schema=False)
    def sitemap() -> Response:
        # One file while the cards fit; above that an index of `/sitemap-N.xml`. Each probe is one id at an offset.
        files = 1
        while sitemap_urls(files * SITEMAP_CARDS_PER_FILE, 1):
            files += 1
        if files == 1:
            return xml(urlset(1))
        items = "\n".join(
            f"  <sitemap><loc>{escape(public)}/sitemap-{n}.xml</loc></sitemap>" for n in range(1, files + 1)
        )
        return xml(f'<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{items}\n</sitemapindex>\n')

    @app.api_route("/sitemap-{name}.xml", methods=["GET", "HEAD"], include_in_schema=False)
    def sitemap_file(name: str, request: Request) -> Response:
        # Read as text: anything but 1..SITEMAP_MAX_FILES in digits is a 404 (never a huge offset to the database).
        if (
            not (name.isascii() and name.isdigit() and len(name) <= 4)
            or not 1 <= (number := int(name)) <= SITEMAP_MAX_FILES
        ):
            return status_page(request, 404)
        if number > 1 and not sitemap_urls((number - 1) * SITEMAP_CARDS_PER_FILE, 1):
            return status_page(request, 404)
        return xml(urlset(number))
