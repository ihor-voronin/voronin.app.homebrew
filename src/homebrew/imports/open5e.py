"""`python -m homebrew.imports.open5e apply|withdraw`: puts translated open materials on the site, or takes them off.

`apply [--dry-run] PATH...`: each PATH is a directory (its `*.uk.json`, recursively), a glob pattern (expanded here,
since the host shell of `docker run` cannot see the container's files; its `*.uk.json` matches) or a batch file named
`*.uk.json`. Nothing under an `_excluded` directory is ever taken, nor an English source (`*.en.json`): a named file
that is not a translation batch is a usage error. A batch file (UTF-8, a BOM is fine) is

    {"records": [{"source_key": "...", "kind": "spell", "draft": {...}, "source": {...}}, ...]}

- `kind`: the entry's category (`spell`, `item`, `feat`, ... as the editor names them).
- `draft`: the editor's draft JSON, in Ukrainian.
- `source`: the provenance without the key (`document_key`, `document_title`, `publisher`, `authors`, `game_system`,
  `license`, `url`; see `EntrySource`).
- `parent_key` (a subspecies or a subclass only, optional): the Open5e key of its parent species, or of its class
  when that is an open material too. It becomes the parent's entry (`homebrew/species/<id>` in `subrace_of`,
  `homebrew/class/<id>` in `data.class`), and a subclass spell `{"open5e": "<source_key>"}` becomes
  `{"homebrew": "<id>"}` (`resolve`). The key must be a record this run accepted before, or one imported before:
  else the record is rejected.
An effects overlay `<doc>-NNN.effects.json` next to a batch `<doc>-NNN.uk.json` is merged into its records first
(`homebrew.imports.effects`: `data.effects`, `data.item_base`, `data.magic_bonus`, a feature's `effects` by its
`index` and level; a wave-1 spell `{"open5e": key}` in an effect resolved as a subclass spell is). An overlay record
whose `source_key` is not in its batch, or that does not fit its record (a feature that is not there, a value the
draft already has differently), is a rejection with its key; an overlay file that is no overlay leaves its batch
file unapplied. Merging is deterministic, so a re-run is `unchanged` and only a record whose overlay changed gets
a new version.
A record or a `source` with any other key is rejected (a misspelt field is never silently dropped), and so is a
record whose document has no license text (`<document_key>.md` with the heading of its license, and the OGL's own
text for an OGL record, in `HOMEBREW_LICENSES_DIR`): no verifiable notice, no import.

The records of all the files of a run are applied parents first (`apply_order`): every other kind (spells, items,
feats...) in the order of the files, then classes, base species, and last subspecies and subclasses, each of these
by `source_key`. So one run with all the files of a wave imports a subspecies on the version of its parent that run
leaves, and a re-run with the same files is all `unchanged`, subspecies included.

Every record goes through `AuthoringService.import_entry` on the services the app itself runs (`homebrew.main.wire`),
so the catalog rows and the PNG cards are written by the same subscribers as a publish in the app. After a writing
run the catalog is reconciled once (as the app does at every start), so a row its subscriber had to drop is back.

For each file and in total it prints created / updated / unchanged / rejected, with every rejected record's key and
reason. A rejected record never stops the rest of its file. `updated` includes a provenance-only change (no new
version then). Before the total, `effects overlays: F files, R records merged`: the overlay files the run read and
the records accepted with something of their overlay merged in, so a run whose overlays were not copied shows 0.

`withdraw [--dry-run] (--document KEY | SOURCE_KEY...)`: a takedown. Archives the imported entries (with their
events: the catalog row and the stored cards go, the page answers 410), keeps their provenance (forks keep their
credit) and makes a later `apply` of them a rejection. Idempotent. Withdraw a parent species together with its
subspecies (`--document` does: they are records of the same document); a later `apply` of a subspecies whose parent
was withdrawn is rejected (exit 1), its parent being unavailable.

Exit codes: 0 when all is done, 1 when anything was rejected (or a key to withdraw is unknown), 2 for a usage error,
3 when another run holds the lock, 4 when the run was aborted (the database failed, the catalog reconcile failed, no
license texts...: what was printed before is done). A run that writes holds a PostgreSQL advisory lock for its whole
length, so two runs never race; a second run stops at once instead of waiting. `--dry-run` checks everything against
the database and reports what would happen, writing nothing and taking no run lock; a species or subclass is still
checked under its category's name lock, held for that one entry's check (a writing run's publish waits that long).
A dry run checks each record against what the run's earlier records would have written too (`ImportRun`: a parent,
a spell, a name of the run), so it reports what a writing run would.
"""

