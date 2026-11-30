from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from homebrew.main import Deps, create_app
from homebrew.settings import Settings


def fake_deps() -> Deps:
    return Deps()


def make_settings() -> Settings:
    return Settings.from_env({"HOMEBREW_DATABASE_URL": "postgresql://x/y", "HOMEBREW_ID_CLIENT_ID": "cid"})


def test_healthz_ok():
    client = TestClient(create_app(make_settings(), deps=fake_deps()))
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_settings_from_env_defaults():
    settings = make_settings()
    assert settings.database_url == "postgresql://x/y"
    assert settings.id_client_id == "cid"
    assert settings.public_url == "https://homebrew.voronin.app"
    assert settings.id_issuer == "https://id.voronin.app"
    assert settings.secure_cookies is True
    assert settings.spa_dist is None


def test_settings_from_env_overrides():
    settings = Settings.from_env(
        {
            "HOMEBREW_DATABASE_URL": "postgresql://x/y",
            "HOMEBREW_ID_CLIENT_ID": "cid",
            "HOMEBREW_PUBLIC_URL": "http://localhost:8000",
            "HOMEBREW_ID_ISSUER": "http://id.local",
            "HOMEBREW_DND_JWKS_URL": "http://dnd.local/jwks",
            "HOMEBREW_SPA_DIST": "/srv/spa",
            "HOMEBREW_SECURE_COOKIES": "false",
        }
    )
    assert settings.public_url == "http://localhost:8000"
    assert settings.id_issuer == "http://id.local"
    assert settings.dnd_jwks_url == "http://dnd.local/jwks"
    assert settings.spa_dist == Path("/srv/spa")
    assert settings.secure_cookies is False


def test_settings_missing_database_url():
    with pytest.raises(KeyError):
        Settings.from_env({"HOMEBREW_ID_CLIENT_ID": "cid"})
