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
from homebrew.catalog.domain.catalog import CatalogQuery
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

REPO = Path(__file__).resolve().parents[2]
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
        ({**SOURCE, "document_key": "bfrd"}, "немає тексту ліцензії OGL-1.0a документа bfrd"),  # excluded: not taken
        ({**SOURCE, "license": "CC-BY-4.0"}, "немає тексту ліцензії CC-BY-4.0 документа deepm"),  # no such heading
        ({**SOURCE, "license": "ORC"}, "немає тексту ліцензії ORC документа deepm"),
    ],
)
def test_a_record_whose_document_has_no_license_text_is_rejected(
    w: World, tmp_path: Path, source: dict, reason: str
) -> None:
    code, out, _ = w.run(write(tmp_path / "a.uk.json", [record("x/bfrd/a", source=source), record("spells/deepm/b")]))

    assert code == EXIT_REJECTED
    assert f"  rejected x/bfrd/a: {reason}" in out
    assert "created 1" in out
    assert w.authoring.record(source_entry_id("x/bfrd/a")) is None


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


# --- wave 2: species and subclasses, parents first ------------------------------------------------------------------

PARENT, CHILD = "species/toh/catfolk", "species/toh/malkin"
CLASS, SUBCLASS = "classes/a5e/marshal", "classes/a5e/marshal_banner"
SPELL = "spells/deepm/a"


def species_record(key: str, name_en: str, parent: str | None = None, **changes) -> dict:
    """A species as the mapper writes it; with `parent`, a subspecies: its own numbers only, `subrace_of` null and
    the parent's Open5e key in `parent_key`."""
    raw = draft("species", **{"name_uk": f"Вид {name_en}", "name_en": name_en, **changes})
    if parent is not None:
        abilities = dict.fromkeys(raw["data"]["ability_increases"]) | {"charisma": 1}
        raw["data"] = {**raw["data"], "ability_increases": abilities, "size": None, "speed": None}
        own = {"ability_fixed": {"cha": 1}, "skill_proficiencies": [], "languages": [], "languages_any_standard": 0}
        raw["mechanics"] = {**raw["mechanics"], **own, "size": [], "speed": None, "darkvision": 0, "resistances": []}
    found = {"source_key": key, "kind": "species", "draft": raw, "source": SOURCE}
    return found | ({"parent_key": parent} if parent is not None else {})


def subclass_record(spell: dict | None = None) -> dict:
    """A subclass of an open-material class (`parent_key`), with a subclass spell of wave 1 (`{"open5e": key}`)."""
    spells = {"mode": "prepared", "by_level": {"3": [spell or {"open5e": SPELL}]}}
    raw = draft("subclass", data={"class": None, "level": 3, "subclass_spells": spells})
    return {"source_key": SUBCLASS, "kind": "subclass", "draft": raw, "source": SOURCE, "parent_key": CLASS}


def class_record() -> dict:
    return {"source_key": CLASS, "kind": "class", "draft": draft("class"), "source": SOURCE}


def latest(w: World, key: str) -> dict:
    found = w.authoring.record(source_entry_id(key))
    assert found is not None and found.latest is not None, key
    return found.latest.compendium["data"]


def test_a_subspecies_in_the_same_run_as_its_parent_is_merged_with_the_version_the_run_leaves(
    w: World, tmp_path: Path
) -> None:
    """The child comes first in the files: the run applies the parent first all the same."""
    children = write(tmp_path / "a.uk.json", [species_record(CHILD, "Malkin", PARENT)])
    parents = write(tmp_path / "b.uk.json", [species_record(PARENT, "Catfolk")])

    code, out, _ = w.run(children, parents)

    assert code == EXIT_OK, out
    assert "total: created 2, updated 0, unchanged 0, rejected 0" in out
    child = latest(w, CHILD)
    assert child["subrace_of"] == f"homebrew/species/{source_entry_id(PARENT)}"
    assert child["homebrew"]["parent_version"] == 1
    assert child["ability_increases"]["constitution"] == 2  # the parent's, merged
    mechanics = w.authoring.record(source_entry_id(CHILD)).latest.mechanics
    assert mechanics["subrace_of"] == child["subrace_of"]

    # Review Focus 5: the same files again change nothing, the subspecies included (its parent's version is the same).
    code, out, _ = w.run(children, parents)

    assert code == EXIT_OK
    assert "total: created 0, updated 0, unchanged 2, rejected 0" in out
    assert w.authoring.record(source_entry_id(CHILD)).entry.latest_version == 1

    # A new translation of the parent: the child follows it in the same run.
    edited = write(tmp_path / "b.uk.json", [species_record(PARENT, "Catfolk", text_uk="Нова історія котолюдів.")])
    code, out, _ = w.run(children, edited)

    assert code == EXIT_OK
    assert "total: created 0, updated 2, unchanged 0, rejected 0" in out
    assert latest(w, CHILD)["homebrew"]["parent_version"] == 2


