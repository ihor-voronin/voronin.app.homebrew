"""The FastAPI application factory and the wiring of ports, services and event subscriptions.

`homebrew.main:app` is what the image runs (`uvicorn homebrew.main:app`): the app with the real dependencies and
`Settings.from_env(os.environ)`, built on first access, so importing this module (tests do) needs no environment.
"""

import asyncio
import logging
import os
import time
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from psycopg_pool import ConnectionPool

from homebrew.authoring.api.errors import install_authoring_errors
from homebrew.authoring.api.router import router as authoring_router
from homebrew.authoring.application.service import AuthoringService
from homebrew.authoring.domain.contract import FormatContract
from homebrew.authoring.domain.errors import AuthoringError
from homebrew.authoring.domain.ports import EntryStore
from homebrew.cards.api.router import router as cards_router
from homebrew.cards.application.on_version_published import subscribe as subscribe_cards
from homebrew.cards.application.service import CardService
from homebrew.cards.domain.ports import CardRenderer, CardStore
from homebrew.catalog.api.errors import install_catalog_errors
from homebrew.catalog.api.router import router as catalog_router
from homebrew.catalog.application.service import CatalogService
from homebrew.catalog.application.service import subscribe as subscribe_catalog
from homebrew.catalog.domain.errors import CatalogError
from homebrew.catalog.domain.ports import CatalogStore
from homebrew.entry_pages import entry_pages
from homebrew.identity.api.router import router as identity_router
from homebrew.identity.application.auth import AuthService
from homebrew.identity.domain.errors import IdError
from homebrew.identity.domain.ports import IdProvider, SessionStore, UserStore
from homebrew.library.api.errors import install_library_errors
from homebrew.library.api.router import router as library_router
from homebrew.library.application.service import LibraryService
from homebrew.library.domain.errors import LibraryError
from homebrew.library.domain.ports import LibraryStore
from homebrew.publishing.api.errors import install_publishing_errors
from homebrew.publishing.api.router import router as publishing_router
from homebrew.publishing.application.service import PublishingService
from homebrew.publishing.domain.errors import PublishingError
from homebrew.publishing.domain.ports import DndTokenVerifier
from homebrew.settings import Settings
from homebrew.shared.clock import Clock, SystemClock
from homebrew.shared.errors import AppError
from homebrew.shared.events import AccountsMerged, EventBus
from homebrew.web.access_log import install_access_log_filter
from homebrew.web.cross_site import install_cross_site_guard
from homebrew.web.errors import init_error_reporting, report_unhandled
from homebrew.web.licenses import install_licenses
from homebrew.web.problem import install_problem_handlers, problem
from homebrew.web.spa import install_spa, no_sitemap_urls

logger = logging.getLogger("homebrew.main")

#: Failures that are expected, answered as 4xx problems and never reported to Sentry: the one list that decides it
#: (every context's own error family, the shared `AppError`, and sign-in / dnd-sheet token failures).
EXPECTED_ERRORS: tuple[type[BaseException], ...] = (
    AppError,
    AuthoringError,
    LibraryError,
    PublishingError,  # includes InvalidDndToken
    CatalogError,  # SignInRequired, InvalidPage
    IdError,
)


@dataclass
class Deps:
    """Everything the app talks to (stores, clients); tests pass fakes through it."""

    users: UserStore
    sessions: SessionStore
    id_provider: IdProvider
    entries: EntryStore
    contract: FormatContract
    library: LibraryStore
    cards: CardStore
    clock: Clock = field(default_factory=SystemClock)
    #: dnd-sheet's token check; `None` while `HOMEBREW_DND_JWKS_URL` is not set (its routes answer 503).
    dnd_verifier: DndTokenVerifier | None = None
    #: Draws the PNG cards; `None` is the Pillow renderer.
    card_renderer: CardRenderer | None = None
    #: The catalog's read model (production: PostgreSQL with the app's Ukrainian lemmas). `None` leaves the catalog
    #: unwired: no subscribers, `app.state.catalog` is None (tests that do not need it).
    catalog_store: CatalogStore | None = None
    #: Reconcile the catalog with authoring at startup (production: true; a failure is logged, never fatal).
    reconcile_catalog: bool = False
    #: The database pool behind the stores, opened and closed with the app (none in tests).
    pool: ConnectionPool | None = None
    #: `/healthz`'s database check (`SELECT 1` through the pool, short timeout); raises when the database is not
    #: reachable. `None` skips it (tests without a database).
    db_ping: Callable[[], None] | None = None


