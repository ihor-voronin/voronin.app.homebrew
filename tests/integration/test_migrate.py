"""The migration runner and the schema against a real PostgreSQL 18 (`pytest -m integration`)."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

import psycopg
import pytest
from conftest import Postgres
from psycopg import errors
from psycopg_pool import PoolTimeout

from homebrew.db import migrate as migrations
from homebrew.db.postgres import PING_TIMEOUT_S, make_pool, ping

pytestmark = pytest.mark.integration

TABLES = ["entries", "entry_versions", "library_saves", "sessions", "users"]


def test_migrate_applies_then_noop(pg: Postgres) -> None:
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        assert migrations.pending(connection) == ["0001_initial", "0002_entries_draft_hash", "0003_visibility_public"]
        assert migrations.migrate(connection) == ["0001_initial", "0002_entries_draft_hash", "0003_visibility_public"]
        assert migrations.migrate(connection) == []
        assert migrations.pending(connection) == []
        found = connection.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'schema_migrations' "
            "ORDER BY 1"
        ).fetchall()
    assert [row[0] for row in found] == TABLES


def test_0003_allows_public_and_nothing_else(pg: Postgres) -> None:
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        migrations.migrate(connection)
        connection.execute("INSERT INTO users (sub, name) VALUES ('s1', 'Ann')")
        for n, visibility in enumerate(["private", "link", "public"]):
            connection.execute(
                "INSERT INTO entries (id, author_sub, category, draft, visibility) "
                "VALUES (%s, 's1', 'spell', '{}', %s)",
                (f"hb-aaaaaaaaa{'abc'[n]}", visibility),
            )
        with pytest.raises(errors.CheckViolation):
            connection.execute(
                "INSERT INTO entries (id, author_sub, category, draft, visibility) "
                "VALUES ('hb-aaaaaaaaad', 's1', 'spell', '{}', 'everyone')"
            )


def test_changed_applied_migration_refused(pg: Postgres, tmp_path: Path) -> None:
    folder = tmp_path / "migrations"
    shutil.copytree(migrations.default_directory(), folder)
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        migrations.migrate(connection, folder)
        with (folder / "0001_initial.sql").open("a", encoding="utf-8") as file:
            file.write("\n-- edited after it was applied\n")
        with pytest.raises(migrations.MigrationError):
            migrations.migrate(connection, folder)
        with pytest.raises(migrations.MigrationError):
            migrations.pending(connection, folder)


def test_app_role_cannot_ddl(pg: Postgres) -> None:
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        migrations.migrate(connection)
    with psycopg.connect(pg.app_url, autocommit=True) as app:
        with pytest.raises(errors.InsufficientPrivilege):
            app.execute("CREATE TABLE x()")
        with pytest.raises(errors.InsufficientPrivilege):
            app.execute("DROP TABLE users")
        # Data rights on all five tables.
        app.execute("INSERT INTO users (sub, name) VALUES ('s1', 'Ann')")
        app.execute("UPDATE users SET name = 'Anna' WHERE sub = 's1'")
        for table in TABLES:
            app.execute(f"SELECT 1 FROM {table}")
        app.execute("DELETE FROM users WHERE sub = 's1'")


def test_category_check(pg: Postgres) -> None:
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        migrations.migrate(connection)
        connection.execute("INSERT INTO users (sub, name) VALUES ('s1', 'Ann')")
        insert = "INSERT INTO entries (id, author_sub, category, draft) VALUES (%s, 's1', %s, '{}')"
        connection.execute(insert, ("hb-aaaaaaaaaa", "spell"))
        with pytest.raises(errors.CheckViolation):
            connection.execute(insert, ("hb-bbbbbbbbbb", "monster"))


def test_ping_answers_through_the_pool(pg: Postgres) -> None:
    pool = make_pool(pg.app_url)
    pool.open()
    try:
        ping(pool)
    finally:
        pool.close()


def test_ping_fails_fast_with_a_wrong_password(pg: Postgres) -> None:
    """A wrong `database.env`: `/healthz` must fail (503) within the image's health-check timeout."""
    wrong = pg.app_url.replace("://homebrew_app:", "://homebrew_app:wrong-", 1)
    assert wrong != pg.app_url
    pool = make_pool(wrong)
    pool.open()
    try:
        started = time.monotonic()
        with pytest.raises(PoolTimeout):
            ping(pool)
        assert time.monotonic() - started < PING_TIMEOUT_S + 1
    finally:
        pool.close()
