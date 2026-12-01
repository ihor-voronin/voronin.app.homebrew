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
A record or a `source` with any other key is rejected (a misspelt field is never silently dropped), and so is a
record whose document has no license text (`<document_key>.md` with the heading of its license, and the OGL's own
text for an OGL record, in `HOMEBREW_LICENSES_DIR`): no verifiable notice, no import.

Every record goes through `AuthoringService.import_entry` on the services the app itself runs (`homebrew.main.wire`),
so the catalog rows and the PNG cards are written by the same subscribers as a publish in the app. After a writing
run the catalog is reconciled once (as the app does at every start), so a row its subscriber had to drop is back.

For each file and in total it prints created / updated / unchanged / rejected, with every rejected record's key and
reason. A rejected record never stops the rest of its file. `updated` includes a provenance-only change (no new
version then).

`withdraw [--dry-run] (--document KEY | SOURCE_KEY...)`: a takedown. Archives the imported entries (with their
events: the catalog row and the stored cards go, the page answers 410), keeps their provenance (forks keep their
credit) and makes a later `apply` of them a rejection. Idempotent.

Exit codes: 0 when all is done, 1 when anything was rejected (or a key to withdraw is unknown), 2 for a usage error,
3 when another run holds the lock, 4 when the run was aborted (the database failed, the catalog reconcile failed, no
license texts...: what was printed before is done). A run that writes holds a PostgreSQL advisory lock for its whole
length, so two runs never race; a second run stops at once instead of waiting. `--dry-run` checks everything against
the database and reports what would happen, writing nothing and taking no run lock; a species or subclass is still
checked under its category's name lock, held for that one entry's check (a writing run's publish waits that long).
"""

import argparse
import glob
import json
import logging
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from typing import TextIO

from homebrew.authoring.application.service import AuthoringService
from homebrew.authoring.domain.build import CATEGORIES
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import EntrySource
from homebrew.authoring.domain.errors import AuthoringError, ImportRejected
from homebrew.db.postgres import advisory_lock
from homebrew.main import build_deps, wire
from homebrew.settings import Settings
from homebrew.shared.licenses import OGL_KEY, license_texts, missing_license, repo_licenses_dir

EXIT_OK, EXIT_REJECTED, EXIT_USAGE, EXIT_BUSY, EXIT_ABORTED = 0, 1, 2, 3, 4
#: The advisory lock of a writing run: the bytes of "hbimport" (the migrations use "homebrew").
LOCK_KEY = int.from_bytes(b"hbimport", "big") & 0x7FFF_FFFF_FFFF_FFFF
#: The connections the command may take (its pool; the lock has one more): the app role has 10 in all and the app's
#: own pool up to 5, and a run is sequential.
POOL_SIZE = 2
#: The keys of a record, and of its `source` (whose key is the record's `source_key`; repeating it is allowed).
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


@dataclass(frozen=True)
class Batch:
    path: Path
    records: list


def apply_file(target: Target, batch: Batch, tally: Tally, seen: dict[str, Path], *, dry_run: bool) -> None:
    """Applies the records of one file into `tally`, record by record (so it is current if the run aborts);
    `seen`: the keys applied so far in this run, with their files."""
    for index, raw in enumerate(batch.records):
        key = record_key(raw, index)
        if key in seen:
            tally.rejected.append((key, f"повторюється (уже в {seen[key]})"))
            continue
        try:
            record = parse_record(raw)
            unlicensed = missing_license(target.licenses, record.source.document_key, record.source.license)
            if unlicensed is not None:
                raise ValueError(unlicensed)
            result = target.authoring.import_entry(record.source, record.category, record.draft, dry_run=dry_run)
        except REJECTED as error:
            tally.rejected.append((key, _reason(error)))
            continue
        seen[key] = batch.path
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
        total = Tally()
        try:
            _apply_all(target, paths, total, streams.out, dry_run=dry_run)
        except Exception as error:
            print(f"total so far: {total.line()}", file=streams.out)
            print(f"aborted: {type(error).__name__}: {error}", file=streams.err)
            return EXIT_ABORTED
        print(f"total: {total.line()}", file=streams.out)
        code = _finish(target, streams, dry_run=dry_run)
        return code if code is not None else EXIT_REJECTED if total.rejected else EXIT_OK


def withdraw(target: Target, source_keys: Sequence[str], *, dry_run: bool, streams: Streams | None = None) -> int:
    """`withdraw`: archives the imported entries of `source_keys`, prints what each became and, after a writing run,
    reconciles the catalog; the exit code (1 when a key was never imported)."""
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


def _apply_all(target: Target, paths: Sequence[Path], total: Tally, out: TextIO, *, dry_run: bool) -> None:
    seen: dict[str, Path] = {}
    for path in paths:
        try:
            records = read_batch(path)
        except ValueError as error:
            print(f"{path}: not a batch file: {error}", file=out)
            total.rejected.append((str(path), "not a batch file"))
            continue
        tally = Tally()
        try:
            apply_file(target, Batch(path, records), tally, seen, dry_run=dry_run)
        finally:  # an abort still shows what this file got to
            print(f"{path}: {tally.line()}", file=out)
            for key, reason in tally.rejected:
                print(f"  rejected {key}: {reason}", file=out)
            total.add(tally)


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