import argparse
import copy
import glob
import json
import logging
import os
import sys
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from typing import TextIO

from homebrew.authoring.application.service import AuthoringService, ImportRun
from homebrew.authoring.domain.build import CATEGORIES
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import EntrySource
from homebrew.authoring.domain.errors import AuthoringError, ImportRejected
from homebrew.db.postgres import advisory_lock
from homebrew.imports.effects import (
    NOT_IN_BATCH,
    Overlay,
    merge,
    overlay_path,
    read_overlay,
    require_entry,
    resolve_spells,
)
from homebrew.main import build_deps, wire
from homebrew.settings import Settings
from homebrew.shared.licenses import OGL_KEY, license_texts, missing_license, repo_licenses_dir

EXIT_OK, EXIT_REJECTED, EXIT_USAGE, EXIT_BUSY, EXIT_ABORTED = 0, 1, 2, 3, 4
#: The advisory lock of a writing run: the bytes of "hbimport" (the migrations use "homebrew").
LOCK_KEY = int.from_bytes(b"hbimport", "big") & 0x7FFF_FFFF_FFFF_FFFF
#: The connections the command may take (its pool; the lock has one more): the app role has 10 in all and the app's
#: own pool up to 5, and a run is sequential.
POOL_SIZE = 2
#: Where a record's `parent_key` goes, by kind: the field of `data` naming the parent, and the parent's category.
PARENT_KEY_FIELDS = {"species": ("subrace_of", "species"), "subclass": ("class", "class")}
#: The keys of a record (`parent_key` aside: `resolve` takes it out first), and of its `source` (whose key is the
#: record's `source_key`; repeating it is allowed).
RECORD_FIELDS = frozenset({"source_key", "kind", "draft", "source"})
SOURCE_FIELDS = ("document_key", "document_title", "publisher", "authors", "game_system", "license", "url")
#: What one record can fail with: a malformed record (`ValueError`) or anything the authoring domain refuses (the
#: contract, the size, an archived entry, ...). Anything else (the database is down, ...) aborts the run.
REJECTED = (AuthoringError, ValueError)
#: A translation batch; an English source batch is `*.en.json`.
BATCH_SUFFIX = ".uk.json"
#: A directory of translations holds, besides the books taken, the ones left out: nothing in there is imported.
EXCLUDED = "_excluded"

Lock = Callable[[], AbstractContextManager[bool]]


class UsageError(ValueError):
    """The command line names something the command never takes."""


@dataclass
class Tally:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    rejected: list[tuple[str, str]] = field(default_factory=list)

    def add(self, other: "Tally") -> None:
        self.created += other.created
        self.updated += other.updated
        self.unchanged += other.unchanged
        self.rejected += other.rejected

    def line(self) -> str:
        return (
            f"created {self.created}, updated {self.updated}, unchanged {self.unchanged}, "
            f"rejected {len(self.rejected)}"
        )


@dataclass(frozen=True)
class Record:
    source: EntrySource
    category: str
    draft: Draft


@dataclass(frozen=True)
class Target:
    """What a run writes through: the app's authoring service, the run's lock, the license texts by document key
    (`homebrew.shared.licenses`), and the catalog's `reconcile` (rows written; `None` when the catalog is not
    wired)."""

    authoring: AuthoringService
    lock: Lock
    licenses: Mapping[str, str]
    reconcile: Callable[[], int] | None = None