def build_deps(settings: Settings, *, pool_size: int = 5) -> Deps:
    """The real dependencies: PostgreSQL stores on one pool (`pool_size` connections at most), id.voronin.app, the
    contract files."""
    from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir  # noqa: PLC0415
    from homebrew.authoring.infrastructure.postgres_entries import PostgresEntryStore  # noqa: PLC0415
    from homebrew.cards.infrastructure.postgres_cards import PostgresCardStore  # noqa: PLC0415
    from homebrew.catalog.infrastructure import lemmas  # noqa: PLC0415
    from homebrew.catalog.infrastructure.postgres_catalog import PostgresCatalogStore  # noqa: PLC0415
    from homebrew.db.postgres import make_pool, ping  # noqa: PLC0415
    from homebrew.identity.infrastructure.id_oidc import IdClient  # noqa: PLC0415
    from homebrew.identity.infrastructure.postgres_identity import (  # noqa: PLC0415
        PostgresSessionStore,
        PostgresUserStore,
    )
    from homebrew.library.infrastructure.postgres_library import PostgresLibraryStore  # noqa: PLC0415
    from homebrew.publishing.infrastructure.dnd_jwt import DndJwtVerifier  # noqa: PLC0415

    pool = make_pool(settings.database_url, max_size=pool_size)
    lemmas.load()  # the Ukrainian analyzer (~25 MB), once per process, before the first request needs it
    return Deps(
        users=PostgresUserStore(pool.connection),
        sessions=PostgresSessionStore(pool.connection),
        id_provider=IdClient(issuer=settings.id_issuer, client_id=settings.id_client_id),
        entries=PostgresEntryStore(pool.connection),
        contract=JsonFormatContract.load(settings.contract_dir or repo_contract_dir()),
        library=PostgresLibraryStore(pool.connection),
        cards=PostgresCardStore(pool.connection),
        catalog_store=PostgresCatalogStore(pool.connection, lemmas.lemmas),
        reconcile_catalog=True,
        dnd_verifier=DndJwtVerifier(settings.dnd_jwks_url) if settings.dnd_jwks_url else None,
        pool=pool,
        db_ping=lambda: ping(pool),
    )


@dataclass(frozen=True)
class Services:
    """The application services on one event bus, with every subscription between the contexts."""

    bus: EventBus
    authoring: AuthoringService
    auth: AuthService
    library: LibraryService
    cards: CardService
    #: `None` without `deps.catalog_store`.
    catalog: CatalogService | None
    publishing: PublishingService


def wire(deps: Deps, *, draw_cards: bool = True) -> Services:
    """The services on `deps` and their event subscriptions (catalog rows, cards, account merges). The app serves
    them (`create_app`); the import command writes through them (`homebrew.imports`), so an import produces the same
    catalog rows a publish in the app does. `draw_cards=False` (the import) leaves new cards to be drawn on their
    first request (the card route draws a missing one) instead of at once."""
    bus = EventBus()
    authoring = AuthoringService(deps.entries, deps.contract, deps.clock, bus)
    auth = AuthService(deps.users, deps.sessions, deps.id_provider, deps.clock, bus)
    from homebrew.cards.infrastructure.pillow_renderer import PillowCardRenderer  # noqa: PLC0415
    from homebrew.library.infrastructure.authoring_catalog import AuthoringCatalog  # noqa: PLC0415

    catalog = AuthoringCatalog(authoring, auth.names)
    library = LibraryService(deps.library, catalog, bus, deps.clock)
    # Accounts id merged: each context moves its own rows, before identity deletes the old user.
    bus.subscribe(AccountsMerged, lambda event: authoring.reassign(event.from_sub, event.to_sub))
    bus.subscribe(AccountsMerged, library.on_accounts_merged)
    cards = CardService(authoring, auth, deps.card_renderer or PillowCardRenderer(), deps.cards)
    subscribe_cards(bus, cards, draw=draw_cards)
    return Services(
        bus=bus,
        authoring=authoring,
        auth=auth,
        library=library,
        cards=cards,
        catalog=_wire_catalog(deps, authoring, bus),
        publishing=PublishingService(library, authoring, deps.dnd_verifier),
    )


