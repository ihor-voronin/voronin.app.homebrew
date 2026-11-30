"""Error reporting to Sentry: initialised only with a DSN, scrubbed before it leaves, only unexpected errors.

No real DSN and no network: a fake transport collects the envelopes and `scrub_event` is also called directly."""

import importlib
import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import sentry_sdk
from fastapi import FastAPI
from fastapi.testclient import TestClient
from identity.identity_fakes import fake_deps, make_settings
from sentry_sdk.transport import Transport

from homebrew.main import EXPECTED_ERRORS, create_app
from homebrew.shared.errors import Unauthorized
from homebrew.web.errors import scrub_event, sentry_script

FAKE_DSN = "https://publickey@sentry.invalid/1"
ENTRY = "hb-abcdefghij"
# Built at run time: a stack frame's source lines travel with an event, and they must not hold the values we look for.
SUB = "".join(["sub", "-123"])
EMAIL = "".join(["ole", "na@example.com"])
DRAFT_NAME = "".join(["Моя вог", "няна куля"])
QUERY = "".join(["Fire", "ball"])
HEADER = "".join(["X-Th", "ing"])
SESSION = "".join(["secret", "-session"])


class CollectingTransport(Transport):
    def __init__(self, options: dict[str, Any] | None = None) -> None:
        super().__init__(options)
        self.events: list[dict[str, Any]] = []

    def capture_envelope(self, envelope: Any) -> None:
        event = envelope.get_event()
        if event is not None:
            self.events.append(event)


@pytest.fixture(autouse=True)
def _no_client_left_behind() -> Iterator[None]:
    yield
    sentry_sdk.get_client().close()
    sentry_sdk.init()  # a disabled client again


@pytest.fixture
def transport() -> CollectingTransport:
    return CollectingTransport()


def app_with_dsn(transport: CollectingTransport, **env: str) -> FastAPI:
    settings = make_settings(HOMEBREW_SENTRY_DSN=FAKE_DSN, HOMEBREW_RELEASE="abc1234", **env)
    app = create_app(settings, deps=fake_deps(), error_transport=transport)

    @app.get("/api/v1/test/boom")
    def boom() -> None:
        raise RuntimeError("something broke")

    @app.get("/api/v1/test/needs-sign-in")
    def needs_sign_in() -> None:
        raise Unauthorized

    return app


def client(app: FastAPI) -> TestClient:
    return TestClient(app, base_url="https://testserver", raise_server_exceptions=False)


# --- initialisation -----------------------------------------------------------------------------------------------


def test_not_initialised_without_a_dsn(transport: CollectingTransport) -> None:
    app = create_app(make_settings(), deps=fake_deps(), error_transport=transport)

    @app.get("/api/v1/test/boom")
    def boom() -> None:
        raise RuntimeError("x")

    client(app).get("/api/v1/test/boom")
    sentry_sdk.flush()

    assert not sentry_sdk.get_client().is_active()
    assert transport.events == []


def test_initialised_with_the_agreed_options(transport: CollectingTransport) -> None:
    app_with_dsn(transport)
    options = sentry_sdk.get_client().options

    assert sentry_sdk.get_client().is_active()
    assert options["environment"] == "production"
    assert options["release"] == "abc1234"
    assert options["traces_sample_rate"] == 0
    assert options["profiles_sample_rate"] == 0
    # Not set: deprecated in sentry-sdk 2.77; unset it resolves to "no PII" and keeps the SDK's EventScrubber.
    # `data_collection` is not passed either: providing it switches the EventScrubber off.
    assert options.get("send_default_pii") in (None, False)
    collection = options.get("data_collection") or {}
    assert collection.get("provided_by_user", False) is False
    assert collection.get("user_info", False) is False
    assert options["max_request_body_size"] == "never"
    assert options["include_local_variables"] is False


def test_release_comes_from_the_environment_setting(transport: CollectingTransport) -> None:
    assert make_settings().release is None
    assert make_settings(HOMEBREW_RELEASE=" ").release is None
    assert make_settings(HOMEBREW_RELEASE="abc1234").release == "abc1234"