@dataclass(frozen=True)
class Streams:
    """Where the report goes (`out`) and where usage, lock and abort messages go (`err`)."""

    out: TextIO = field(default_factory=lambda: sys.stdout)
    err: TextIO = field(default_factory=lambda: sys.stderr)


def is_batch(path: Path) -> bool:
    """A translation batch the import takes: `*.uk.json`, not under an `_excluded` directory."""
    return path.name.endswith(BATCH_SUFFIX) and EXCLUDED not in path.parts


def batch_files(paths: Sequence[str]) -> list[Path]:
    """The files to apply, in order: a directory gives its `*.uk.json` (recursively, sorted), a pattern its
    `*.uk.json` matches (sorted), a named file itself (a missing one is reported when it is read); never anything
    under `_excluded`. `UsageError` for a named file that is not a translation batch."""
    found: list[Path] = []
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            found += sorted(file for file in path.rglob(f"*{BATCH_SUFFIX}") if is_batch(file))
        elif glob.has_magic(raw):
            found += sorted(match for match in map(Path, glob.glob(raw)) if is_batch(match))
        elif is_batch(path):
            found.append(path)
        else:
            raise UsageError(f"{raw}: not a translation batch (only *{BATCH_SUFFIX}, never under {EXCLUDED}/)")
    return found


def parse_record(raw: object) -> Record:
    """One record of a batch, checked; `ValueError` says what is wrong."""
    if not isinstance(raw, dict):
        raise ValueError("запис має бути обʼєктом")
    _known(raw, RECORD_FIELDS, "запис")
    key = raw.get("source_key")
    if not isinstance(key, str) or not key.strip():
        raise ValueError("source_key: має бути непорожнім рядком")
    kind = raw.get("kind")
    if kind not in CATEGORIES:
        raise ValueError(f"kind: одна з {', '.join(CATEGORIES)}, а не {kind!r}")
    source = raw.get("source")
    if not isinstance(source, dict):
        raise ValueError("source: має бути обʼєктом з даними джерела")
    _known(source, {"source_key", *SOURCE_FIELDS}, "source")
    if source.get("source_key", key) != key:
        raise ValueError(f"source.source_key {source['source_key']!r} не збігається з source_key запису")
    provenance = EntrySource(source_key=key, **{name: source.get(name) for name in SOURCE_FIELDS})
    return Record(provenance, kind, Draft.from_json(raw.get("draft")))


def record_key(raw: object, index: int) -> str:
    """The key a rejection is reported under: the record's `source_key`, else its position (`#1` is the first)."""
    key = raw.get("source_key") if isinstance(raw, dict) else None
    return key if isinstance(key, str) and key.strip() else f"#{index + 1}"


@dataclass
class BatchFile:
    """A file of the run: its tally, why none of it is applied (`error`: it is not a batch file, or its effects
    overlay is no overlay; `what` says which), and how many of its records are still to apply (`pending`; None while
    it has not been read)."""

    path: Path
    tally: Tally = field(default_factory=Tally)
    error: str | None = None
    what: str = "not a batch file"
    pending: int | None = None


@dataclass(frozen=True)
class Item:
    """One record as its file has it: the file, its position there (from 0), the record, the file's state, and its
    effects overlay record (`overlay`; `overlay_problem` when the overlay names its key twice)."""

    path: Path
    index: int
    raw: object
    file: BatchFile = field(compare=False)
    overlay: dict | None = field(default=None, compare=False)
    overlay_problem: str | None = field(default=None, compare=False)


@dataclass
class RunState:
    """What a run knows of its records so far: the keys accepted (`seen`, with their files; `ids`, with their
    entries' ids; `kinds`, with their categories), for a dry run what they would have written (`dry`), the files'
    tallies summed as they are reported (`total`), and the effects overlays: the files read (`overlay_files`) and
    the records accepted with their overlay merged (`overlay_records`: an overlay record that merges something,
    `coverage` and `notes` never do)."""

    seen: dict[str, Path] = field(default_factory=dict)
    ids: dict[str, str] = field(default_factory=dict)
    kinds: dict[str, str] = field(default_factory=dict)
    dry: ImportRun = field(default_factory=ImportRun)
    total: Tally = field(default_factory=Tally)
    overlay_files: int = 0
    overlay_records: int = 0

    def overlays_line(self) -> str:
        return f"effects overlays: {self.overlay_files} files, {self.overlay_records} records merged"


