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
    assert rows(pg, "SELECT count(*) FROM entry_versions WHERE card_png IS NOT NULL") == [(0,)]  # drawn when opened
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


PARENT, CHILD, CLASS, SUBCLASS = "species/a/catfolk", "species/a/malkin", "classes/a/marshal", "classes/a/banner"


def wave2(text_uk: str | None = None) -> list[dict]:
    """A base species and its subspecies (`parent_key`, its own numbers), a class and its subclass naming the spell
    of `KEYS` (`{"open5e": key}`): the child records first, as a file may have them."""
    species = json.loads((DRAFTS / "species.json").read_text(encoding="utf-8"))
    parent = {**species, "name_uk": "Котолюди", "name_en": "Catfolk"} | ({"text_uk": text_uk} if text_uk else {})
    abilities = dict.fromkeys(species["data"]["ability_increases"]) | {"charisma": 1}
    own = {"ability_fixed": {"cha": 1}, "skill_proficiencies": [], "languages": [], "languages_any_standard": 0}
    child = {
        **species,
        "name_uk": "Малкін",
        "name_en": "Malkin",
        "data": {**species["data"], "ability_increases": abilities, "size": None, "speed": None},
        "mechanics": {**species["mechanics"], **own, "size": [], "speed": None, "darkvision": 0, "resistances": []},
    }
    subclass = json.loads((DRAFTS / "subclass.json").read_text(encoding="utf-8"))
    spells = {"mode": "prepared", "by_level": {"3": [{"open5e": KEYS["spell"]}]}}
    subclass["data"] = {"class": None, "level": 3, "subclass_spells": spells}
    klass = json.loads((DRAFTS / "class.json").read_text(encoding="utf-8"))
    return [
        {"source_key": SUBCLASS, "kind": "subclass", "draft": subclass, "source": SOURCE, "parent_key": CLASS},
        {"source_key": CHILD, "kind": "species", "draft": child, "source": SOURCE, "parent_key": PARENT},
        {"source_key": PARENT, "kind": "species", "draft": parent, "source": SOURCE},
        {"source_key": CLASS, "kind": "class", "draft": klass, "source": SOURCE},
    ]


