"""`homebrew.imports.open5e`: applying batch files of open materials through the app's own services, on fakes."""

import io
import json
from contextlib import contextmanager
from pathlib import Path

import pytest
from authoring.fakes import FixedClock, at
from identity.identity_fakes import fake_deps

from homebrew.authoring.application.service import AuthoringService
from homebrew.authoring.domain.entry import EntrySource, source_entry_id
from homebrew.authoring.domain.errors import VersionConflict
from homebrew.catalog.infrastructure.memory import InMemoryCatalogStore
from homebrew.imports.open5e import (
    EXIT_ABORTED,
    EXIT_BUSY,
    EXIT_OK,
    EXIT_REJECTED,
    EXIT_USAGE,
    Streams,
    Target,
    batch_files,
    main,
    run,
)
from homebrew.main import wire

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


def draft(category: str = "spell", **changes) -> dict:
    return {**json.loads((DRAFTS / f"{category}.json").read_text(encoding="utf-8")), **changes}


def record(key: str, kind: str = "spell", **changes) -> dict:
    category = kind if (DRAFTS / f"{kind}.json").exists() else "spell"
    return {
        "source_key": key,
        "kind": kind,
        "draft": draft(category, name_uk=f"Чари {key}"),
        "source": SOURCE,
        **changes,
    }


def write(path: Path, records: list) -> Path:
    path.write_text(json.dumps({"records": records}, ensure_ascii=False), encoding="utf-8")
    return path


class RecordingRenderer:
    def __init__(self) -> None:
        self.drawn: list = []

    def render(self, content) -> bytes:
        self.drawn.append(content)
        return b"PNG"


class FlakyCatalogStore(InMemoryCatalogStore):
    """Fails the upserts of the entries in `failing` (each once), as a database hiccup would."""

    def __init__(self) -> None:
        super().__init__()
        self.failing: set[str] = set()

    def upsert(self, entry) -> None:
        if entry.entry_id in self.failing:
            self.failing.discard(entry.entry_id)
            raise RuntimeError("the catalog write failed")
        super().upsert(entry)


class World:
    def __init__(self) -> None:
        self.clock = FixedClock(at(2026, 12, 1))
        self.deps = fake_deps(self.clock)
        self.renderer = self.deps.card_renderer = RecordingRenderer()
        self.catalog = self.deps.catalog_store = FlakyCatalogStore()
        self.services = wire(self.deps)
        self.authoring: AuthoringService = self.services.authoring
        self.locks: list[bool] = []

    def run(self, *paths: Path, dry_run: bool = False, free: bool = True) -> tuple[int, str, str]:
        @contextmanager
        def lock():
            self.locks.append(free)
            yield free

        out, err = io.StringIO(), io.StringIO()
        target = Target(self.authoring, lock, self.services.catalog.reconcile)
        code = run(target, list(paths), dry_run=dry_run, streams=Streams(out, err))
        return code, out.getvalue(), err.getvalue()


@pytest.fixture
def w() -> World:
    return World()


def test_apply_creates_then_a_second_run_is_all_unchanged(w: World, tmp_path: Path) -> None:
    batch = write(tmp_path / "deepm-001.uk.json", [record("spells/deepm/a"), record("feats/deepm/b", "feat")])

    code, out, _ = w.run(batch)

    assert code == EXIT_OK
    assert f"{batch}: created 2, updated 0, unchanged 0, rejected 0" in out
    assert "total: created 2, updated 0, unchanged 0, rejected 0" in out
    entry = w.authoring.record(source_entry_id("spells/deepm/a")).entry
    assert (entry.category, entry.latest_version, entry.draft.name_uk) == ("spell", 1, "Чари spells/deepm/a")
    assert w.authoring.source_of(entry.id) == EntrySource(source_key="spells/deepm/a", **SOURCE)
    assert w.locks == [True]

    code, out, _ = w.run(batch)

    assert code == EXIT_OK
    assert "total: created 0, updated 0, unchanged 2, rejected 0" in out