def test_a_dry_run_reports_what_the_run_would_do_with_parents_of_the_same_run(w: World, tmp_path: Path) -> None:
    batch = write(
        tmp_path / "a.uk.json",
        [
            subclass_record(),
            species_record(CHILD, "Malkin", PARENT),
            class_record(),
            species_record(PARENT, "Catfolk"),
        ],
    )
    spells = write(tmp_path / "spells.uk.json", [record(SPELL)])

    code, out, _ = w.run(batch, spells, dry_run=True)

    assert code == EXIT_OK, out
    assert "total: created 5, updated 0, unchanged 0, rejected 0" in out
    assert w.deps.entries.entries == {}

    code, out, _ = w.run(batch, spells)

    assert code == EXIT_OK, out
    assert "total: created 5, updated 0, unchanged 0, rejected 0" in out
    subclass = latest(w, SUBCLASS)
    assert subclass["class"] == f"homebrew/class/{source_entry_id(CLASS)}"
    assert subclass["subclass_spells"]["by_level"] == {"3": [{"homebrew": source_entry_id(SPELL)}]}

    # A new version of the parent: the dry run says the child follows, as the run then does.
    edited = species_record(PARENT, "Catfolk", text_uk="Нова історія котолюдів.")
    batch = write(tmp_path / "a.uk.json", [subclass_record(), species_record(CHILD, "Malkin", PARENT), edited])
    for dry_run in (True, False):
        code, out, _ = w.run(batch, dry_run=dry_run)

        assert code == EXIT_OK, out
        assert "total: created 0, updated 2, unchanged 1, rejected 0" in out
    assert latest(w, CHILD)["homebrew"]["parent_version"] == 2


def test_a_name_clash_is_rejected_with_the_key_in_a_dry_run_too(w: World, tmp_path: Path) -> None:
    """The subspecies takes its parent's names: a player would see two «Вид Catfolk (Catfolk)»."""
    batch = write(
        tmp_path / "a.uk.json", [species_record(PARENT, "Catfolk"), species_record(CHILD, "Catfolk", PARENT)]
    )
    taken = f"name_uk: Назва «Вид Catfolk» уже є у відкритому записі {source_entry_id(PARENT)}: змініть назву"

    for dry_run in (True, False):
        code, out, _ = w.run(batch, dry_run=dry_run)

        assert code == EXIT_REJECTED
        assert "total: created 1, updated 0, unchanged 0, rejected 1" in out
        assert f"  rejected {CHILD}: {taken}" in out
    assert w.deps.entries.get(source_entry_id(CHILD)) is None


def test_a_dry_run_sees_the_names_the_run_leaves(w: World, tmp_path: Path) -> None:
    """A species the run renames frees its old name for a later record of the run, in a dry run as in the run."""
    w.run(write(tmp_path / "a.uk.json", [species_record(PARENT, "Catfolk")]))
    batch = write(
        tmp_path / "a.uk.json", [species_record("species/toh/zz", "Catfolk"), species_record(PARENT, "Lynx")]
    )

    for dry_run in (True, False):
        code, out, _ = w.run(batch, dry_run=dry_run)

        assert code == EXIT_OK, out
        assert "total: created 1, updated 1, unchanged 0, rejected 0" in out