def create_app(settings: Settings, *, deps: Deps | None = None, error_transport: Any | None = None) -> FastAPI:
    """`error_transport` replaces the SDK's HTTP transport (tests only; Sentry is off without a DSN anyway)."""
    init_error_reporting(settings, EXPECTED_ERRORS, transport=error_transport)
    install_access_log_filter()
    deps = deps if deps is not None else build_deps(settings)

    app = FastAPI(title="homebrew.voronin.app", lifespan=_lifespan(deps))
    app.state.settings = settings
    app.state.deps = deps
    app.state.clock = deps.clock

    services = wire(deps)
    authoring, auth = services.authoring, services.auth
    app.state.bus = services.bus
    app.state.catalog = services.catalog
    app.state.authoring = authoring
    app.state.auth = auth
    app.state.catalog_names = auth.names
    app.state.library = services.library
    app.state.cards = services.cards
    app.state.publishing = services.publishing

    install_problem_handlers(app)
    install_cross_site_guard(app)
    install_authoring_errors(app)
    install_library_errors(app)
    install_publishing_errors(app)
    install_catalog_errors(app)
    app.include_router(identity_router)
    app.include_router(authoring_router)
    app.include_router(library_router)
    app.include_router(publishing_router)
    app.include_router(cards_router)
    app.include_router(catalog_router)

    install_licenses(app, settings.licenses_dir)
    _install_healthz(app, deps)

    # Last: the SPA's pages, assets, robots.txt and sitemap.xml (never under /api).
    store = deps.catalog_store
    install_spa(app, settings, entry_pages(authoring, auth), no_sitemap_urls if store is None else store.sitemap)

    return app


def _wire_catalog(deps: Deps, authoring: AuthoringService, bus: EventBus) -> CatalogService | None:
    """The catalog service with its event subscriptions (failures of its handlers go to Sentry), or `None` without a
    store."""
    if deps.catalog_store is None:
        return None
    from homebrew.catalog.infrastructure.authoring_source import AuthoringCatalogSource  # noqa: PLC0415

    catalog = CatalogService(deps.catalog_store, AuthoringCatalogSource(authoring), report_unhandled)
    subscribe_catalog(bus, catalog)
    return catalog


def _lifespan(deps: Deps) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if deps.pool is not None:
            deps.pool.open()
        # In the background: the app serves (and /healthz answers) while the catalog is repaired.
        reconcile = asyncio.create_task(_reconcile_catalog(app, deps))
        try:
            yield
        finally:
            reconcile.cancel()  # a thread already running is left to finish; its result is dropped
            await asyncio.gather(reconcile, return_exceptions=True)
            if deps.pool is not None:
                deps.pool.close()

    return lifespan


async def _reconcile_catalog(app: FastAPI, deps: Deps) -> None:
    """Makes the catalog equal to authoring's public entries (repairs any stale row on every start). It must never
    keep the app from starting: a failure is logged and reported, and the event handlers carry on."""
    catalog: CatalogService | None = app.state.catalog
    if catalog is None or not deps.reconcile_catalog:
        return
    started = time.monotonic()
    try:
        rows = await run_in_threadpool(catalog.reconcile)
        logger.info("catalog reconciled: %d public entries in %.2f s", rows, time.monotonic() - started)
    except Exception as error:
        logger.exception("catalog reconcile failed after %.2f s; the app serves anyway", time.monotonic() - started)
        report_unhandled(error)


def _install_healthz(app: FastAPI, deps: Deps) -> None:
    @app.get("/healthz")
    def healthz(request: Request) -> Response:
        """Unauthenticated and cheap: up, and the database answers (so a wrong `database.env` fails the deploy's
        health wait and rolls back instead of going live with every API call a 500)."""
        if deps.db_ping is not None:
            try:
                deps.db_ping()
            except Exception as error:  # any failure means "not healthy"; its type is enough to log
                logger.warning("healthz: the database check failed (%s)", type(error).__name__)
                title, detail = "Сервіс недоступний", "База даних не відповідає. Спробуйте за хвилину."
                response = problem(503, title, detail, "unavailable", request)
                response.headers["Cache-Control"] = "no-store"
                return response
        return JSONResponse({"status": "ok"})


def __getattr__(name: str) -> Any:
    """`app`: the production app (settings from the environment, real dependencies), built once on first access."""
    if name != "app":
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    app = create_app(Settings.from_env(os.environ))
    globals()["app"] = app
    return app