def read_batch(path: Path) -> list:
    """The records of a batch file; `ValueError` when it is not one."""
    try:
        batch = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(str(error)) from None
    records = batch.get("records") if isinstance(batch, dict) else None
    if not isinstance(records, list):
        raise ValueError('очікується {"records": [...]}')
    return records


def resolve(
    raw: object, entry_of: Callable[[str], str | None], kind_of: Callable[[str], str | None] | None = None
) -> object:
    """A copy of the batch record with what the import resolves resolved, by `entry_of` (an Open5e source key → the
    id of its entry, None when there is none): `parent_key` becomes the parent's entry (`homebrew/species/<id>` in a
    subspecies' `data.subrace_of` and `mechanics.subrace_of`, `homebrew/class/<id>` in a subclass's `data.class`)
    and a subclass spell ref `{"open5e": key}` becomes `{"homebrew": <id>}`, as does a wave-1 spell in an effect
    (`resolve_spells`: `data.effects`, a feature's `effects`; with `kind_of`, a source key → its entry's category,
    that entry must be a spell). `ValueError` for a key `entry_of` does not know, a
    `parent_key` that is not a non-empty string or on another kind, or a draft already naming another parent.
    Anything not a record is given back as it is (`parse_record` says what is wrong with it)."""
    if not isinstance(raw, dict):
        return raw
    record = copy.deepcopy(raw)
    parent = record.pop("parent_key", None)
    draft = record.get("draft")
    resolve_spells(draft, entry_of, kind_of)
    data = draft.get("data") if isinstance(draft, dict) else None
    if not isinstance(data, dict):
        if parent is not None:
            raise ValueError("parent_key: у чернетки немає data, куди його записати")
        return record
    if parent is not None:
        kind = record.get("kind")
        if not isinstance(kind, str) or kind not in PARENT_KEY_FIELDS:
            raise ValueError(f"parent_key: лише в {' і '.join(PARENT_KEY_FIELDS)}, а не в {kind!r}")
        if not isinstance(parent, str) or not parent.strip():
            raise ValueError("parent_key: має бути непорожнім рядком")
        name, category = PARENT_KEY_FIELDS[kind]
        ref = f"homebrew/{category}/{require_entry(entry_of, parent, 'parent_key')}"
        if data.get(name) not in (None, ref):
            raise ValueError(f"parent_key: data.{name} уже називає {data[name]!r}")
        data[name] = ref
        mechanics = draft.get("mechanics")
        if kind == "species" and isinstance(mechanics, dict):
            mechanics[name] = ref
    spells = data.get("subclass_spells") if record.get("kind") == "subclass" else None
    by_level = spells.get("by_level") if isinstance(spells, dict) else None
    for level, refs in by_level.items() if isinstance(by_level, dict) else ():
        if isinstance(refs, list):
            where = f"data.subclass_spells.by_level.{level}"
            refs[:] = [
                {"homebrew": require_entry(entry_of, ref["open5e"], where)}
                if isinstance(ref, dict) and set(ref) == {"open5e"} and isinstance(ref["open5e"], str)
                else ref
                for ref in refs
            ]
    return record


def apply_order(items: Sequence[Item]) -> list[Item]:
    """The order a run applies records in, across all its files: first every other kind (spells, items, feats...) in
    the order of the files, then classes, base species, and last subspecies and subclasses, each of these three by
    `source_key` (stable): a parent and a subclass's spells are on the site, or in the run, before what names them."""
    return sorted(items, key=lambda item: (_stage(item.raw), _sort_key(item.raw) if _stage(item.raw) else ""))


