"""The FastAPI application factory."""

from dataclasses import dataclass

from fastapi import FastAPI

from homebrew.settings import Settings


@dataclass
class Deps:
    """Everything the app talks to (stores, clients); tests pass fakes through it."""


def build_deps(settings: Settings) -> Deps:
    """The real dependencies (nothing yet)."""
    return Deps()


def create_app(settings: Settings, *, deps: Deps | None = None) -> FastAPI:
    app = FastAPI(title="homebrew.voronin.app")
    app.state.settings = settings
    app.state.deps = deps if deps is not None else build_deps(settings)

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app
