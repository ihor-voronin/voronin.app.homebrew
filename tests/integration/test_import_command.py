"""`python -m homebrew.imports.open5e apply` against a real PostgreSQL 18 (`pytest -m integration`): the command
as the app role, with the app's own dependencies and subscribers, so catalog rows and PNG cards are written."""

from __future__ import annotations

import json
from pathlib import Path

import psycopg
import pytest
from conftest import Postgres

from homebrew.authoring.domain.entry import source_entry_id
from homebrew.db import migrate as migrations
from homebrew.imports.open5e import EXIT_ABORTED, EXIT_BUSY, EXIT_OK, EXIT_REJECTED, LOCK_KEY, main
from homebrew.shared.system_authors import OPEN_MATERIALS_SUB

pytestmark = pytest.mark.integration

DRAFTS = Path(__file__).resolve().parents[1] / "authoring" / "fixtures"
SOURCE = {
    "document_key": "deepm",
    "document_title": "Deep Magic for 5th Edition",
    "publisher": "Kobold Press",
    "authors": "Dan Dillon, Chris Harris",
    "game_system": "5e-2014",
    "license": "OGL-1.0a",
    "url": "https://open5e.com/spells/deepm",
}
KEYS = {"spell": "spells/deepm/a", "item": "magicitems/deepm/b", "feat": "feats/deepm/c"}


def record(kind: str, **draft_changes) -> dict:
    draft = json.loads((DRAFTS / f"{kind}.json").read_text(encoding="utf-8"))
    return {"source_key": KEYS[kind], "kind": kind, "draft": {**draft, **draft_changes}, "source": SOURCE}


