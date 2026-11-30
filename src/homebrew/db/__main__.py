"""Database commands: `python -m homebrew.db <command>`.

    migrate    apply the migrations (as the schema owner role)
    pending    list the migrations the database does not have yet (exit 1 if any)

The database address is `--url` or `HOMEBREW_DATABASE_URL`.
"""

from __future__ import annotations

import argparse
import os
import sys

import psycopg

from homebrew.db.migrate import MigrationError, migrate, pending

URL_ENV = "HOMEBREW_DATABASE_URL"


def _out(line: str) -> None:
    sys.stdout.write(line + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m homebrew.db", description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--url", help=f"database address (default: {URL_ENV})")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate")
    commands.add_parser("pending")
    args = parser.parse_args(argv)

    url = args.url or os.environ.get(URL_ENV, "").strip()
    if not url:
        sys.stderr.write(f"no database address: --url or {URL_ENV}\n")
        return 2
    try:
        with psycopg.connect(url, autocommit=True) as connection:
            if args.command == "migrate":
                applied = migrate(connection)
                for name in applied:
                    _out(f"applied {name}")
                _out("schema is up to date" if not applied else f"done: {len(applied)}")
            else:
                missing = pending(connection)
                for name in missing:
                    _out(f"pending {name}")
                return 1 if missing else 0
    except (MigrationError, psycopg.Error) as error:
        sys.stderr.write(f"error: {error}\n")
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
