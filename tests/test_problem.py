"""Errors under /api are RFC 9457 problems (application/problem+json), never HTML and never a stack trace."""

import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from identity.identity_fakes import fake_deps, make_settings

from homebrew.main import create_app
from homebrew.shared.errors import Unauthorized

PROBLEM = "application/problem+json"


@pytest.fixture
def app() -> FastAPI:
    app = create_app(make_settings(), deps=fake_deps())

    @app.get("/api/v1/test/boom")
    def boom() -> None:
        raise RuntimeError("secret database password in a stack trace")

    @app.get("/api/v1/test/needs-sign-in")
    def needs_sign_in() -> None:
        raise Unauthorized

    @app.get("/api/v1/test/number/{n}")
    def number(n: int) -> dict[str, int]:
        return {"n": n}

    @app.get("/not-api/needs-sign-in")
    def not_api_needs_sign_in() -> None:
        raise Unauthorized

    @app.get("/not-api/boom")
    def not_api_boom() -> None:
        raise RuntimeError("outside /api")

    return app


def test_unhandled_exception_is_a_500_problem_without_details(app: FastAPI, caplog: pytest.LogCaptureFixture) -> None:
    client = TestClient(app)
    with caplog.at_level(logging.ERROR):
        response = client.get("/api/v1/test/boom")

    assert response.status_code == 500
    assert response.headers["content-type"] == PROBLEM
    assert response.json() == {
        "type": "about:blank",
        "status": 500,
        "title": "Щось зламалося з нашого боку",
        "detail": "Спробуйте ще раз за хвилину.",
        "instance": "/api/v1/test/boom",
        "code": "internal",
    }
    assert "secret" not in response.text
    assert "secret database password" in caplog.text  # logged on the server


def test_app_error_is_a_problem(app: FastAPI) -> None:
    response = TestClient(app).get("/api/v1/test/needs-sign-in")
    assert response.status_code == 401
    assert response.headers["content-type"] == PROBLEM
    assert response.json()["code"] == "unauthorized"


def test_http_exception_and_validation_are_problems(app: FastAPI) -> None:
    client = TestClient(app)

    missing = client.get("/api/v1/no-such-route")
    assert missing.status_code == 404
    assert missing.headers["content-type"] == PROBLEM
    assert (missing.json()["code"], missing.json()["instance"]) == ("not_found", "/api/v1/no-such-route")

    wrong_method = client.post("/api/v1/me")
    assert wrong_method.status_code == 405
    assert wrong_method.json()["code"] == "method_not_allowed"

    invalid = client.get("/api/v1/test/number/abc")
    assert invalid.status_code == 422
    assert invalid.headers["content-type"] == PROBLEM
    assert invalid.json()["code"] == "invalid"


def test_outside_api_errors_are_left_alone(app: FastAPI) -> None:
    client = TestClient(app, raise_server_exceptions=False)
    assert client.get("/nothing-here").headers["content-type"] != PROBLEM
    assert client.get("/not-api/boom").status_code == 500
    assert client.get("/not-api/boom").headers.get("content-type") != PROBLEM
    # AppError too: the brand's error pages outside /api come with the SPA (Task 10).
    outside = client.get("/not-api/needs-sign-in")
    assert outside.status_code == 500
    assert outside.headers.get("content-type") != PROBLEM