def test_wave2_parents_first_in_one_run_dry_run_alike_and_a_rerun_unchanged(
    env: dict[str, str], pg: Postgres, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Under the name locks of PostgreSQL: the dry run sees the run's own parents and spell, the run merges the
    subspecies with the version it leaves, and the same files again are all `unchanged` (parent_version stable)."""
    spells = write(tmp_path / "deepm-001.uk.json", [record("spell")])
    batch = write(tmp_path / "wave2-001.uk.json", wave2())

    assert main(["apply", "--dry-run", str(tmp_path)], env) == EXIT_OK
    assert "total: created 5, updated 0, unchanged 0, rejected 0" in capsys.readouterr().out
    assert rows(pg, "SELECT count(*) FROM entries") == [(0,)]

    assert main(["apply", str(tmp_path)], env) == EXIT_OK
    assert "total: created 5, updated 0, unchanged 0, rejected 0" in capsys.readouterr().out
    child, parent = source_entry_id(CHILD), source_entry_id(PARENT)
    found = rows(
        pg,
        "SELECT v.compendium->'data'->>'subrace_of', v.compendium->'data'->'homebrew'->>'parent_version', "
        f"v.mechanics->>'subrace_of' FROM entry_versions v WHERE v.entry_id = '{child}'",
    )
    assert found == [(f"homebrew/species/{parent}", "1", f"homebrew/species/{parent}")]
    assert rows(
        pg, f"SELECT compendium->'data'->>'class' FROM entry_versions WHERE entry_id = '{source_entry_id(SUBCLASS)}'"
    ) == [(f"homebrew/class/{source_entry_id(CLASS)}",)]

    assert main(["apply", str(spells), str(batch)], env) == EXIT_OK
    assert "total: created 0, updated 0, unchanged 5, rejected 0" in capsys.readouterr().out

    # A new translation of the parent: the dry run and the run both say the subspecies follows it.
    write(batch, wave2(text_uk="Нова історія котолюдів."))
    assert main(["apply", "--dry-run", str(batch)], env) == EXIT_OK
    assert "total: created 0, updated 2, unchanged 2, rejected 0" in capsys.readouterr().out
    assert main(["apply", str(batch)], env) == EXIT_OK
    assert "total: created 0, updated 2, unchanged 2, rejected 0" in capsys.readouterr().out
    assert rows(pg, f"SELECT max(n) FROM entry_versions WHERE entry_id = '{child}'") == [(2,)]


def test_wave2_a_name_clash_is_rejected_with_the_key(
    env: dict[str, str], pg: Postgres, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    records = wave2()
    records[1]["draft"] = {**records[1]["draft"], "name_uk": "Котолюди", "name_en": "Catfolk"}  # the parent's names
    batch = write(tmp_path / "a.uk.json", [records[1], records[2]])

    for args in (["apply", "--dry-run", str(batch)], ["apply", str(batch)]):
        assert main(args, env) == EXIT_REJECTED
        out = capsys.readouterr().out
        assert "total: created 1, updated 0, unchanged 0, rejected 1" in out
        assert f"  rejected {CHILD}: name_uk: " in out
    assert rows(pg, "SELECT count(*) FROM entries") == [(1,)]


def test_an_effects_overlay_is_merged_dry_run_alike_and_a_rerun_is_unchanged(
    env: dict[str, str], pg: Postgres, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The overlay next to a batch: its effects in the item's data (spell resolved to the run's wave-1 spell), a
    key not in the batch rejected with the key, a re-run all unchanged, a changed overlay one new version."""
    write(tmp_path / "deepm-001.uk.json", [record("spell"), record("item")])
    spell = {"id": "spell-1", "type": "spell", "spell": {"open5e": KEYS["spell"]}}

    def overlay(range_: int) -> None:
        sense = {"id": "sense-1", "type": "sense", "sense": "darkvision", "range": range_}
        effects = {"format": 1, "grants": [sense, spell], "coverage": "full"}
        records = [{"source_key": KEYS["item"], "effects": effects, "coverage": "full", "notes": []}]
        records.append({"source_key": "magicitems/deepm/elsewhere", "coverage": "partial", "notes": []})
        (tmp_path / "deepm-001.effects.json").write_text(json.dumps({"records": records}), encoding="utf-8")

    overlay(60)
    for args in (["apply", "--dry-run", str(tmp_path)], ["apply", str(tmp_path)]):
        assert main(args, env) == EXIT_REJECTED
        out = capsys.readouterr().out
        assert "total: created 2, updated 0, unchanged 0, rejected 1" in out
        assert "  rejected magicitems/deepm/elsewhere: оверлей ефектів: запису з таким source_key немає" in out
    item = source_entry_id(KEYS["item"])
    [(effects,)] = rows(pg, f"SELECT compendium->'data'->'effects' FROM entry_versions WHERE entry_id = '{item}'")
    assert effects["grants"][0]["range"] == 60
    assert effects["grants"][1]["spell"] == {"homebrew": source_entry_id(KEYS["spell"])}

    assert main(["apply", str(tmp_path)], env) == EXIT_REJECTED
    assert "total: created 0, updated 0, unchanged 2, rejected 1" in capsys.readouterr().out

    overlay(120)
    for args in (["apply", "--dry-run", str(tmp_path)], ["apply", str(tmp_path)]):
        assert main(args, env) == EXIT_REJECTED
        assert "total: created 0, updated 1, unchanged 1, rejected 1" in capsys.readouterr().out
    assert rows(pg, "SELECT entry_id, max(n) FROM entry_versions GROUP BY 1 HAVING max(n) > 1") == [(item, 2)]
