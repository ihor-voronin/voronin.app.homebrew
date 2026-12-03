"""The migration runner and the schema against a real PostgreSQL 18 (`pytest -m integration`)."""

from __future__ import annotations

import json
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

#: The migrations these tests know, in order; `every()` is them and any later one (a new one breaks no test here).
ALL = [
    "0001_initial",
    "0002_entries_draft_hash",
    "0003_visibility_public",
    "0004_catalog",
    "0005_entry_sources",
    "0006_catalog_game_system",
    "0007_catalog_search_popular",
    "0008_catalog_effect_facets",
    "0009_catalog_author_handle",
    "0010_cards_languages",
    "0011_cards_markdown",
]


def every() -> list[str]:
    """Every migration of the package, in order: `ALL` first."""
    labels = [migration.label for migration in migrations.load()]
    assert labels[: len(ALL)] == ALL
    return labels


TABLES = [
    "catalog_author_handles",
    "catalog_entries",
    "entries",
    "entry_sources",
    "entry_versions",
    "library_saves",
    "sessions",
    "users",
]
SOURCE_ROW = (
    "INSERT INTO entry_sources (entry_id, source_key, document_key, document_title, publisher, authors, "
    "game_system, license, url, imported_at) "
    "VALUES (%s, 'k', 'd', 't', 'p', 'a', 'a5e', 'OGL-1.0a', 'https://example.com/', now())"
)


def test_migrate_applies_then_noop(pg: Postgres) -> None:
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        assert migrations.pending(connection) == every()
        assert migrations.migrate(connection) == every()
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


def test_0010_drops_the_stored_cards_of_species_and_backgrounds_only(pg: Postgres, tmp_path: Path) -> None:
    before = tmp_path / "migrations"
    before.mkdir()
    for file in migrations.default_directory().glob("*.sql"):
        if file.name < "0010":
            shutil.copy(file, before / file.name)
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        migrations.migrate(connection, before)
        connection.execute("INSERT INTO users (sub, name) VALUES ('s1', 'Ann')")
        kinds = {"hb-aaaaaaaaaa": "species", "hb-bbbbbbbbbb": "background", "hb-cccccccccc": "spell"}
        for entry_id, category in kinds.items():
            connection.execute(
                "INSERT INTO entries (id, author_sub, category, draft, latest_version) VALUES (%s, 's1', %s, '{}', 1)",
                (entry_id, category),
            )
            connection.execute(
                "INSERT INTO entry_versions (entry_id, n, compendium, hash, card_png) VALUES (%s, 1, '{}', 'h', %s)",
                (entry_id, b"png bytes"),
            )

        assert every()[9] == "0010_cards_languages"
        shutil.copy(migrations.default_directory() / "0010_cards_languages.sql", before)
        assert migrations.migrate(connection, before) == ["0010_cards_languages"]  # alone: 0011 drops every card

        stored = connection.execute(
            "SELECT entry_id, card_png IS NOT NULL FROM entry_versions ORDER BY entry_id"
        ).fetchall()
        assert migrations.migrate(connection) == every()[10:]
    assert stored == [("hb-aaaaaaaaaa", False), ("hb-bbbbbbbbbb", False), ("hb-cccccccccc", True)]


