from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from identity.identity_fakes import LOGIN_KEY, fake_deps, make_settings

from homebrew.main import create_app
from homebrew.settings import Settings

REQUIRED = {
    "HOMEBREW_DATABASE_URL": "postgresql://x/y",
    "HOMEBREW_ID_CLIENT_ID": "cid",
    "HOMEBREW_LOGIN_KEY": LOGIN_KEY,
}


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
    assert settings.login_key == bytes.fromhex(LOGIN_KEY)


def test_settings_from_env_overrides():
    settings = Settings.from_env(
        {
            **REQUIRED,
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


@pytest.mark.parametrize("name", sorted(REQUIRED))
def test_settings_required(name: str):
    with pytest.raises(KeyError):
        Settings.from_env({key: value for key, value in REQUIRED.items() if key != name})


@pytest.mark.parametrize("key", ["ab" * 31, "not hex at all", "zz" * 32, ""])
def test_login_key_is_32_bytes_of_hex(key: str):
    with pytest.raises(ValueError, match="HOMEBREW_LOGIN_KEY"):
        Settings.from_env({**REQUIRED, "HOMEBREW_LOGIN_KEY": key})


def test_secrets_are_not_in_repr():
    settings = Settings.from_env({**REQUIRED, "HOMEBREW_DATABASE_URL": "postgresql://app:s3cret-pw@db/homebrew"})
    text = repr(settings)
    assert "s3cret-pw" not in text
    assert "postgresql://" not in text
    assert LOGIN_KEY not in text
    assert repr(settings.login_key) not in text


def test_umami_settings():
    default = make_settings()
    assert default.umami_website_id is None
    assert default.umami_script_url == "https://stats.voronin.app/script.js"

    configured = make_settings(
        HOMEBREW_UMAMI_WEBSITE_ID=" site-1 ", HOMEBREW_UMAMI_SCRIPT_URL="https://u.example/s.js"
    )
    assert configured.umami_website_id == "site-1"
    assert configured.umami_script_url == "https://u.example/s.js"
    assert make_settings(HOMEBREW_UMAMI_WEBSITE_ID="  ").umami_website_id is None