def test_cards_are_drawn_on_apply(w: World, tmp_path: Path) -> None:
    w.run(write(tmp_path / "a.json", [record("spells/deepm/a")]))

    entry_id = source_entry_id("spells/deepm/a")
    assert (entry_id, 1) in w.deps.cards.pngs
    assert [card.credit for card in w.renderer.drawn] == [
        "Джерело: Deep Magic for 5th Edition, Kobold Press · OGL-1.0a"
    ]


def test_a_changed_translation_publishes_one_new_version(w: World, tmp_path: Path) -> None:
    w.run(write(tmp_path / "a.json", [record("spells/deepm/a"), record("spells/deepm/b")]))
    edited = record("spells/deepm/a", draft=draft(name_uk="Виправлена назва"))

    code, out, _ = w.run(write(tmp_path / "a.json", [edited, record("spells/deepm/b")]))

    assert code == EXIT_OK
    assert "total: created 0, updated 1, unchanged 1, rejected 0" in out
    assert w.authoring.record(source_entry_id("spells/deepm/a")).entry.latest_version == 2


def test_a_record_failing_the_contract_is_rejected_with_its_key_and_the_rest_applied(w: World, tmp_path: Path) -> None:
    broken = record("spells/deepm/broken", draft=draft(name_uk=""))
    batch = write(tmp_path / "a.json", [record("spells/deepm/a"), broken, record("spells/deepm/c")])

    code, out, _ = w.run(batch)

    assert code == EXIT_REJECTED
    assert f"{batch}: created 2, updated 0, unchanged 0, rejected 1" in out
    assert "  rejected spells/deepm/broken: name_uk" in out
    assert w.authoring.record(source_entry_id("spells/deepm/broken")) is None
    assert w.authoring.record(source_entry_id("spells/deepm/c")) is not None


@pytest.mark.parametrize(
    ("raw", "key", "reason"),
    [
        ("not an object", "#1", "обʼєкт"),
        ({"kind": "spell", "draft": {}, "source": SOURCE}, "#1", "source_key"),
        (record("k1", kind="monster"), "k1", "kind"),
        (record("k2", source="deepm"), "k2", "source"),
        (record("k3", source={**SOURCE, "license": "MIT"}), "k3", "license"),
        (record("k4", source={**SOURCE, "url": "javascript:alert(1)"}), "k4", "url"),
        (record("k5", source={k: v for k, v in SOURCE.items() if k != "publisher"}), "k5", "publisher"),
        (record("k6", source={**SOURCE, "source_key": "other"}), "k6", "source_key"),
        (record("k7", draft="text"), "k7", "Чернетка"),
        (record("k8", draft=draft(text_uk="x" * 300_000)), "k8", "завелика"),
        (record("k9", licence="CC-BY-4.0"), "k9", "невідомі поля licence"),
        (record("k10", source={**SOURCE, "titel": "x"}), "k10", "невідомі поля titel"),
    ],
)
def test_malformed_records_are_rejected_with_a_reason(
    w: World, tmp_path: Path, raw: object, key: str, reason: str
) -> None:
    code, out, _ = w.run(write(tmp_path / "a.json", [raw, record("spells/deepm/fine")]))

    assert code == EXIT_REJECTED
    [line] = [line for line in out.splitlines() if line.startswith("  rejected ")]
    assert line.startswith(f"  rejected {key}: ")
    assert reason in line
    assert "created 1" in out


def test_a_category_change_and_an_archived_entry_are_rejected(w: World, tmp_path: Path) -> None:
    w.run(write(tmp_path / "a.json", [record("spells/deepm/a"), record("spells/deepm/b")]))
    w.deps.entries.archive(source_entry_id("spells/deepm/b"), at(2026, 12, 1))
    feat = record("spells/deepm/a", kind="feat")
    archived = record("spells/deepm/b", draft=draft(name_uk="Нове"))

    code, out, _ = w.run(write(tmp_path / "b.json", [feat, archived]))

    assert code == EXIT_REJECTED
    assert "rejected 2" in out
    assert "  rejected spells/deepm/a: " in out
    assert "  rejected spells/deepm/b: " in out