def test_an_unresolved_parent_or_spell_is_rejected_with_the_key(w: World, tmp_path: Path) -> None:
    orphan = species_record(CHILD, "Malkin", "species/toh/nobody")
    no_spell = subclass_record({"open5e": "spells/deepm/nothing"})
    batch = write(tmp_path / "a.uk.json", [orphan, class_record(), no_spell])

    for dry_run in (True, False):
        code, out, _ = w.run(batch, dry_run=dry_run)

        assert code == EXIT_REJECTED
        assert "total: created 1, updated 0, unchanged 0, rejected 2" in out
        assert f"  rejected {CHILD}: parent_key: запису species/toh/nobody немає ні на сайті" in out
        assert f"  rejected {SUBCLASS}: data.subclass_spells.by_level.3: запису spells/deepm/nothing немає" in out


def test_a_parent_rejected_in_the_run_rejects_its_child_and_one_imported_before_resolves(
    w: World, tmp_path: Path
) -> None:
    broken = species_record(PARENT, "Catfolk", name_uk="")
    batch = write(tmp_path / "a.uk.json", [broken, species_record(CHILD, "Malkin", PARENT)])

    code, out, _ = w.run(batch)

    assert code == EXIT_REJECTED
    assert f"  rejected {PARENT}: name_uk" in out
    assert f"  rejected {CHILD}: parent_key: запису {PARENT} немає ні на сайті" in out

    w.run(write(tmp_path / "parents.uk.json", [species_record(PARENT, "Catfolk")]))
    code, out, _ = w.run(write(tmp_path / "children.uk.json", [species_record(CHILD, "Malkin", PARENT)]))

    assert code == EXIT_OK
    assert latest(w, CHILD)["homebrew"]["parent_version"] == 1


def test_a_parent_key_where_it_does_not_belong_is_rejected(w: World, tmp_path: Path) -> None:
    on_a_spell = record("spells/deepm/x", parent_key=PARENT)
    named_twice = species_record(CHILD, "Malkin", PARENT)
    named_twice["draft"]["data"]["subrace_of"] = "halfling"
    batch = write(tmp_path / "a.uk.json", [species_record(PARENT, "Catfolk"), on_a_spell, named_twice])

    code, out, _ = w.run(batch)

    assert code == EXIT_REJECTED
    assert "  rejected spells/deepm/x: parent_key: лише в species і subclass" in out
    assert f"  rejected {CHILD}: parent_key: data.subrace_of уже називає 'halfling'" in out


def test_apply_order_puts_parents_first_and_keeps_other_kinds_in_file_order(tmp_path: Path) -> None:
    from homebrew.imports.open5e import BatchFile, Item, apply_order

    raws = [
        {"source_key": "s/b", "kind": "subclass"},
        {"source_key": "sp/z", "kind": "spell"},
        species_record("r/b", "B", "r/a"),
        {"source_key": "c/a", "kind": "class"},
        species_record("r/a", "A"),
        {"source_key": "sp/a", "kind": "spell"},
        "not a record",
        species_record("r/0", "Z", "r/a"),
    ]
    file = BatchFile(tmp_path)
    items = [Item(tmp_path, index, raw, file) for index, raw in enumerate(raws)]

    ordered = [item.index for item in apply_order(items)]

    assert ordered == [1, 5, 6, 3, 4, 7, 2, 0]


