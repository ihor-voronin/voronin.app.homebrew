"""Uvicorn's access log never carries a query string."""

import logging

from homebrew.web.access_log import LOGGER, StripQuery, install_access_log_filter


def uvicorn_record(path: str) -> logging.LogRecord:
    return logging.LogRecord(
        "uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:5000", "GET", path, "1.1", 200), None,
    )  # fmt: skip


def test_the_query_is_cut_from_the_logged_path() -> None:
    record = uvicorn_record("/api/v1/catalog?q=%D0%B7%D0%BE%D1%80%D1%8F&kind=spell")

    assert StripQuery().filter(record) is True

    assert record.getMessage() == '127.0.0.1:5000 - "GET /api/v1/catalog HTTP/1.1" 200'


def test_paths_without_a_query_and_odd_records_pass_unchanged() -> None:
    plain = uvicorn_record("/healthz")
    StripQuery().filter(plain)
    assert plain.getMessage() == '127.0.0.1:5000 - "GET /healthz HTTP/1.1" 200'
    other = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, "plain %s", ("x?y",), None)
    assert StripQuery().filter(other) is True
    assert other.getMessage() == "plain x?y"


def test_it_is_installed_once_on_the_access_logger_by_create_app(caplog) -> None:
    from identity.identity_fakes import fake_deps, make_settings

    from homebrew.main import create_app

    create_app(make_settings(), deps=fake_deps())
    create_app(make_settings(), deps=fake_deps())
    install_access_log_filter()

    assert [type(f) for f in logging.getLogger(LOGGER).filters].count(StripQuery) == 1