def test_settings_keep_the_dsns_out_of_repr() -> None:
    settings = make_settings(HOMEBREW_SENTRY_DSN=FAKE_DSN, HOMEBREW_SENTRY_WEB_DSN="https://webkey@sentry.invalid/2")
    assert "publickey" not in repr(settings)
    assert "webkey" not in repr(settings)
    assert settings.sentry_dsn == FAKE_DSN
    assert make_settings().sentry_dsn is None
    assert make_settings(HOMEBREW_SENTRY_DSN="  ").sentry_dsn is None


# --- what is reported ---------------------------------------------------------------------------------------------


def test_a_500_is_reported_once_and_still_answered_as_a_problem(transport: CollectingTransport) -> None:
    response = client(app_with_dsn(transport)).get("/api/v1/test/boom")
    sentry_sdk.flush()

    assert response.status_code == 500
    assert response.json()["code"] == "internal"
    assert len(transport.events) == 1
    (value,) = transport.events[0]["exception"]["values"]
    assert value["type"] == "RuntimeError"


def test_a_500_outside_api_is_reported_too(transport: CollectingTransport) -> None:
    app = app_with_dsn(transport)

    @app.get("/not-api/boom")
    def boom() -> None:
        raise RuntimeError("outside")

    assert client(app).get("/not-api/boom").status_code == 500
    sentry_sdk.flush()
    assert len(transport.events) == 1


def test_expected_failures_are_not_reported(transport: CollectingTransport) -> None:
    c = client(app_with_dsn(transport))

    assert c.get("/api/v1/test/needs-sign-in").status_code == 401  # AppError
    assert c.get("/api/v1/no-such-route").status_code == 404  # an HTTP 4xx
    assert c.post("/api/v1/me").status_code == 405
    assert c.get("/api/v1/entries/hb-aaaaaaaaaa/draft").status_code == 401
    assert c.get("/nothing-here").status_code == 404
    sentry_sdk.flush()

    assert transport.events == []


@pytest.mark.parametrize(
    "path",
    [
        "homebrew.shared.errors:Unauthorized",
        "homebrew.authoring.domain.errors:StaleDraft",
        "homebrew.authoring.domain.errors:NotFound",
        "homebrew.library.domain.errors:NotSaveable",
        "homebrew.publishing.domain.errors:InvalidDndToken",
        "homebrew.publishing.domain.errors:TooManyIds",
        "homebrew.identity.domain.errors:IdError",
    ],
)
def test_the_deny_list_covers_every_expected_error_family(transport: CollectingTransport, path: str) -> None:
    module, name = path.split(":")
    cls = getattr(importlib.import_module(module), name)
    assert issubclass(cls, EXPECTED_ERRORS)

    app_with_dsn(transport)
    sentry_sdk.capture_exception(cls.__new__(cls))
    sentry_sdk.flush()
    assert transport.events == []


def test_an_unexpected_error_is_reported(transport: CollectingTransport) -> None:
    app_with_dsn(transport)
    sentry_sdk.capture_exception(ValueError("a bug"))
    sentry_sdk.flush()
    assert len(transport.events) == 1


# --- the scrubber -------------------------------------------------------------------------------------------------


def dirty_event() -> dict[str, Any]:
    return {
        "user": {"id": "sub-123", "email": "olena@example.com", "username": "Олена"},
        "server_name": "host-1",
        "request": {
            "url": f"https://homebrew.voronin.app/e/{ENTRY}/edit?token=abc#frag",
            "method": "PUT",
            "query_string": "token=abc&name=Fireball",
            "cookies": {"homebrew_session": "secret"},
            "headers": {"Cookie": "homebrew_session=secret", "User-Agent": "x"},
            "data": {"name_uk": "Моя вогняна куля"},
            "env": {"REMOTE_ADDR": "1.2.3.4"},
        },
        "transaction": f"/e/{ENTRY}",
        "extra": {"entry_name": "Моя вогняна куля", "sub": "sub-123"},
        "contexts": {
            "runtime": {"name": "CPython", "version": "3.12"},
            "trace": {"trace_id": "t", "span_id": "s"},
            "character": {"character_name": "Грім", "email": "olena@example.com"},
            "custom": {"display_name": "Олена"},
        },
        "breadcrumbs": {
            "values": [
                {
                    "type": "http",
                    "category": "httplib",
                    "data": {"url": f"https://x/api/v1/entries/{ENTRY}", "status_code": 200, "body": "text"},
                },
                {
                    "type": "default",
                    "category": "navigation",
                    "message": f"to /e/{ENTRY}/edit",
                    "data": {"to": f"/e/{ENTRY}"},
                },
            ]
        },
        "exception": {
            "values": [
                {
                    "type": "RuntimeError",
                    "module": "homebrew.x",
                    "value": f"no row for /e/{ENTRY}",
                    "stacktrace": {"frames": [{"function": "f", "vars": {"name": "Вогняна куля"}}]},
                }
            ]
        },
    }