def test_an_abort_marks_what_the_run_never_reached(w: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The second file's spell breaks the database: the first file still had its species to apply, the third was
    never read."""
    imported = w.authoring.import_entry

    def import_entry(source, *args, **kwargs):
        if source.source_key == "spells/deepm/boom":
            raise RuntimeError("the database went away")
        return imported(source, *args, **kwargs)

    monkeypatch.setattr(w.authoring, "import_entry", import_entry)
    first = write(tmp_path / "a.uk.json", [record("spells/deepm/a"), species_record(PARENT, "Catfolk")])
    second = write(tmp_path / "b.uk.json", [record("spells/deepm/boom")])
    third = write(tmp_path / "c.uk.json", [record("spells/deepm/c")])

    code, out, err = w.run(first, second, third)

    assert code == EXIT_ABORTED
    assert "aborted: RuntimeError: the database went away" in err
    assert f"{first}: created 1, updated 0, unchanged 0, rejected 0; 1 records not reached (the run stopped)" in out
    assert f"{second}: created 0, updated 0, unchanged 0, rejected 0; 1 records not reached (the run stopped)" in out
    assert f"{third}: not reached (the run stopped before it)" in out
    assert "total so far: created 1, updated 0, unchanged 0, rejected 0" in out


def test_a_run_with_duplicates_and_rejections_reports_no_record_not_reached(w: World, tmp_path: Path) -> None:
    """Every way a record ends but an abort counts it as reached: applied, rejected, or a key the run already has
    (in a file of other kinds and in one of species, which are applied after all the files are read)."""
    spells = write(
        tmp_path / "a.uk.json", [record("spells/deepm/a"), record("spells/deepm/a"), record("x", "monster")]
    )
    species = write(tmp_path / "b.uk.json", [species_record(PARENT, "Catfolk"), species_record(PARENT, "Catfolk")])

    code, out, _ = w.run(spells, species)

    assert code == EXIT_REJECTED
    assert f"{spells}: created 1, updated 0, unchanged 0, rejected 2\n" in out
    assert f"{species}: created 1, updated 0, unchanged 0, rejected 1\n" in out
    assert "not reached" not in out


# ------------------------------------------------------------------------------------------- the effects overlay

ITEMS = ("magicitems/deepm/ring", "magicitems/deepm/cloak")


def sense(range_: int, grant_id: str = "sense-1") -> dict:
    grant = {"id": grant_id, "type": "sense", "sense": "darkvision", "range": range_}
    return {"format": 1, "grants": [grant], "coverage": "full"}


def overlay(path: Path, records: list, **extra) -> Path:
    """The effects overlay of the batch at `path` (`<doc>.uk.json` → `<doc>.effects.json`)."""
    out = path.with_name(path.name.removesuffix(".uk.json") + ".effects.json")
    out.write_text(json.dumps({"records": records, **extra}, ensure_ascii=False), encoding="utf-8")
    return out


def effects_of(w: World, key: str) -> object:
    return latest(w, key).get("effects")


def test_the_overlay_is_merged_a_rerun_is_unchanged_and_only_a_changed_record_gets_a_version(
    w: World, tmp_path: Path
) -> None:
    batch = write(tmp_path / "deepm-001.uk.json", [record(key, "item") for key in ITEMS])
    overlay(batch, [{"source_key": key, "effects": sense(60), "coverage": "full", "notes": []} for key in ITEMS])

    for dry_run in (True, False):
        code, out, _ = w.run(batch, dry_run=dry_run)

        assert code == EXIT_OK, out
        assert "total: created 2, updated 0, unchanged 0, rejected 0" in out
    assert effects_of(w, ITEMS[0]) == sense(60)
    assert w.authoring.record(source_entry_id(ITEMS[0])).entry.draft.data["effects"] == sense(60)

    # The same files again: nothing changes (Global Constraints).
    for dry_run in (True, False):
        code, out, _ = w.run(batch, dry_run=dry_run)

        assert code == EXIT_OK, out
        assert "total: created 0, updated 0, unchanged 2, rejected 0" in out

    # One record's overlay changed: that record only gets a new version.
    overlay(
        batch,
        [
            {"source_key": ITEMS[0], "effects": sense(120), "coverage": "full", "notes": []},
            {"source_key": ITEMS[1], "effects": sense(60), "coverage": "full", "notes": []},
        ],
    )
    for dry_run in (True, False):
        code, out, _ = w.run(batch, dry_run=dry_run)

        assert code == EXIT_OK, out
        assert "total: created 0, updated 1, unchanged 1, rejected 0" in out
    assert [w.authoring.record(source_entry_id(key)).entry.latest_version for key in ITEMS] == [2, 1]
    assert effects_of(w, ITEMS[0]) == sense(120)


def test_the_run_says_how_many_overlay_files_it_read_and_records_it_merged(w: World, tmp_path: Path) -> None:
    """A run whose overlays were not copied is visible (final review M8); the dry run reports what the run does."""
    batch = write(tmp_path / "a.uk.json", [record(key, "item") for key in ITEMS])
    plain = write(tmp_path / "b.uk.json", [record("magicitems/deepm/plain", "item")])

    code, out, _ = w.run(batch, plain, dry_run=True)

    assert code == EXIT_OK, out
    assert out.splitlines()[-3:-1] == [
        "effects overlays: 0 files, 0 records merged",
        "total: created 3, updated 0, unchanged 0, rejected 0",
    ]

    merged = {"source_key": ITEMS[0], "effects": sense(60), "coverage": "full", "notes": []}
    notes_only = {"source_key": ITEMS[1], "coverage": "partial", "notes": ["text only"]}
    overlay(batch, [merged, notes_only])
    reports = {dry_run: w.run(batch, plain, dry_run=dry_run) for dry_run in (True, False)}

    for code, out, _ in reports.values():
        assert code == EXIT_OK, out
        assert out.splitlines()[-3:-1] == [
            "effects overlays: 1 files, 1 records merged",
            "total: created 3, updated 0, unchanged 0, rejected 0",
        ]
    # The same lines but the last (`dry run: nothing was written` / `catalog reconciled: N rows`).
    assert reports[True][1].splitlines()[:-1] == reports[False][1].splitlines()[:-1]

    # A re-run merges the same records (into versions that stay `unchanged`); a rejected record counts for nothing.
    bad = {**merged, "source_key": ITEMS[1], "effects": {"format": 1, "grants": [], "coverage": "full"}}
    overlay(batch, [merged, bad])
    code, out, _ = w.run(batch, plain)
    assert code == EXIT_REJECTED, out
    assert "effects overlays: 1 files, 1 records merged" in out
    assert "total: created 0, updated 0, unchanged 2, rejected 1" in out


def test_a_record_with_only_notes_merges_nothing(w: World, tmp_path: Path) -> None:
    batch = write(tmp_path / "deepm-001.uk.json", [record(ITEMS[0], "item")])
    w.run(batch)
    notes = {"source_key": ITEMS[0], "coverage": "partial", "notes": ["a resistance only against undead"]}
    overlay(batch, [notes], notes=["a note of the file"])

    code, out, _ = w.run(batch)

    assert code == EXIT_OK, out
    assert "total: created 0, updated 0, unchanged 1, rejected 0" in out
    assert effects_of(w, ITEMS[0]) is None


def test_a_wave1_spell_in_an_effect_is_resolved_and_an_unknown_one_rejected(w: World, tmp_path: Path) -> None:
    spells = write(tmp_path / "a-spells.uk.json", [record(SPELL)])
    batch = write(tmp_path / "b-items.uk.json", [record(key, "item") for key in ITEMS])
    grant = {"id": "spell-1", "type": "spell", "spell": {"open5e": SPELL}}
    unknown = {**grant, "spell": {"open5e": "spells/deepm/nothing"}}
    overlay(
        batch,
        [
            {"source_key": ITEMS[0], "effects": {"format": 1, "grants": [grant], "coverage": "full"}},
            {"source_key": ITEMS[1], "effects": {"format": 1, "grants": [unknown], "coverage": "full"}},
        ],
    )

    for dry_run in (True, False):
        code, out, _ = w.run(spells, batch, dry_run=dry_run)

        assert code == EXIT_REJECTED, out
        assert f"{batch}: created 1, updated 0, unchanged 0, rejected 1" in out
        assert (
            f"  rejected {ITEMS[1]}: data.effects.grants.0.spell: запису spells/deepm/nothing немає ні на сайті, "
            "ні серед прийнятих записів цього запуску"
        ) in out
    assert effects_of(w, ITEMS[0])["grants"][0]["spell"] == {"homebrew": source_entry_id(SPELL)}


def subclass_run(tmp_path: Path, features: list) -> tuple[Path, Path]:
    """A subclass (its features: «Стіна щитів» of level 3, «Таран» of level 7) with its class and spell, and the
    overlay of its batch with `features`."""
    spells = write(tmp_path / "a-spells.uk.json", [record(SPELL)])
    batch = write(tmp_path / "b-subclass.uk.json", [class_record(), subclass_record()])
    overlay(batch, [{"source_key": SUBCLASS, "features": features, "coverage": "partial", "notes": []}])
    return spells, batch


PROFICIENCY = {
    "format": 1,
    "grants": [{"id": "proficiency-1", "type": "proficiency", "category": "skill", "keys": ["athletics"]}],
    "coverage": "full",
}


def test_feature_effects_go_to_the_feature_at_its_index_of_its_level(w: World, tmp_path: Path) -> None:
    """Two features; the English name (`Battering Ram`) is not the Ukrainian one: the index and level say which."""
    feature = {"name": "Battering Ram", "level": 7, "index": 1, "effects": PROFICIENCY}
    files = subclass_run(tmp_path, [feature])

    for dry_run in (True, False):
        code, out, _ = w.run(*files, dry_run=dry_run)

        assert code == EXIT_OK, out
        assert "total: created 3, updated 0, unchanged 0, rejected 0" in out
    features = w.authoring.record(source_entry_id(SUBCLASS)).entry.draft.features
    assert [(item.name, item.effects is not None) for item in features] == [("Стіна щитів", False), ("Таран", True)]
    assert features[1].effects.to_json() == PROFICIENCY

    code, out, _ = w.run(*files)

    assert "total: created 0, updated 0, unchanged 3, rejected 0" in out


@pytest.mark.parametrize(
    ("index", "level", "reason"),
    [
        (5, 7, "оверлей ефектів: features.0: у чернетки немає риси #5 ('Battering Ram', рівень 7)"),
        (0, 7, "оверлей ефектів: features.0: риса #0 ('Battering Ram') має рівень 7, а в чернетці 3"),
    ],
)
def test_a_feature_that_is_not_the_drafts_rejects_the_record_with_its_key(
    w: World, tmp_path: Path, index: int, level: int, reason: str
) -> None:
    """Review Focus 3."""
    files = subclass_run(tmp_path, [{"name": "Battering Ram", "level": level, "index": index, "effects": PROFICIENCY}])

    for dry_run in (True, False):
        code, out, _ = w.run(*files, dry_run=dry_run)

        assert code == EXIT_REJECTED, out
        assert "total: created 2, updated 0, unchanged 0, rejected 1" in out
        assert f"  rejected {SUBCLASS}: {reason}" in out
    assert w.deps.entries.get(source_entry_id(SUBCLASS)) is None


def test_an_overlay_for_a_key_not_in_the_batch_is_rejected_with_the_key(w: World, tmp_path: Path) -> None:
    """Review Focus 3: the batch's own records are applied."""
    batch = write(tmp_path / "deepm-001.uk.json", [record(ITEMS[0], "item")])
    overlay(
        batch,
        [
            {"source_key": ITEMS[0], "effects": sense(60)},
            {"source_key": "magicitems/deepm/elsewhere", "effects": sense(60)},
        ],
    )

    for dry_run in (True, False):
        code, out, _ = w.run(batch, dry_run=dry_run)

        assert code == EXIT_REJECTED, out
        assert f"{batch}: created 1, updated 0, unchanged 0, rejected 1" in out
        assert (
            "  rejected magicitems/deepm/elsewhere: оверлей ефектів: запису з таким source_key немає в пакеті"
        ) in out


def test_an_overlay_record_that_does_not_fit_is_rejected_with_the_key(w: World, tmp_path: Path) -> None:
    """A key twice, an unknown field, a value the translation already has differently: rejected, never applied
    without its effects."""
    keys = (*ITEMS, "magicitems/deepm/boots")
    already = record(keys[2], "item")
    already["draft"]["data"]["effects"] = sense(30)
    batch = write(tmp_path / "deepm-001.uk.json", [record(ITEMS[0], "item"), record(ITEMS[1], "item"), already])
    overlay(
        batch,
        [
            {"source_key": ITEMS[0], "effects": sense(60)},
            {"source_key": ITEMS[0], "effects": sense(120)},
            {"source_key": ITEMS[1], "effects": sense(60), "efects": {}},
            {"source_key": keys[2], "effects": sense(60)},
        ],
    )

    for dry_run in (True, False):
        code, out, _ = w.run(batch, dry_run=dry_run)

        assert code == EXIT_REJECTED, out
        assert "total: created 0, updated 0, unchanged 0, rejected 3" in out
        assert f"  rejected {ITEMS[0]}: оверлей ефектів: source_key {ITEMS[0]} повторюється" in out
        assert f"  rejected {ITEMS[1]}: оверлей ефектів: невідомі поля efects" in out
        assert f"  rejected {keys[2]}: оверлей ефектів: data.effects: чернетка вже має інше значення" in out


def test_an_overlay_that_is_no_overlay_leaves_its_batch_unapplied(w: World, tmp_path: Path) -> None:
    broken = write(tmp_path / "a.uk.json", [record(ITEMS[0], "item")])
    (tmp_path / "a.effects.json").write_text("{not json", encoding="utf-8")
    fine = write(tmp_path / "b.uk.json", [record(ITEMS[1], "item")])

    code, out, _ = w.run(broken, fine)

    assert code == EXIT_REJECTED
    assert f"{broken}: not applied, its effects overlay a.effects.json: " in out
    assert f"{fine}: created 1, updated 0, unchanged 0, rejected 0" in out
    assert "total: created 1, updated 0, unchanged 0, rejected 1" in out
    assert w.deps.entries.get(source_entry_id(ITEMS[0])) is None


def test_a_wave1_ref_to_an_entry_that_is_no_spell_is_rejected_with_the_key(w: World, tmp_path: Path) -> None:
    """In the run (a feat accepted before) or imported before (an item of an earlier run): no spell, no effect."""
    feat, item = "feats/deepm/brave", "magicitems/deepm/earlier"
    w.run(write(tmp_path / "earlier.uk.json", [record(item, "item")]))
    feats = write(tmp_path / "a-feats.uk.json", [record(feat, "feat")])
    batch = write(tmp_path / "b-items.uk.json", [record(key, "item") for key in ITEMS])
    grant = {"id": "spell-1", "type": "spell"}
    overlay(
        batch,
        [
            {
                "source_key": key,
                "effects": {"format": 1, "grants": [{**grant, "spell": {"open5e": ref}}], "coverage": "full"},
            }
            for key, ref in zip(ITEMS, (feat, item), strict=True)
        ],
    )

    for dry_run in (True, False):
        code, out, _ = w.run(feats, batch, dry_run=dry_run)

        assert code == EXIT_REJECTED, out
        assert f"{batch}: created 0, updated 0, unchanged 0, rejected 2" in out
        assert f"  rejected {ITEMS[0]}: data.effects.grants.0.spell: запис {feat} не заклинання, а feat" in out
        assert f"  rejected {ITEMS[1]}: data.effects.grants.0.spell: запис {item} не заклинання, а item" in out


#: The committed Open5e species without darkvision once built: Gearforged and its chassis subspecies. Every other one
#: sees in the dark, a subspecies by its parent's (the builder merges darkvision as the larger, `merge_subspecies`).
NO_DARKVISION = {"Gearforged", "Dwarf Chassis", "Gnome Chassis", "Human Chassis", "Kobold Chassis"}


def test_imported_subspecies_of_a_species_with_darkvision_have_it_in_the_catalog(w: World) -> None:
    """Catalog facets D7 on the import's own path: the catalog reads the built version, whose mechanics a subspecies
    shares with its parent (Malkin of Catfolk, a heritage of Darakhul…), so `?darkvision=0` lists none that sees in the
    dark even though the subspecies' own draft says 0."""
    code, out, _ = w.run(*sorted((REPO / "content" / "open5e" / "species").glob("*.uk.json")))
    assert code == EXIT_OK, out

    rows = w.catalog.search(CatalogQuery(kind="species"), 100).items
    seeing = {row.name_en for row in rows if row.facets.get("darkvision") is True}
    blind = {row.name_en for row in rows if row.facets.get("darkvision") is False}

    assert len(rows) == 32
    assert blind == NO_DARKVISION
    assert len(seeing) == 27
    assert {"Malkin", "Pantheran", "Ravenfolk", "Uncorrupted", "Morel", "Acid Cap"} <= seeing
    assert all(row.facets["subrace"] == "sub" for row in rows if row.name_en in {"Malkin", "Ravenfolk"})
