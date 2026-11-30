"""The production image against a real PostgreSQL 18 set up like the platform does it (`pytest -m integration`).

As vps-infra's deploy_app.py runs it: a one-shot container of the image migrates as the owner role, then the app
starts as homebrew_app (no DDL rights) and must become healthy, serve the SPA and publish an entry with its PNG
card. Needs Docker and the image `homebrew:local` (`docker build --target runtime -t homebrew:local .`; CI builds
it in the step before).
"""

from __future__ import annotations

import hashlib
import json
import secrets
import subprocess
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from conftest import FIXTURES, PROJECT, docker, wait

pytestmark = pytest.mark.integration

IMAGE = "homebrew:local"
DRAFTS = Path(__file__).resolve().parents[1] / "authoring" / "fixtures"

#: Runs inside the app container (its python, no extra tools): HTTP against the app itself.
CLIENT = """
import json, sys, urllib.request
token, draft = sys.argv[1], json.load(sys.stdin)
def call(method, path, body=None):
    request = urllib.request.Request(
        "http://127.0.0.1:8000" + path, method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Cookie": "homebrew_session=" + token, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return response.status, response.headers.get("Content-Type", ""), response.read()
status, _, body = call("POST", "/api/v1/entries", {"category": "spell", "draft": draft})
entry = json.loads(body)["id"]
published, _, _ = call("POST", "/api/v1/entries/" + entry + "/publish")
card, card_type, png = call("GET", "/api/v1/entries/" + entry + "/versions/1/card.png")
page, page_type, html = call("GET", "/e/" + entry)
landing, _, index = call("GET", "/")
print(json.dumps({
    "created": status, "published": published, "card": card, "card_type": card_type, "png": png[:8].hex(),
    "page": page, "page_type": page_type, "landing": landing, "spa": b'id="root"' in index,
}))
"""


@dataclass(frozen=True)
class Stack:
    name: str
    net: str
    pg: str
    owner_url: str
    app_url: str