def apply_record(target: Target, item: Item, state: RunState, *, dry_run: bool) -> None:
    """Applies one record into its file's tally (`_apply_one`), then counts it off its file's `pending`: every way a
    record ends counts but an abort (an exception that is not the record's own), which leaves it not reached."""
    _apply_one(target, item, state, dry_run=dry_run)
    if item.file.pending:
        item.file.pending -= 1


def _apply_one(target: Target, item: Item, state: RunState, *, dry_run: bool) -> None:
    """Its effects overlay merged (`merge`), its references resolved (`resolve`: to a record of this run accepted
    before it, else to an entry imported before), parsed, its license checked, then `import_entry`. A key the run
    has already accepted, or anything `REJECTED`, is a rejection with its key."""
    tally = item.file.tally
    key = record_key(item.raw, item.index)
    if key in state.seen:
        tally.rejected.append((key, f"повторюється (уже в {state.seen[key]})"))
        return
    try:
        if item.overlay_problem is not None:
            raise ValueError(item.overlay_problem)
        raw = item.raw if item.overlay is None else merge(item.raw, item.overlay)
        record = parse_record(
            resolve(
                raw,
                lambda ref: state.ids.get(ref) or target.authoring.imported_id(ref),
                lambda ref: state.kinds.get(ref) or target.authoring.imported_category(ref),
            )
        )
        unlicensed = missing_license(target.licenses, record.source.document_key, record.source.license)
        if unlicensed is not None:
            raise ValueError(unlicensed)
        run = state.dry if dry_run else None
        result = target.authoring.import_entry(record.source, record.category, record.draft, dry_run=dry_run, run=run)
    except REJECTED as error:
        tally.rejected.append((key, _reason(error)))
        return
    state.seen[key] = item.path
    state.ids[key] = result.entry_id
    state.kinds[key] = record.category
    if raw is not item.raw:  # `merge` gives the record back when it merges nothing
        state.overlay_records += 1
    setattr(tally, result.status, getattr(tally, result.status) + 1)


def run(target: Target, paths: Sequence[Path], *, dry_run: bool, streams: Streams | None = None) -> int:
    """`apply`: the files in order, the tallies and, after a writing run, the catalog reconcile; the exit code. A
    failure other than a record's own (`REJECTED`) aborts: what was done so far is printed first."""
    streams = streams if streams is not None else Streams()
    if not paths:
        print("no batch files given (only *.uk.json, never under _excluded/)", file=streams.err)
        return EXIT_USAGE
    if OGL_KEY not in target.licenses:
        print(f"aborted: no license texts ({OGL_KEY}.md is missing): nothing may be imported", file=streams.err)
        return EXIT_ABORTED
    with nullcontext(True) if dry_run else target.lock() as held:
        if not held:
            print(BUSY, file=streams.err)
            return EXIT_BUSY
        state = RunState()
        total = state.total
        try:
            _apply_all(target, paths, streams.out, state, dry_run=dry_run)
        except Exception as error:
            print(state.overlays_line(), file=streams.out)
            print(f"total so far: {total.line()}", file=streams.out)
            print(f"aborted: {type(error).__name__}: {error}", file=streams.err)
            return EXIT_ABORTED
        print(state.overlays_line(), file=streams.out)
        print(f"total: {total.line()}", file=streams.out)
        code = _finish(target, streams, dry_run=dry_run)
        return code if code is not None else EXIT_REJECTED if total.rejected else EXIT_OK


