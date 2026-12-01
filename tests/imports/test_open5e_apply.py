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
from homebrew.catalog.infrastructure.memory import InMemoryCatalogStore
from homebrew.imports.open5e import (
    EXIT_ABORTED,
    EXIT_BUSY,
    EXIT_OK,
    EXIT_REJECTED,
    EXIT_USAGE,
    Streams,
    Target,
    UsageError,
    batch_files,
    main,
    run,
    withdraw,
)
from homebrew.main import wire
from homebrew.shared.licenses import license_texts, repo_licenses_dir
from tools.open5e.common import INCLUDED

#: The repository's license texts, as the image carries them.
LICENSES = license_texts(repo_licenses_dir())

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
        self.services = wire(self.deps, draw_cards=False)  # as the command wires it
        self.authoring: AuthoringService = self.services.authoring
        self.locks: list[bool] = []

        self.licenses = dict(LICENSES)

    def target(self, free: bool) -> Target:
        @contextmanager
        def lock():
            self.locks.append(free)
            yield free

        return Target(self.authoring, lock, self.licenses, self.services.catalog.reconcile)

    def run(self, *paths: Path, dry_run: bool = False, free: bool = True) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        code = run(self.target(free), list(paths), dry_run=dry_run, streams=Streams(out, err))
        return code, out.getvalue(), err.getvalue()

    def withdraw(self, *keys: str, dry_run: bool = False, free: bool = True) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        code = withdraw(self.target(free), list(keys), dry_run=dry_run, streams=Streams(out, err))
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


def test_cards_are_drawn_on_their_first_request_not_on_apply(w: World, tmp_path: Path) -> None:
    w.run(write(tmp_path / "a.json", [record("spells/deepm/a")]))

    entry_id = source_entry_id("spells/deepm/a")
    assert (w.deps.cards.pngs, w.renderer.drawn) == ({}, [])  # thousands of versions: only what people open

    w.services.cards.card(None, entry_id, 1)  # what GET …/versions/1/card.png does

    assert (entry_id, 1) in w.deps.cards.pngs
    assert [card.credit for card in w.renderer.drawn] == [
        "OGL-1.0a · Джерело: Deep Magic for 5th Edition, Kobold Press"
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


def test_a_species_under_a_name_a_player_already_sees_is_rejected_with_the_reason(w: World, tmp_path: Path) -> None:
    """Both drafts keep the fixture's English name: dnd shows «Українська (English)», so it may not repeat."""
    first, second = record("species/toh/a", "species"), record("species/toh/b", "species")

    code, out, _ = w.run(write(tmp_path / "a.json", [first, second]))

    assert code == EXIT_REJECTED
    taken = f"name_en: Назва «Frostborn» уже є у відкритому записі {source_entry_id('species/toh/a')}: змініть назву"
    assert f"  rejected species/toh/b: {taken}" in out
    assert w.deps.entries.get(source_entry_id("species/toh/b")) is None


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
    w.services.cards.card(None, entry_id, 1)  # someone opened it: stored
    assert (entry_id, 1) in w.deps.cards.pngs
    renamed = record("spells/deepm/a", source={**SOURCE, "document_title": "Deep Magic"})

    code, out, _ = w.run(write(tmp_path / "a.json", [renamed]))

    assert (code, "updated 1" in out) == (EXIT_OK, True)
    assert w.authoring.record(entry_id).entry.latest_version == 1
    assert w.deps.cards.pngs == {}  # dropped: drawn again on the next request, with the new credit
    w.services.cards.card(None, entry_id, 1)
    assert w.renderer.drawn[-1].credit == "OGL-1.0a · Джерело: Deep Magic, Kobold Press"


def test_no_files_is_a_usage_error(w: World) -> None:
    code, _, err = w.run()

    assert code == EXIT_USAGE
    assert "no batch files" in err


def test_batch_files_expands_directories_and_patterns(tmp_path: Path) -> None:
    for name in ("b.uk.json", "a.uk.json", "notes.txt", "a.en.json", "plain.json"):
        (tmp_path / name).write_text("{}", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "c.uk.json").write_text("{}", encoding="utf-8")

    # A directory gives only the translations (`*.uk.json`): the English sources and stray files stay out.
    assert batch_files([str(tmp_path)]) == [
        tmp_path / "a.uk.json",
        tmp_path / "b.uk.json",
        tmp_path / "sub" / "c.uk.json",
    ]
    assert batch_files([str(tmp_path / "*.uk.json")]) == [tmp_path / "a.uk.json", tmp_path / "b.uk.json"]
    assert batch_files([str(tmp_path / "b.uk.json"), str(tmp_path / "a.uk.json")]) == [
        tmp_path / "b.uk.json",
        tmp_path / "a.uk.json",
    ]
    assert batch_files([str(tmp_path / "missing.uk.json")]) == [tmp_path / "missing.uk.json"]  # reported when read


def test_a_pattern_over_a_mixed_directory_takes_only_the_translations(tmp_path: Path) -> None:
    """The kind directories hold the English sources beside the translations: `*.json` must not apply English."""
    for name in ("deepm-001.en.json", "deepm-001.uk.json", "deepm-002.en.json", "deepm-002.uk.json"):
        (tmp_path / name).write_text("{}", encoding="utf-8")

    assert batch_files([str(tmp_path / "*.json")]) == [tmp_path / "deepm-001.uk.json", tmp_path / "deepm-002.uk.json"]
    assert batch_files([str(tmp_path / "*.en.json")]) == []


@pytest.mark.parametrize("name", ["deepm-001.en.json", "plain.json", "_excluded/spell/kp-001.uk.json"])
def test_a_named_file_that_is_not_a_translation_batch_is_a_usage_error(
    tmp_path: Path, name: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(UsageError, match="not a translation batch"):
        batch_files([str(tmp_path / name)])

    assert main(["apply", str(tmp_path / name)], env={}) == EXIT_USAGE  # before any setting or connection
    assert "not a translation batch" in capsys.readouterr().err


def test_a_directory_skips_everything_under_excluded(tmp_path: Path) -> None:
    (tmp_path / "spell").mkdir()
    (tmp_path / "spell" / "a.uk.json").write_text("{}", encoding="utf-8")
    (tmp_path / "_excluded" / "spell").mkdir(parents=True)
    (tmp_path / "_excluded" / "spell" / "b.uk.json").write_text("{}", encoding="utf-8")

    assert batch_files([str(tmp_path)]) == [tmp_path / "spell" / "a.uk.json"]
    # Even when the excluded directory itself is the one given: the import never picks those up by a directory.
    assert batch_files([str(tmp_path / "_excluded")]) == []
    assert batch_files([str(tmp_path / "_excluded" / "*" / "*.uk.json")]) == []


# --- license texts --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        ({**SOURCE, "document_key": "kp"}, "немає тексту ліцензії OGL-1.0a документа kp"),  # excluded: no Section 15
        ({**SOURCE, "license": "CC-BY-4.0"}, "немає тексту ліцензії CC-BY-4.0 документа deepm"),  # no such heading
        ({**SOURCE, "license": "ORC"}, "немає тексту ліцензії ORC документа deepm"),
    ],
)
def test_a_record_whose_document_has_no_license_text_is_rejected(
    w: World, tmp_path: Path, source: dict, reason: str
) -> None:
    code, out, _ = w.run(write(tmp_path / "a.uk.json", [record("x/kp/a", source=source), record("spells/deepm/b")]))

    assert code == EXIT_REJECTED
    assert f"  rejected x/kp/a: {reason}" in out
    assert "created 1" in out
    assert w.authoring.record(source_entry_id("x/kp/a")) is None


