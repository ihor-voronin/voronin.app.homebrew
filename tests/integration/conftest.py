"""A real PostgreSQL 18 set up exactly like the platform does it.

fixtures/ holds copies of vps-infra's postgres/postgresql.conf and postgres/create-project.sql;
keep them in step with vps-infra. Needs Docker. Run: `pytest -m integration`.
"""

from __future__ import annotations

import secrets
import subprocess
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import psycopg
import pytest

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PROJECT = "homebrew"


def docker(*args: str, check: bool = True, stdin: bytes | None = None) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(["docker", *args], input=stdin, capture_output=True, check=False)
    out = subprocess.CompletedProcess(result.args, result.returncode, result.stdout.decode(), result.stderr.decode())
    if check and result.returncode != 0:
        raise AssertionError(f"docker {' '.join(args)} failed:\n{out.stdout}\n{out.stderr}")
    return out


def wait(probe: Callable[[], bool], seconds: int) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if probe():
            return True
        time.sleep(1)
    return False


@dataclass(frozen=True)
class Postgres:
    owner_url: str
    app_url: str


@pytest.fixture(scope="session")
def postgres() -> Iterator[Postgres]:
    name = f"homebrewtest-{uuid.uuid4().hex[:8]}"
    passwords = {key: secrets.token_urlsafe(16) for key in ("superuser", "owner", "app")}
    try:
        docker(
            "run", "-d", "--name", name, "-p", "127.0.0.1::5432",
            "-e", f"POSTGRES_PASSWORD={passwords['superuser']}",
            "-v", f"{FIXTURES / 'postgresql.conf'}:/etc/postgresql/postgresql.conf:ro",
            "postgres:18.7-alpine", "postgres", "-c", "config_file=/etc/postgresql/postgresql.conf",
        )  # fmt: skip

        # Over TCP: the image's entrypoint first runs a temporary server on the socket only, then
        # restarts it; a socket check can catch the temporary one and the restart kills psql.
        def ready() -> bool:
            return docker("exec", name, "pg_isready", "-h", "127.0.0.1", "-U", "postgres", check=False).returncode == 0

        assert wait(ready, 60), docker("logs", name, check=False).stderr[-2000:]
        docker(
            "exec", "-i", name, "psql", "-U", "postgres", "-v", "ON_ERROR_STOP=1", "-v", f"project={PROJECT}",
            "-v", f"owner_password={passwords['owner']}", "-v", f"app_password={passwords['app']}", "-f", "-",
            stdin=(FIXTURES / "create-project.sql").read_bytes(),
        )  # fmt: skip
        port = docker("port", name, "5432/tcp").stdout.split()[0].rsplit(":", 1)[1]
        yield Postgres(
            owner_url=f"postgresql://{PROJECT}:{passwords['owner']}@127.0.0.1:{port}/{PROJECT}",
            app_url=f"postgresql://{PROJECT}_app:{passwords['app']}@127.0.0.1:{port}/{PROJECT}",
        )
    finally:
        docker("rm", "-f", "-v", name, check=False)


@pytest.fixture
def pg(postgres: Postgres) -> Postgres:
    """The database with no tables nor the migrations' functions, as after create-project.sql (default privileges and
    extensions stay)."""
    with psycopg.connect(postgres.owner_url, autocommit=True) as connection:
        tables = connection.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'").fetchall()
        for (table,) in tables:
            connection.execute(f'DROP TABLE IF EXISTS "{table}" CASCADE')
        functions = connection.execute(
            "SELECT p.oid::regprocedure::text FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
            "WHERE n.nspname = 'public' "
            "AND NOT EXISTS (SELECT FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e')"
        ).fetchall()
        for (function,) in functions:
            connection.execute(f"DROP FUNCTION IF EXISTS {function} CASCADE")
    return postgres