def withdraw(target: Target, source_keys: Sequence[str], *, dry_run: bool, streams: Streams | None = None) -> int:
    """`withdraw`: archives the imported entries of `source_keys`, prints what each became and, after a writing run,
    reconciles the catalog; the exit code (1 when a key was never imported). A parent species goes together with its
    subspecies (`--document` names them all): a subspecies left published keeps a parent dnd can no longer fetch, and
    a later `apply` of a subspecies whose parent was withdrawn is rejected (exit 1)."""
    streams = streams if streams is not None else Streams()
    if not source_keys:
        print("nothing to withdraw", file=streams.err)
        return EXIT_USAGE
    with nullcontext(True) if dry_run else target.lock() as held:
        if not held:
            print(BUSY, file=streams.err)
            return EXIT_BUSY
        counts = {"withdrawn": 0, "unchanged": 0, "unknown": 0}
        try:
            for key in dict.fromkeys(source_keys):
                status = target.authoring.withdraw_imported(key, dry_run=dry_run)
                counts[status] += 1
                print(f"{status} {key}", file=streams.out)
        except Exception as error:
            print(f"aborted: {type(error).__name__}: {error}", file=streams.err)
            return EXIT_ABORTED
        print("total: " + ", ".join(f"{status} {n}" for status, n in counts.items()), file=streams.out)
        code = _finish(target, streams, dry_run=dry_run)
        return code if code is not None else EXIT_REJECTED if counts["unknown"] else EXIT_OK


BUSY = "another import is running (its advisory lock is held): try again when it ends"


def _finish(target: Target, streams: Streams, *, dry_run: bool) -> int | None:
    """The end of a run: a dry run says so; a writing run reconciles the catalog (`EXIT_ABORTED` when that
    fails)."""
    if dry_run:
        print("dry run: nothing was written", file=streams.out)
    elif target.reconcile is not None:
        try:
            rows = target.reconcile()
        except Exception as error:
            print(f"aborted: the catalog reconcile failed: {type(error).__name__}: {error}", file=streams.err)
            return EXIT_ABORTED
        print(f"catalog reconciled: {rows} rows", file=streams.out)
    return None


def _apply_all(target: Target, paths: Sequence[Path], out: TextIO, state: RunState, *, dry_run: bool) -> None:
    """Applies the records of all the files in `apply_order`, holding as few at a time as it can (the command runs
    in a container of 256 MB): each file is read in turn and its records of every other kind are applied at once,
    only its classes, species and subclasses are kept; those are then applied in their order, each let go once
    applied. Each file's tally is printed at the end in the order of the files: after an abort, what it got to, and
    a file never read or with records never applied says so."""
    files = [BatchFile(path) for path in paths]
    later: list[Item] = []
    try:
        for file in files:
            try:
                records = read_batch(file.path)
            except ValueError as error:
                file.error = str(error)
                continue
            try:
                overlay, found = _overlay_of(file.path, records, file.tally)
            except ValueError as error:
                file.error, file.what = str(error), f"not applied, its effects overlay {overlay_path(file.path).name}"
                continue
            state.overlay_files += found
            file.pending = len(records)
            for index, raw in enumerate(records):
                key = record_key(raw, index)
                item = Item(file.path, index, raw, file, overlay.records.get(key), overlay.broken.get(key))
                if _stage(raw):
                    later.append(item)
                else:
                    apply_record(target, item, state, dry_run=dry_run)
            del records, overlay
        queue = deque(apply_order(later))
        later.clear()
        while queue:
            apply_record(target, queue.popleft(), state, dry_run=dry_run)
    finally:
        for file in files:
            _report_file(file, state.total, out)


def _overlay_of(path: Path, records: list, tally: Tally) -> tuple[Overlay, bool]:
    """The effects overlay of the batch file at `path` (an empty one when it has none) and whether it has one; every
    overlay record whose key is not one of the batch's `records` is a rejection with its key. `ValueError` when the
    overlay file is no overlay."""
    named = path.name.endswith(BATCH_SUFFIX)  # what `batch_files` gives; a file named otherwise has no overlay
    found = read_overlay(overlay_path(path)) if named else None
    overlay = found or Overlay()
    keys = {record_key(raw, index) for index, raw in enumerate(records)}
    tally.rejected += [(key, NOT_IN_BATCH) for key in [*overlay.records, *overlay.broken] if key not in keys]
    return overlay, found is not None