def test_scrub_drops_user_request_payload_and_unknown_contexts() -> None:
    event = scrub_event(dirty_event(), {})
    assert event is not None

    assert "user" not in event
    assert "server_name" not in event
    assert "extra" not in event
    request = event["request"]
    for key in ("cookies", "headers", "data", "query_string", "env"):
        assert key not in request
    assert request["method"] == "PUT"
    assert request["url"] == "https://homebrew.voronin.app/e/[id]/edit"
    assert set(event["contexts"]) == {"runtime", "trace"}


def test_scrub_templates_entry_ids_everywhere() -> None:
    event = scrub_event(dirty_event(), {})
    assert event is not None

    assert ENTRY not in json.dumps(event, ensure_ascii=False)
    assert event["transaction"] == "/e/[id]"
    assert event["exception"]["values"][0]["value"] == "no row for /e/[id]"
    crumbs = event["breadcrumbs"]["values"]
    assert crumbs[0]["data"] == {"url": "https://x/api/v1/entries/[id]", "status_code": 200}
    assert crumbs[1]["message"] == "to /e/[id]/edit"
    assert crumbs[1]["data"] == {"to": "/e/[id]"}


def test_scrub_leaves_no_personal_text_anywhere() -> None:
    text = json.dumps(scrub_event(dirty_event(), {}), ensure_ascii=False)
    for secret in ("olena", "sub-123", "Олена", "Грім", "Вогняна", "вогняна", "secret", "token=abc", "1.2.3.4"):
        assert secret not in text, secret


def test_scrub_drops_stack_frame_variables() -> None:
    event = scrub_event(dirty_event(), {})
    assert event is not None
    assert "vars" not in event["exception"]["values"][0]["stacktrace"]["frames"][0]


def test_scrub_drops_an_expected_error_found_in_the_hint() -> None:
    hint = {"exc_info": (Unauthorized, Unauthorized(), None)}
    assert scrub_event({"message": "x"}, hint, expected=EXPECTED_ERRORS) is None


def test_the_full_path_scrubs_what_the_transport_receives(transport: CollectingTransport) -> None:
    app = app_with_dsn(transport)

    @app.get("/api/v1/test/leak/{entry_id}")
    def leak(entry_id: str) -> None:
        sentry_sdk.set_user({"id": SUB, "email": EMAIL})
        sentry_sdk.set_extra("name", DRAFT_NAME)
        raise RuntimeError(f"cannot load /e/{entry_id}")

    c = client(app)
    c.cookies.set("homebrew_session", SESSION)
    response = c.get(f"/api/v1/test/leak/{ENTRY}?name={QUERY}", headers={HEADER: "x"})
    sentry_sdk.flush()

    assert response.status_code == 500
    (event,) = transport.events
    text = json.dumps(event, ensure_ascii=False)
    for secret in (ENTRY, EMAIL, SUB, DRAFT_NAME, SESSION, QUERY, HEADER):
        assert secret not in text, secret
    assert "user" not in event
    assert "[id]" in text


# --- what the page tells the browser ------------------------------------------------------------------------------


def test_script_only_with_a_web_dsn() -> None:
    assert sentry_script(make_settings()) == ""
    assert sentry_script(make_settings(HOMEBREW_SENTRY_DSN=FAKE_DSN)) == ""  # the API's DSN is not the browser's