def test_0011_drops_every_stored_card_and_nothing_else(pg: Postgres, tmp_path: Path) -> None:
    before = tmp_path / "migrations"
    before.mkdir()
    for file in migrations.default_directory().glob("*.sql"):
        if file.name < "0011":
            shutil.copy(file, before / file.name)
    texts = {
        "hb-aaaaaaaaaa": "**Сила.** +1.",
        "hb-bbbbbbbbbb": "|К10|Зв’язок|\n|---|---|\n|1|Наставник|",
        "hb-cccccccccc": "Подоба жаху*, ектоплазма*.",  # footnote asterisks: drawn as typed now
        "hb-dddddddddd": "Просто текст.",
        "hb-eeeeeeeeee": None,
    }
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        migrations.migrate(connection, before)
        connection.execute("INSERT INTO users (sub, name) VALUES ('s1', 'Ann')")
        for entry_id, text in texts.items():
            compendium = json.dumps({} if text is None else {"text_uk": text})
            connection.execute(
                "INSERT INTO entries (id, author_sub, category, draft, latest_version) "
                "VALUES (%s, 's1', 'feat', '{}', 2)",
                (entry_id,),
            )
            for n, png in ((1, b"png bytes"), (2, None)):  # a version without a stored card stays without one
                connection.execute(
                    "INSERT INTO entry_versions (entry_id, n, compendium, hash, card_png) "
                    "VALUES (%s, %s, %s, 'h', %s)",
                    (entry_id, n, compendium, png),
                )

        assert migrations.migrate(connection) == every()[10:]
        assert every()[10] == "0011_cards_markdown"

        stored = connection.execute(
            "SELECT entry_id, n, card_png IS NOT NULL, compendium ->> 'text_uk', hash FROM entry_versions "
            "ORDER BY entry_id, n"
        ).fetchall()
    assert stored == [(entry_id, n, False, text, "h") for entry_id, text in texts.items() for n in (1, 2)]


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
        # Data rights on every table.
        app.execute("INSERT INTO users (sub, name) VALUES ('s1', 'Ann')")
        app.execute("UPDATE users SET name = 'Anna' WHERE sub = 's1'")
        for table in TABLES:
            app.execute(f"SELECT 1 FROM {table}")
        app.execute(
            "INSERT INTO entries (id, author_sub, category, draft) VALUES ('hb-aaaaaaaaaa', 's1', 'spell', '{}')"
        )
        app.execute(SOURCE_ROW, ("hb-aaaaaaaaaa",))
        app.execute("UPDATE entry_sources SET license = 'CC-BY-4.0' WHERE entry_id = 'hb-aaaaaaaaaa'")
        app.execute("DELETE FROM entry_sources WHERE entry_id = 'hb-aaaaaaaaaa'")
        app.execute("DELETE FROM entries WHERE id = 'hb-aaaaaaaaaa'")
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


def test_0005_on_a_live_0004_database(pg: Postgres, tmp_path: Path) -> None:
    """The release migrates a database that already has users and entries (0001..0004 applied): the provenance table
    appears empty, and the system author's row is there for imported entries to reference."""
    for file in sorted(migrations.default_directory().glob("000[1234]_*.sql")):
        shutil.copy(file, tmp_path / file.name)
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        assert migrations.migrate(connection, tmp_path) == ALL[:4]
        connection.execute("INSERT INTO users (sub, name) VALUES ('s1', 'Ann')")
        connection.execute(
            "INSERT INTO entries (id, author_sub, category, draft, visibility) "
            "VALUES ('hb-aaaaaaaaaa', 's1', 'spell', '{}', 'public')"
        )
        assert migrations.pending(connection) == every()[4:]
        assert migrations.migrate(connection) == every()[4:]
        assert migrations.pending(connection) == []
        assert connection.execute("SELECT count(*) FROM entry_sources").fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM entries").fetchone() == (1,)
        system = connection.execute("SELECT name FROM users WHERE sub = 'system:open-materials'").fetchone()
        assert system == ("Відкриті матеріали",)
    with psycopg.connect(pg.app_url, autocommit=True) as app:  # the app role writes an imported entry
        app.execute(
            "INSERT INTO entries (id, author_sub, category, draft, visibility) "
            "VALUES ('hb-bbbbbbbbbb', 'system:open-materials', 'spell', '{}', 'public')"
        )
        app.execute(SOURCE_ROW, ("hb-bbbbbbbbbb",))
        with pytest.raises(errors.UniqueViolation):  # one entry per source_key
            app.execute(SOURCE_ROW, ("hb-aaaaaaaaaa",))
