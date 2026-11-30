"""PostgreSQL schema migrations: numbered SQL files and a small runner.

Files live in `homebrew/db/migrations/` as `NNNN_what_it_does.sql` and run in order, each in its
own transaction (DDL is transactional in Postgres: a migration is applied whole or not at all).
Applied ones are recorded in `schema_migrations` with the file's SHA-256: an applied migration
cannot be edited, the runner refuses to work until the file is restored. A fix is a new migration.

Forward only: there are no "down" migrations. A rollback is a new migration or a restore from backup.
A file that cannot run in a transaction (`CREATE INDEX CONCURRENTLY`) starts with the line
`-- migrate: no-transaction` and holds one statement (Postgres runs several statements in one
query as one implicit transaction anyway).

Two runners at once do not get in each other's way: the first takes an advisory lock, the second
waits. The lock and the version table are per database, so every project on the shared server has
its own history. The app does not run migrations (its role has no DDL rights): that is a separate
deploy step, `python -m homebrew.db migrate`, as the schema owner role.

Both functions take an open psycopg connection in autocommit mode (the runner manages
transactions itself).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

import psycopg

#: Advisory-lock key: the bytes of "homebrew" (other projects have their own databases).
LOCK_KEY = int.from_bytes(b"homebrew", "big") & 0x7FFF_FFFF_FFFF_FFFF
_NAME = re.compile(r"^(\d{4})_([a-z0-9_]+)\.sql$")
_NO_TRANSACTION = "-- migrate: no-transaction"

_TABLE = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version text PRIMARY KEY,
    name text NOT NULL,
    checksum text NOT NULL,
    applied_at timestamptz NOT NULL DEFAULT now()
)
"""


class MigrationError(RuntimeError):
    """The database's migrations do not match the files, or a file is named wrongly."""


@dataclass(frozen=True, slots=True)
class Migration:
    version: str
    name: str
    sql: str

    @property
    def label(self) -> str:
        return f"{self.version}_{self.name}"

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.sql.encode("utf-8")).hexdigest()

    @property
    def transactional(self) -> bool:
        return not self.sql.lstrip().startswith(_NO_TRANSACTION)


def default_directory() -> Path:
    return Path(str(resources.files("homebrew.db") / "migrations"))


def load(directory: Path | None = None) -> list[Migration]:
    """Migrations from the directory in order; numbers are unique."""
    folder = directory or default_directory()
    migrations: list[Migration] = []
    for file in sorted(folder.glob("*.sql")):
        match = _NAME.match(file.name)
        if not match:
            raise MigrationError(f"{file.name}: the name must be NNNN_snake_case.sql")
        migrations.append(Migration(match.group(1), match.group(2), file.read_text(encoding="utf-8")))
    versions = [migration.version for migration in migrations]
    if len(set(versions)) != len(versions):
        raise MigrationError(f"duplicate migration number in {folder}")
    return migrations


def _require_autocommit(connection: psycopg.Connection) -> None:
    if not connection.autocommit:
        raise MigrationError("the migration runner needs a connection in autocommit mode")


def _applied(connection: psycopg.Connection) -> dict[str, str]:
    exists = connection.execute("SELECT to_regclass('schema_migrations') IS NOT NULL").fetchone()
    if not exists or not exists[0]:
        return {}
    rows = connection.execute("SELECT version, checksum FROM schema_migrations").fetchall()
    return {row[0]: row[1] for row in rows}


def _verify(migrations: list[Migration], applied: dict[str, str]) -> list[Migration]:
    """What is not applied yet; the applied ones must have the same content."""
    for migration in migrations:
        stored = applied.get(migration.version)
        if stored is not None and stored != migration.checksum:
            raise MigrationError(
                f"migration {migration.label} was changed after it was applied: "
                "restore the file and write a new migration"
            )
    return [migration for migration in migrations if migration.version not in applied]


def pending(connection: psycopg.Connection, directory: Path | None = None) -> list[str]:
    """Names of the migrations the app knows that the database does not have yet.

    Migrations that are in the database but not in the files (a newer deploy) are not an error.
    """
    _require_autocommit(connection)
    return [migration.label for migration in _verify(load(directory), _applied(connection))]


def migrate(connection: psycopg.Connection, directory: Path | None = None) -> list[str]:
    """Apply everything that is missing; returns the names applied now."""
    _require_autocommit(connection)
    migrations = load(directory)
    done: list[str] = []
    connection.execute("SELECT pg_advisory_lock(%s)", (LOCK_KEY,))
    try:
        connection.execute(_TABLE)
        # After the lock: while we waited, another runner may have applied everything.
        for migration in _verify(migrations, _applied(connection)):
            record = (migration.version, migration.name, migration.checksum)
            insert = "INSERT INTO schema_migrations (version, name, checksum) VALUES (%s, %s, %s)"
            if migration.transactional:
                with connection.transaction():
                    connection.execute(migration.sql.encode("utf-8"))
                    connection.execute(insert, record)
            else:
                connection.execute(migration.sql.encode("utf-8"))
                connection.execute(insert, record)
            done.append(migration.label)
    finally:
        connection.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))
    return done