def test_script_carries_dsn_release_and_environment() -> None:
    web = "https://webkey@sentry.invalid/2"
    tag = sentry_script(make_settings(HOMEBREW_SENTRY_WEB_DSN=web, HOMEBREW_RELEASE="abc1234"))
    payload = re.fullmatch(r'<script type="application/json" id="homebrew-errors">(.*)</script>', tag)
    assert payload
    assert json.loads(payload.group(1)) == {"dsn": web, "release": "abc1234", "environment": "production"}


def test_script_cannot_close_itself() -> None:
    tag = sentry_script(make_settings(HOMEBREW_SENTRY_WEB_DSN="https://k@x.invalid/</script><b>"))
    assert tag.count("</script>") == 1


INDEX = (
    '<!doctype html><html lang="uk"><head><meta charset="utf-8">'
    "<!--app-head--><title>dev</title><!--/app-head-->"
    '</head><body><div id="root"></div></body></html>'
)


def test_spa_pages_carry_the_script_and_status_pages_do_not(tmp_path: Path) -> None:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text(INDEX, encoding="utf-8")
    web = "https://webkey@sentry.invalid/2"
    settings = make_settings(HOMEBREW_SPA_DIST=str(tmp_path), HOMEBREW_SENTRY_WEB_DSN=web)
    c = client(create_app(settings, deps=fake_deps()))

    for path in ("/", "/library", "/new", f"/e/{ENTRY}/edit"):
        assert "homebrew-errors" in c.get(path).text, path
    missing = c.get("/nope")
    assert missing.status_code == 404
    assert "homebrew-errors" not in missing.text
    assert "webkey" not in missing.text

    plain = client(create_app(make_settings(HOMEBREW_SPA_DIST=str(tmp_path)), deps=fake_deps()))
    assert "homebrew-errors" not in plain.get("/").text


# --- free text of exceptions ---------------------------------------------------------------------------------------

SECRET_SUB = "".join(["secret", "-sub"])


def test_a_foreign_exception_is_reduced_to_its_type_name() -> None:
    event = {
        "exception": {
            "values": [
                {
                    "type": "UniqueViolation",
                    "module": "psycopg.errors",
                    "value": f"duplicate key\nDETAIL:  Key (sub)=({SECRET_SUB}) already exists.",
                }
            ]
        }
    }
    scrubbed = scrub_event(event, {})
    assert scrubbed is not None
    assert scrubbed["exception"]["values"][0]["value"] == "UniqueViolation"
    assert SECRET_SUB not in json.dumps(scrubbed)


def test_a_homebrew_exception_keeps_its_text_templated_and_cut() -> None:
    event = {
        "exception": {
            "values": [{"type": "Oops", "module": "homebrew.web.x", "value": f"bad /e/{ENTRY} " + "z" * 500}]
        },
        "message": "m" * 300,
        "logentry": {"message": "l" * 300, "params": [SECRET_SUB]},
    }
    scrubbed = scrub_event(event, {})
    assert scrubbed is not None
    value = scrubbed["exception"]["values"][0]["value"]
    assert value.startswith("bad /e/[id] z") and len(value) == 200
    assert len(scrubbed["message"]) == 200
    assert len(scrubbed["logentry"]["message"]) == 200
    assert "params" not in scrubbed["logentry"]


def test_a_psycopg_error_reaches_the_transport_without_its_detail(transport: CollectingTransport) -> None:
    from psycopg.errors import UniqueViolation

    app = app_with_dsn(transport)

    @app.get("/api/v1/test/dup")
    def dup() -> None:
        raise UniqueViolation(f"duplicate key\nDETAIL:  Key (sub)=({SECRET_SUB}) already exists.")

    assert client(app).get("/api/v1/test/dup").status_code == 500
    sentry_sdk.flush()
    (event,) = transport.events
    assert SECRET_SUB not in json.dumps(event, ensure_ascii=False)
    assert event["exception"]["values"][0]["value"] == "UniqueViolation"