def write(path: Path, records: list) -> Path:
    path.write_text(json.dumps({"records": records}, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.fixture
def env(pg: Postgres) -> dict[str, str]:
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        migrations.migrate(connection)
    return {
        "HOMEBREW_DATABASE_URL": pg.app_url,  # the app role, as on the server (database.env)
        "HOMEBREW_ID_CLIENT_ID": "cid",
        "HOMEBREW_LOGIN_KEY": "a1" * 32,
    }


def rows(pg: Postgres, sql: str) -> list[tuple]:
    with psycopg.connect(pg.owner_url) as connection:
        return connection.execute(sql).fetchall()


def test_apply_writes_entries_sources_catalog_rows_and_cards(
    env: dict[str, str], pg: Postgres, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    batch = write(tmp_path / "deepm-001.uk.json", [record("spell"), record("item"), record("feat")])

    assert main(["apply", str(tmp_path)], env) == EXIT_OK

    out = capsys.readouterr().out
    assert f"{batch}: created 3, updated 0, unchanged 0, rejected 0" in out
    assert "catalog reconciled: 3 rows" in out
    ids = sorted(source_entry_id(key) for key in KEYS.values())
    assert rows(pg, "SELECT entry_id, author_sub FROM catalog_entries ORDER BY 1") == [
        (entry_id, OPEN_MATERIALS_SUB) for entry_id in ids
    ]
    assert rows(pg, "SELECT entry_id FROM entry_versions WHERE card_png IS NOT NULL ORDER BY 1") == [
        (entry_id,) for entry_id in ids
    ]
    assert rows(pg, "SELECT count(*) FROM entry_sources") == [(3,)]
    assert rows(pg, "SELECT DISTINCT visibility FROM entries") == [("public",)]

    # Again: nothing changes. With one translation edited: exactly one new version.
    assert main(["apply", str(batch)], env) == EXIT_OK
    assert "total: created 0, updated 0, unchanged 3, rejected 0" in capsys.readouterr().out
    write(batch, [record("spell", name_uk="Виправлена назва"), record("item"), record("feat")])
    assert main(["apply", str(batch)], env) == EXIT_OK
    assert "total: created 0, updated 1, unchanged 2, rejected 0" in capsys.readouterr().out
    assert rows(pg, "SELECT entry_id, max(n) FROM entry_versions GROUP BY 1 HAVING max(n) > 1") == [
        (source_entry_id(KEYS["spell"]), 2)
    ]
    assert rows(pg, f"SELECT name_uk FROM catalog_entries WHERE entry_id = '{source_entry_id(KEYS['spell'])}'") == [
        ("Виправлена назва",)
    ]


def test_a_rejected_record_leaves_the_rest_applied(
    env: dict[str, str], pg: Postgres, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    batch = write(tmp_path / "a.uk.json", [record("spell", name_uk=""), record("feat")])

    assert main(["apply", str(batch)], env) == EXIT_REJECTED

    assert f"  rejected {KEYS['spell']}: " in capsys.readouterr().out
    assert rows(pg, "SELECT entry_id FROM catalog_entries") == [(source_entry_id(KEYS["feat"]),)]


def test_dry_run_writes_nothing(
    env: dict[str, str], pg: Postgres, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    batch = write(tmp_path / "a.uk.json", [record("spell"), record("feat")])

    assert main(["apply", "--dry-run", str(batch)], env) == EXIT_OK

    assert "total: created 2, updated 0, unchanged 0, rejected 0" in capsys.readouterr().out
    assert rows(pg, "SELECT count(*) FROM entries") == [(0,)]


def test_a_second_run_stops_while_the_lock_is_held(
    env: dict[str, str], pg: Postgres, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    batch = write(tmp_path / "a.uk.json", [record("spell")])
    with psycopg.connect(pg.app_url, autocommit=True) as other:  # another run, as the same role
        other.execute("SELECT pg_advisory_lock(%s)", (LOCK_KEY,))

        assert main(["apply", str(batch)], env) == EXIT_BUSY

        assert "another import is running" in capsys.readouterr().err
        assert rows(pg, "SELECT count(*) FROM entries") == [(0,)]
    # The holder is gone (its session ended): the next run takes the lock.
    assert main(["apply", str(batch)], env) == EXIT_OK


def test_a_dropped_catalog_row_is_back_after_the_run(
    env: dict[str, str], pg: Postgres, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The case the app's startup used to be the only repair for: a row is missing although its entry is public and
    unchanged. A re-run writes no entry (all `unchanged`) but reconciles the catalog."""
    batch = write(tmp_path / "a.uk.json", [record("spell"), record("feat")])
    assert main(["apply", str(batch)], env) == EXIT_OK
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        connection.execute("DELETE FROM catalog_entries WHERE entry_id = %s", (source_entry_id(KEYS["spell"]),))

    assert main(["apply", str(batch)], env) == EXIT_OK

    out = capsys.readouterr().out
    assert "total: created 0, updated 0, unchanged 2, rejected 0" in out
    assert rows(pg, "SELECT count(*) FROM catalog_entries") == [(2,)]


def test_an_unreachable_database_is_an_abort(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    env = {
        "HOMEBREW_DATABASE_URL": "postgresql://nobody:wrong@127.0.0.1:1/none?connect_timeout=1",
        "HOMEBREW_ID_CLIENT_ID": "cid",
        "HOMEBREW_LOGIN_KEY": "a1" * 32,
    }

    assert main(["apply", str(write(tmp_path / "a.uk.json", [record("spell")]))], env) == EXIT_ABORTED

    assert "aborted: " in capsys.readouterr().err


def test_withdraw_takes_a_document_off_the_site_and_it_stays_off(
    env: dict[str, str], pg: Postgres, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    batch = write(tmp_path / "a.uk.json", [record("spell"), record("item"), record("feat")])
    assert main(["apply", str(batch)], env) == EXIT_OK

    assert main(["withdraw", "--document", "deepm"], env) == EXIT_OK

    out = capsys.readouterr().out
    assert "total: withdrawn 3, unchanged 0, unknown 0" in out
    assert "catalog reconciled: 0 rows" in out
    assert rows(pg, "SELECT count(*) FROM catalog_entries") == [(0,)]
    assert rows(pg, "SELECT count(*) FROM entries WHERE archived_at IS NULL") == [(0,)]
    assert rows(pg, "SELECT count(*) FROM entry_versions WHERE card_png IS NOT NULL") == [(0,)]
    assert rows(pg, "SELECT count(*) FROM entry_sources") == [(3,)]  # forks keep their credit
    assert main(["withdraw", KEYS["spell"]], env) == EXIT_OK  # idempotent
    assert f"unchanged {KEYS['spell']}" in capsys.readouterr().out
    assert main(["apply", str(batch)], env) == EXIT_REJECTED  # an apply does not bring them back
    assert rows(pg, "SELECT count(*) FROM catalog_entries") == [(0,)]
    assert main(["withdraw", "--document", "nothing"], env) == EXIT_REJECTED