def test_a_key_twice_in_one_run_is_rejected_the_second_time(w: World, tmp_path: Path) -> None:
    first = write(tmp_path / "a.json", [record("spells/deepm/a")])
    second = write(tmp_path / "b.json", [record("spells/deepm/a", draft=draft(name_uk="Інша"))])

    code, out, _ = w.run(first, second)

    assert code == EXIT_REJECTED
    assert f"  rejected spells/deepm/a: повторюється (уже в {first})" in out
    assert w.authoring.record(source_entry_id("spells/deepm/a")).entry.latest_version == 1


def test_a_file_that_is_not_a_batch_is_reported_and_the_others_applied(w: World, tmp_path: Path) -> None:
    bad_json = tmp_path / "a.json"
    bad_json.write_text("{not json", encoding="utf-8")
    no_records = write(tmp_path / "b.json", [])
    no_records.write_text('{"items": []}', encoding="utf-8")
    good = write(tmp_path / "c.json", [record("spells/deepm/a")])

    code, out, _ = w.run(bad_json, no_records, good)

    assert code == EXIT_REJECTED
    assert f"{bad_json}: not a batch file" in out
    assert f"{no_records}: not a batch file" in out
    assert f"{good}: created 1" in out
    assert "total: created 1, updated 0, unchanged 0, rejected 2" in out


def test_dry_run_writes_nothing_and_takes_no_lock(w: World, tmp_path: Path) -> None:
    batch = write(tmp_path / "a.json", [record("spells/deepm/a"), record("spells/deepm/bad", draft=draft(name_uk=""))])

    code, out, _ = w.run(batch, dry_run=True)

    assert code == EXIT_REJECTED
    assert "dry run: nothing was written" in out
    assert "total: created 1, updated 0, unchanged 0, rejected 1" in out
    assert w.deps.entries.entries == {}
    assert w.deps.cards.pngs == {}
    assert w.locks == []


def test_another_run_holding_the_lock_stops_this_one(w: World, tmp_path: Path) -> None:
    code, out, err = w.run(write(tmp_path / "a.json", [record("spells/deepm/a")]), free=False)

    assert code == EXIT_BUSY
    assert "another import is running" in err
    assert out == ""
    assert w.deps.entries.entries == {}


def test_a_changed_source_only_redraws_the_cards(w: World, tmp_path: Path) -> None:
    w.run(write(tmp_path / "a.json", [record("spells/deepm/a")]))
    entry_id = source_entry_id("spells/deepm/a")
    renamed = record("spells/deepm/a", source={**SOURCE, "document_title": "Deep Magic"})

    code, out, _ = w.run(write(tmp_path / "a.json", [renamed]))

    assert (code, "updated 1" in out) == (EXIT_OK, True)
    assert w.authoring.record(entry_id).entry.latest_version == 1
    assert w.deps.cards.pngs == {}  # dropped: drawn again on the next request, with the new credit
    w.services.cards.card(None, entry_id, 1)
    assert w.renderer.drawn[-1].credit == "Джерело: Deep Magic, Kobold Press · OGL-1.0a"


def test_no_files_is_a_usage_error(w: World) -> None:
    code, _, err = w.run()

    assert code == EXIT_USAGE
    assert "no batch files" in err


def test_batch_files_expands_directories_and_patterns(tmp_path: Path) -> None:
    for name in ("b.json", "a.json", "notes.txt"):
        (tmp_path / name).write_text("{}", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "c.json").write_text("{}", encoding="utf-8")

    assert batch_files([str(tmp_path)]) == [tmp_path / "a.json", tmp_path / "b.json", tmp_path / "sub" / "c.json"]
    assert batch_files([str(tmp_path / "*.json")]) == [tmp_path / "a.json", tmp_path / "b.json"]
    assert batch_files([str(tmp_path / "b.json"), str(tmp_path / "a.json")]) == [
        tmp_path / "b.json",
        tmp_path / "a.json",
    ]
    assert batch_files([str(tmp_path / "missing.json")]) == [tmp_path / "missing.json"]  # reported when read


