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
_, _, licenses = call("GET", "/api/v1/licenses")
licenses = json.loads(licenses)
print(json.dumps({
    "created": status, "published": published, "card": card, "card_type": card_type, "png": png[:8].hex(),
    "page": page, "page_type": page_type, "landing": landing, "spa": b'id="root"' in index,
    "licenses": len(licenses["documents"]), "ogl": "COPYRIGHT NOTICE" in (licenses["ogl"] or {}).get("markdown", ""),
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
        "licenses": 9,  # the image carries translation/licenses (the files but OGL-1.0a.md), and the OGL's text
        "ogl": True,
    }

    logs = docker("logs", app, check=False)
    output = (logs.stdout + logs.stderr).lower()
    assert "permission denied" not in output
    assert "traceback" not in output


# --- the import command in a one-off container (README, «Open materials») -------------------------------------------

#: A batch of 40 records like wave 1's: spells, magic items and feats with a few paragraphs of text each.
BATCH_SIZE = 40
#: The one-off container's limit in the runbook (the app keeps its own 160 MB).
IMPORT_MEMORY = "256m"
PARAGRAPH = (
    "Ви простягаєте руку, і з кінчиків пальців зривається тремтливе світло. Кожна істота на ваш вибір у межах "
    "9 метрів має зробити рятівний кидок Мудрості; у разі провалу вона отримує 3к8 шкоди психікою і до кінця "
    "свого наступного ходу не може здійснювати реакції. "
)


def import_batch() -> dict:
    records = []
    for i in range(BATCH_SIZE):
        kind = ("spell", "item", "feat")[i % 3]
        draft = json.loads((DRAFTS / f"{kind}.json").read_text(encoding="utf-8"))
        draft.update(name_uk=f"Відкритий запис {i}", name_en=f"Open record {i}", text_uk=f"{PARAGRAPH}\n\n" * 8)
        records.append({
            "source_key": f"{kind}s/test/record-{i}",
            "kind": kind,
            "draft": draft,
            "source": {
                "document_key": "a5e-ag", "document_title": "Adventurer’s Guide", "publisher": "EN Publishing",
                "authors": "A. Author", "game_system": "a5e", "license": "CC-BY-4.0",
                "url": f"https://open5e.com/test/{i}",
            },
        })  # fmt: skip
    return {"records": records}


def test_import_command_in_a_one_off_container(stack: Stack, tmp_path: Path) -> None:
    """As the runbook runs it: the deployed image, the app role, the batch directory mounted read-only. Its peak
    memory is measured from the container's cgroup (`memory.peak`, page cache included)."""
    migrate = run_image(stack, "--rm", IMAGE, "python", "-m", "homebrew.db", "migrate", env={
        "HOMEBREW_DATABASE_URL": stack.owner_url})  # fmt: skip
    assert migrate.returncode == 0, migrate.stdout + migrate.stderr
    (tmp_path / "batch-001.uk.json").write_text(json.dumps(import_batch(), ensure_ascii=False), encoding="utf-8")
    command = "python -m homebrew.imports.open5e apply /import; code=$?; cat /sys/fs/cgroup/memory.peak; exit $code"
    env = {
        "HOMEBREW_DATABASE_URL": stack.app_url,
        "HOMEBREW_ID_CLIENT_ID": "401868853128265733",
        "HOMEBREW_LOGIN_KEY": secrets.token_hex(32),
    }

    first = run_image(stack, "--rm", "--no-healthcheck", "--memory", IMPORT_MEMORY, "--memory-swap", IMPORT_MEMORY,
                      "-v", f"{tmp_path}:/import:ro", IMAGE, "sh", "-c", command, env=env)  # fmt: skip
    again = run_image(stack, "--rm", "--no-healthcheck", "--memory", IMPORT_MEMORY, "--memory-swap", IMPORT_MEMORY,
                      "-v", f"{tmp_path}:/import:ro", IMAGE, "sh", "-c", command, env=env)  # fmt: skip

    assert first.returncode == 0, first.stdout + first.stderr
    assert f"total: created {BATCH_SIZE}, updated 0, unchanged 0, rejected 0" in first.stdout
    assert f"catalog reconciled: {BATCH_SIZE} rows" in first.stdout
    assert again.returncode == 0, again.stdout + again.stderr
    assert f"total: created 0, updated 0, unchanged {BATCH_SIZE}, rejected 0" in again.stdout
    peak_mib = int(first.stdout.strip().splitlines()[-1]) / 2**20
    print(f"import of {BATCH_SIZE} records: cgroup memory.peak {peak_mib:.0f} MiB")  # noqa: T201
    assert peak_mib < 200, peak_mib
    counts = docker("exec", stack.pg, "psql", "-U", "postgres", "-d", PROJECT, "-tA", "-c",
                    "SELECT (SELECT count(*) FROM catalog_entries WHERE author_sub = 'system:open-materials'), "
                    "(SELECT count(*) FROM entry_versions v JOIN entry_sources s USING (entry_id) "
                    "WHERE v.card_png IS NOT NULL)").stdout.strip()  # fmt: skip
    assert counts == f"{BATCH_SIZE}|{BATCH_SIZE}"
    png_bytes = int(docker("exec", stack.pg, "psql", "-U", "postgres", "-d", PROJECT, "-tA", "-c",
                           "SELECT avg(length(card_png))::int FROM entry_versions v JOIN entry_sources s "
                           "USING (entry_id)").stdout.strip())  # fmt: skip
    print(f"a stored import card: {png_bytes / 1024:.0f} KiB on average")  # noqa: T201

    # A record of a document left out (no license text in the image): rejected by a dry run, before any write.
    left_out = import_batch()["records"][:1]
    left_out[0].update(source_key="spells/kp/record-0")
    left_out[0]["source"].update(document_key="kp", license="OGL-1.0a")
    (tmp_path / "kp" / "spell").mkdir(parents=True)
    (tmp_path / "kp" / "spell" / "kp-001.uk.json").write_text(json.dumps({"records": left_out}), encoding="utf-8")
    checked = run_image(stack, "--rm", "--no-healthcheck", "-v", f"{tmp_path / 'kp'}:/import:ro", IMAGE,
                        "python", "-m", "homebrew.imports.open5e", "apply", "--dry-run", "/import",
                        env=env)  # fmt: skip
    assert checked.returncode == 1, checked.stdout + checked.stderr
    assert "rejected spells/kp/record-0: немає тексту ліцензії OGL-1.0a документа kp" in checked.stdout

    # A takedown in the same container form: the entry leaves the catalog, its cards go.
    withdrawn = run_image(stack, "--rm", "--no-healthcheck", IMAGE, "python", "-m", "homebrew.imports.open5e",
                          "withdraw", "spells/test/record-0", env=env)  # fmt: skip
    assert withdrawn.returncode == 0, withdrawn.stdout + withdrawn.stderr
    assert f"catalog reconciled: {BATCH_SIZE - 1} rows" in withdrawn.stdout