def _report_file(file: BatchFile, total: Tally, out: TextIO) -> None:
    if file.error is not None:
        print(f"{file.path}: {file.what}: {file.error}", file=out)
        total.rejected.append((str(file.path), file.what))
        return
    if file.pending is None:
        print(f"{file.path}: not reached (the run stopped before it)", file=out)
        return
    left = f"; {file.pending} records not reached (the run stopped)" if file.pending else ""
    print(f"{file.path}: {file.tally.line()}{left}", file=out)
    for key, reason in file.tally.rejected:
        print(f"  rejected {key}: {reason}", file=out)
    total.add(file.tally)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m homebrew.imports.open5e", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    apply = commands.add_parser("apply", help="create, update and publish the open materials of the batch files")
    apply.add_argument("--dry-run", action="store_true", help="check and report only, write nothing")
    apply.add_argument("paths", nargs="+", help="*.uk.json batch files, directories of them or glob patterns")
    take_down = commands.add_parser("withdraw", help="take imported entries off the site (a takedown request)")
    take_down.add_argument("--dry-run", action="store_true", help="report only, write nothing")
    which = take_down.add_mutually_exclusive_group(required=True)
    which.add_argument("--document", help="every record imported from this Open5e document key")
    which.add_argument("source_keys", nargs="*", default=[], help="the records' source keys")
    return parser


def main(argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    """The command: the app's settings from the environment (`.env` and `database.env`, as the app's compose file
    gives them), its dependencies and services, then `run` or `withdraw`. Any failure is `aborted: …` and exit
    code 4."""
    args = _parser().parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    try:
        paths = batch_files(args.paths) if args.command == "apply" else []
    except UsageError as error:
        sys.stderr.write(f"{error}\n")
        return EXIT_USAGE

    try:
        settings = Settings.from_env(os.environ if env is None else env)
        deps = build_deps(settings, pool_size=POOL_SIZE)
        services = wire(deps, draw_cards=False)  # cards are drawn when someone opens them
        if deps.pool is not None:
            deps.pool.open()
        try:
            target = Target(
                authoring=services.authoring,
                lock=lambda: advisory_lock(settings.database_url, LOCK_KEY),
                licenses=license_texts(settings.licenses_dir or repo_licenses_dir()),
                reconcile=None if services.catalog is None else services.catalog.reconcile,
            )
            if args.command == "apply":
                return run(target, paths, dry_run=args.dry_run)
            keys = services.authoring.imported_from(args.document) if args.document else args.source_keys
            if args.document and not keys:
                sys.stderr.write(f"nothing was imported from the document {args.document}\n")
                return EXIT_REJECTED
            return withdraw(target, keys, dry_run=args.dry_run)
        finally:
            if deps.pool is not None:
                deps.pool.close()
    except Exception as error:
        sys.stderr.write(f"aborted: {type(error).__name__}: {error}\n")
        return EXIT_ABORTED


def _stage(raw: object) -> int:
    """Which of `apply_order`'s groups the record is in: 0 any other kind (or not a record), 1 a class, 2 a base
    species, 3 a subspecies (a `parent_key` or a `subrace_of`) or a subclass."""
    kind = raw.get("kind") if isinstance(raw, dict) else None
    if kind == "species":
        draft = raw.get("draft")
        data = draft.get("data") if isinstance(draft, dict) else None
        parent = raw.get("parent_key") is not None or (isinstance(data, dict) and data.get("subrace_of") is not None)
        return 3 if parent else 2
    return {"class": 1, "subclass": 3}.get(kind, 0) if isinstance(kind, str) else 0


def _sort_key(raw: object) -> str:
    key = raw.get("source_key") if isinstance(raw, dict) else None
    return key if isinstance(key, str) else ""


def _known(obj: dict, allowed: set[str] | frozenset[str], where: str) -> None:
    unknown = sorted(str(key) for key in obj if key not in allowed)
    if unknown:
        raise ValueError(f"{where}: невідомі поля {', '.join(unknown)}")


def _reason(error: Exception) -> str:
    if isinstance(error, ImportRejected):
        return "; ".join(f"{problem.path}: {problem.message_uk}" for problem in error.problems)
    return str(error)


if __name__ == "__main__":
    sys.exit(main())