def run_image(stack: Stack, *args: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    flags = [f"-e{key}={value}" for key, value in env.items()]
    return docker("run", "--network", stack.net, *flags, *args, check=False)


@pytest.fixture(scope="module")
def stack() -> Iterator[Stack]:
    assert docker("image", "inspect", IMAGE, check=False).returncode == 0, (
        f"no image {IMAGE}: docker build --target runtime -t {IMAGE} ."
    )
    name = f"homebrewimg-{uuid.uuid4().hex[:8]}"
    passwords = {key: secrets.token_urlsafe(16) for key in ("superuser", "owner", "app")}
    net, pg = f"{name}-net", f"{name}-pg"
    docker("network", "create", net)
    try:
        docker(
            "run", "-d", "--name", pg, "--network", net, "--network-alias", "pg",
            "-e", f"POSTGRES_PASSWORD={passwords['superuser']}",
            "-v", f"{FIXTURES / 'postgresql.conf'}:/etc/postgresql/postgresql.conf:ro",
            "postgres:18.7-alpine", "postgres", "-c", "config_file=/etc/postgresql/postgresql.conf",
        )  # fmt: skip

        def ready() -> bool:
            return docker("exec", pg, "pg_isready", "-h", "127.0.0.1", "-U", "postgres", check=False).returncode == 0

        assert wait(ready, 60), docker("logs", pg, check=False).stderr[-2000:]
        docker(
            "exec", "-i", pg, "psql", "-U", "postgres", "-v", "ON_ERROR_STOP=1", "-v", f"project={PROJECT}",
            "-v", f"owner_password={passwords['owner']}", "-v", f"app_password={passwords['app']}", "-f", "-",
            stdin=(FIXTURES / "create-project.sql").read_bytes(),
        )  # fmt: skip
        yield Stack(
            name=name,
            net=net,
            pg=pg,
            owner_url=f"postgresql://{PROJECT}:{passwords['owner']}@pg:5432/{PROJECT}",
            app_url=f"postgresql://{PROJECT}_app:{passwords['app']}@pg:5432/{PROJECT}",
        )
    finally:
        names = docker("ps", "-aq", "--filter", f"name={name}", check=False).stdout.split()
        if names:
            docker("rm", "-f", "-v", *names, check=False)
        docker("network", "rm", net, check=False)


def test_image_migrates_as_owner_and_runs_as_the_app_role(stack: Stack) -> None:
    # The app role has no DDL rights: migrating with it fails, and nothing is half-applied.
    as_app = run_image(stack, "--rm", IMAGE, "python", "-m", "homebrew.db", "migrate", env={
        "HOMEBREW_DATABASE_URL": stack.app_url})  # fmt: skip
    assert as_app.returncode != 0, as_app.stdout

    migrate = run_image(stack, "--rm", IMAGE, "python", "-m", "homebrew.db", "migrate", env={
        "HOMEBREW_DATABASE_URL": stack.owner_url})  # fmt: skip
    assert migrate.returncode == 0, migrate.stdout + migrate.stderr
    assert "applied 0001_initial" in migrate.stdout
    assert "applied 0005_entry_sources" in migrate.stdout  # the migrations ship in the image
    again = run_image(stack, "--rm", IMAGE, "python", "-m", "homebrew.db", "migrate", env={
        "HOMEBREW_DATABASE_URL": stack.owner_url})  # fmt: skip
    assert "schema is up to date" in again.stdout, again.stdout + again.stderr

    app = f"{stack.name}-app"
    started = run_image(stack, "-d", "--name", app, "--memory", "160m", IMAGE, env={
        "HOMEBREW_DATABASE_URL": stack.app_url,
        "HOMEBREW_ID_CLIENT_ID": "401868853128265733",
        "HOMEBREW_LOGIN_KEY": secrets.token_hex(32),
    })  # fmt: skip
    assert started.returncode == 0, started.stderr

    def healthy() -> bool:
        state = docker("inspect", "-f", "{{.State.Health.Status}}", app, check=False).stdout.strip()
        assert state in {"starting", "healthy"}, docker("logs", app, check=False).stderr[-4000:]
        return state == "healthy"

    assert wait(healthy, 90), docker("logs", app, check=False).stderr[-4000:]
    assert docker("exec", app, "id", "-u").stdout.strip() == "10001"
    assert docker("exec", app, "python", "-c", "import urllib.request as u; print(u.urlopen("
                  "'http://127.0.0.1:8000/healthz').read().decode())").stdout.strip() == '{"status":"ok"}'  # fmt: skip

    # A signed-in author (sign-in itself needs id.voronin.app): a user and a session row, as the owner role would.
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode()).hexdigest()
    seed = (
        "INSERT INTO users (sub, name) VALUES ('sub-image', 'Образ');\n"
        "INSERT INTO sessions (token_hash, sub, sid, id_token, expires_at) VALUES "
        f"(decode('{digest}', 'hex'), 'sub-image', 'sid', 'id-token', now() + interval '1 hour');\n"
    )
    docker("exec", "-i", stack.pg, "psql", "-U", "postgres", "-d", PROJECT, "-v", "ON_ERROR_STOP=1", "-f", "-",
           stdin=seed.encode())  # fmt: skip

    draft = (DRAFTS / "spell.json").read_bytes()
    result = docker("exec", "-i", app, "python", "-c", CLIENT, token, stdin=draft, check=False)
    assert result.returncode == 0, result.stderr + docker("logs", app, check=False).stderr[-4000:]
    found = json.loads(result.stdout)
    assert found == {
        "created": 201,
        "published": 200,
        "card": 200,
        "card_type": "image/png",
        "png": "89504e470d0a1a0a",
        "page": 200,
        "page_type": "text/html; charset=utf-8",
        "landing": 200,
        "spa": True,
    }

    logs = docker("logs", app, check=False)
    output = (logs.stdout + logs.stderr).lower()
    assert "permission denied" not in output
    assert "traceback" not in output
