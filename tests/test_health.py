from dataclasses import replace
from pathlib import Path

import psycopg_pool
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


def test_healthz_checks_the_database():
    pings: list[int] = []
    deps = replace(fake_deps(), db_ping=lambda: pings.append(1))

    response = TestClient(create_app(make_settings(), deps=deps)).get("/healthz")

    assert response.status_code == 200
    assert pings == [1]


def test_healthz_503_when_the_database_fails(caplog: pytest.LogCaptureFixture):
    def failing() -> None:
        raise psycopg_pool.PoolTimeout("couldn't get a connection after 1.50 sec")

    deps = replace(fake_deps(), db_ping=failing)

    response = TestClient(create_app(make_settings(), deps=deps)).get("/healthz")

    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert (body["status"], body["code"], body["instance"]) == (503, "unavailable", "/healthz")
    assert "PoolTimeout" in caplog.text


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


def test_ga_settings():
    assert make_settings().ga_id is None
    assert make_settings(HOMEBREW_GA_ID=" G-TEST123 ").ga_id == "G-TEST123"
    assert make_settings(HOMEBREW_GA_ID="  ").ga_id is None
    assert not hasattr(make_settings(), "umami_website_id")


def test_contract_dir_setting():
    assert make_settings().contract_dir is None
    assert make_settings(HOMEBREW_CONTRACT_DIR="/app/contract").contract_dir == Path("/app/contract")


def test_module_app_is_built_from_the_environment(monkeypatch: pytest.MonkeyPatch):
    """`uvicorn homebrew.main:app`: importing the module needs no environment; `app` reads it on first access."""
    from homebrew import main

    for key, value in REQUIRED.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delitem(main.__dict__, "app", raising=False)
    try:
        app = main.app
        assert app.state.settings.id_client_id == "cid"
        assert main.app is app
    finally:
        main.__dict__.pop("app", None)
    with pytest.raises(AttributeError):
        _ = main.not_there