def test_a_batch_file_with_a_bom_is_read(w: World, tmp_path: Path) -> None:
    batch = tmp_path / "a.json"
    batch.write_text(json.dumps({"records": [record("spells/deepm/a")]}, ensure_ascii=False), encoding="utf-8-sig")

    code, out, _ = w.run(batch)

    assert (code, f"{batch}: created 1" in out) == (EXIT_OK, True)


def test_any_domain_error_of_a_record_is_a_rejection(w: World, tmp_path: Path, monkeypatch) -> None:
    racing = source_entry_id("spells/deepm/race")
    add_version = w.deps.entries.add_version

    def conflicting(version):
        if version.entry_id == racing:
            raise VersionConflict(version.entry_id, version.n)
        add_version(version)

    monkeypatch.setattr(w.deps.entries, "add_version", conflicting)

    code, out, _ = w.run(write(tmp_path / "a.json", [record("spells/deepm/race"), record("spells/deepm/b")]))

    assert code == EXIT_REJECTED
    assert "  rejected spells/deepm/race: " in out
    assert "created 1" in out


def test_an_unexpected_failure_aborts_after_printing_what_was_done(w: World, tmp_path: Path, monkeypatch) -> None:
    create = w.deps.entries.create_imported
    calls = []

    def failing(*args):
        calls.append(args)
        if len(calls) == 2:
            raise RuntimeError("the database went away")
        create(*args)

    monkeypatch.setattr(w.deps.entries, "create_imported", failing)
    batch = write(tmp_path / "a.json", [record("spells/deepm/a"), record("spells/deepm/b"), record("spells/deepm/c")])

    code, out, err = w.run(batch)

    assert code == EXIT_ABORTED
    assert f"{batch}: created 1, updated 0, unchanged 0, rejected 0" in out
    assert "total so far: created 1" in out
    assert "aborted: RuntimeError: the database went away" in err
    assert "catalog reconciled" not in out


def test_a_writing_run_reconciles_the_catalog(w: World, tmp_path: Path) -> None:
    """A catalog row the subscriber had to drop (it failed) is back after the run, which a re-run alone (all
    `unchanged`, no events) would never do."""
    w.catalog.failing = {source_entry_id("spells/deepm/a")}

    code, out, _ = w.run(write(tmp_path / "a.json", [record("spells/deepm/a"), record("spells/deepm/b")]))

    assert code == EXIT_OK
    assert "catalog reconciled: 2 rows" in out
    assert w.catalog.ids() == {source_entry_id("spells/deepm/a"), source_entry_id("spells/deepm/b")}


def test_a_dry_run_does_not_reconcile(w: World, tmp_path: Path) -> None:
    code, out, _ = w.run(write(tmp_path / "a.json", [record("spells/deepm/a")]), dry_run=True)

    assert (code, "catalog reconciled" in out) == (EXIT_OK, False)


def test_a_failed_reconcile_aborts(w: World, tmp_path: Path, monkeypatch) -> None:
    def broken() -> int:
        raise RuntimeError("catalog down")

    monkeypatch.setattr(w.services.catalog, "reconcile", broken)

    code, out, err = w.run(write(tmp_path / "a.json", [record("spells/deepm/a")]))

    assert code == EXIT_ABORTED
    assert "total: created 1" in out
    assert "aborted: the catalog reconcile failed: RuntimeError: catalog down" in err


def test_main_reports_a_setup_failure_as_aborted(capsys) -> None:
    assert main(["apply", "batch.json"], env={}) == EXIT_ABORTED  # no HOMEBREW_DATABASE_URL

    assert "aborted: KeyError: 'HOMEBREW_DATABASE_URL'" in capsys.readouterr().err