def test_an_ogl_record_needs_the_ogl_text_too(w: World, tmp_path: Path) -> None:
    w.licenses = {key: text for key, text in LICENSES.items() if key != "OGL-1.0a"}

    code, _, err = w.run(write(tmp_path / "a.uk.json", [record("spells/deepm/a")]))

    assert code == EXIT_ABORTED
    assert "no license texts (OGL-1.0a.md is missing)" in err
    assert w.deps.entries.entries == {}


def test_every_included_document_of_the_repo_has_its_text() -> None:
    assert {"OGL-1.0a", *INCLUDED} <= set(LICENSES)


# --- withdraw ------------------------------------------------------------------------------------------------------


def test_withdraw_archives_with_events_and_sticks(w: World, tmp_path: Path) -> None:
    batch = write(tmp_path / "a.uk.json", [record("spells/deepm/a"), record("spells/deepm/b")])
    w.run(batch)
    entry_id = source_entry_id("spells/deepm/a")
    w.services.cards.card(None, entry_id, 1)
    assert (entry_id, 1) in w.deps.cards.pngs

    code, out, _ = w.withdraw("spells/deepm/a", "spells/deepm/nope")

    assert code == EXIT_REJECTED  # a key that was never imported (a typo?)
    assert "withdrawn spells/deepm/a" in out
    assert "unknown spells/deepm/nope" in out
    assert "total: withdrawn 1, unchanged 0, unknown 1" in out
    assert "catalog reconciled: 1 rows" in out
    assert w.authoring.record(entry_id).entry.archived_at is not None
    assert w.catalog.ids() == {source_entry_id("spells/deepm/b")}
    assert (entry_id, 1) not in w.deps.cards.pngs
    assert w.authoring.source_of(entry_id) is not None  # forks keep their credit

    code, out, _ = w.withdraw("spells/deepm/a")
    assert (code, "unchanged spells/deepm/a" in out) == (EXIT_OK, True)
    code, out, _ = w.run(batch)  # a later apply of the same file does not bring it back
    assert code == EXIT_REJECTED
    assert "  rejected spells/deepm/a: " in out
    assert w.authoring.record(entry_id).entry.archived_at is not None


def test_withdraw_dry_run_writes_nothing_and_takes_no_lock(w: World, tmp_path: Path) -> None:
    w.run(write(tmp_path / "a.uk.json", [record("spells/deepm/a")]))
    w.locks.clear()

    code, out, _ = w.withdraw("spells/deepm/a", dry_run=True)

    assert (code, "withdrawn spells/deepm/a" in out, "dry run: nothing was written" in out) == (EXIT_OK, True, True)
    assert w.authoring.record(source_entry_id("spells/deepm/a")).entry.archived_at is None
    assert w.locks == []


def test_withdraw_waits_for_no_one(w: World) -> None:
    code, _, err = w.withdraw("spells/deepm/a", free=False)

    assert (code, "another import is running" in err) == (EXIT_BUSY, True)


def test_withdraw_of_a_document_names_its_records(w: World, tmp_path: Path) -> None:
    other = {**SOURCE, "document_key": "vom"}
    w.run(write(tmp_path / "a.uk.json", [record("a/deepm/1"), record("a/deepm/2"), record("a/vom/3", source=other)]))

    assert w.authoring.imported_from("deepm") == ["a/deepm/1", "a/deepm/2"]
    assert w.authoring.imported_from("nothing") == []
