"""The startup reconcile under the production memory limit (`pytest -m integration`): `HOMEBREW_RECONCILE_ENTRIES`
(default 2 100) public entries with real Ukrainian descriptions (the open materials in `content/open5e`, repeated to
the count), every one of a kind that can grant anything with effects (dnd's effects fixture: an item's block and base,
a feat's block, a subclass' or species' feature blocks; with spells the rest, about 60% of the entries), and no
catalog rows yet: the first start after migrations 0007 and
0008, the reconcile's worst case. It writes every row in batches (no bodies), counts, then reads every row whole one
entry at a time: lemmatizes its description and makes its effect facets.

The image runs with `--memory 160m --memory-swap 160m`. Its cgroup's `memory.current` is sampled from the start until
every row is read whole (description searchable and `read_rev` set, polled in the database), then `memory.peak` (the
kernel's high-water mark since the start, the analyzer's load included) must stay under `CEILING_MIB`. The numbers
are logged (`-o log_cli=true --log-cli-level=INFO`) and written to the file `HOMEBREW_MEMORY_REPORT` names, if set.
"""

from __future__ import annotations

import itertools
import json
import logging
import os
import secrets
import threading
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from conftest import FIXTURES, PROJECT, docker, wait
from psycopg.types.json import Jsonb
from test_memory import IMAGE, LIMIT, MIB, cgroup, mib

from homebrew.shared.ids import new_entry_id

pytestmark = pytest.mark.integration
logger = logging.getLogger(__name__)

ENTRIES = int(os.environ.get("HOMEBREW_RECONCILE_ENTRIES", "2100"))
#: vps-infra's target for the reconcile (production saw a 122 MiB peak of 160 before batching).
CEILING_MIB = 120
CONTENT = Path(__file__).resolve().parents[2] / "content" / "open5e"
EFFECTS_LIBRARY = Path(__file__).resolve().parents[2] / "contract" / "fixtures" / "homebrew" / "effects-library.json"
SUB = "sub-reconcile"
TIMEOUT_S = 600


def records() -> list[tuple[str, dict]]:
    """`(kind, draft)` of every open material in Ukrainian."""
    found = []
    for path in sorted(CONTENT.glob("*/*.uk.json")):
        for record in json.loads(path.read_text(encoding="utf-8"))["records"]:
            found.append((record["kind"], record["draft"]))
    assert found, f"no open materials under {CONTENT}"
    return found


def effects_by_kind() -> dict[str, dict]:
    """The `data` keys of effects to seed per kind, from dnd's fixture: an item's (the wand: charges, spells, an
    action), a feat's, a subclass' features (also given to species)."""
    entries = json.loads(EFFECTS_LIBRARY.read_text(encoding="utf-8"))["entries"]
    by_name = {entry["compendium"]["name_en"]: entry["compendium"]["data"] for entry in entries}
    keys = ("effects", "item_base", "magic_bonus", "homebrew")
    found = {
        "item": by_name["Wand of Copper Sparks"],
        "feat": by_name["Road-Hardened"],
        "subclass": by_name["Silent Watch"],
        "species": by_name["Silent Watch"],
    }
    return {kind: {key: data[key] for key in keys if key in data} for kind, data in found.items()}


def seed(owner_url: str, count: int) -> None:
    """`count` public published entries, written as the owner role: each version holds what the catalog reads (names,
    the description, effects where the kind has them), so the reconcile has every row to write and every one to read
    whole."""
    start = datetime(2026, 11, 1, tzinfo=UTC)
    effects = effects_by_kind()
    with psycopg.connect(owner_url, autocommit=True) as conn:
        conn.execute("INSERT INTO users (sub, name) VALUES (%s, 'Звірка')", (SUB,))
        with conn.transaction():
            for n, (kind, draft) in zip(range(count), itertools.cycle(records()), strict=False):
                entry_id = new_entry_id()
                compendium = {
                    "name_uk": f"{draft['name_uk']} {n}",
                    "name_en": draft.get("name_en"),
                    "text_uk": draft.get("text_uk", ""),
                    "data": effects.get(kind, {}),
                }
                conn.execute(
                    "INSERT INTO entries (id, author_sub, category, draft, latest_version, visibility, created_at) "
                    "VALUES (%s, %s, %s, '{}', 1, 'public', %s)",
                    (entry_id, SUB, kind, start + timedelta(minutes=n)),
                )
                conn.execute(
                    "INSERT INTO entry_versions (entry_id, n, compendium, hash) VALUES (%s, 1, %s, %s)",
                    (entry_id, Jsonb(compendium), f"h{n}"),
                )


def searchable(owner_url: str) -> int:
    with psycopg.connect(owner_url) as conn:
        return conn.execute(
            "SELECT count(*) FROM catalog_entries WHERE text_lemmas IS NOT NULL AND read_rev IS NOT NULL"
        ).fetchone()[0]


def sampled_until(app: str, condition: Callable[[], bool]) -> tuple[bool, int]:
    """Whether `condition` came true within `TIMEOUT_S`; the largest `memory.current` of `app` sampled meanwhile."""
    highest = [0]
    done = threading.Event()

    def sample() -> None:
        while not done.is_set():
            highest[0] = max(highest[0], cgroup(app, "memory.current") or 0)

    sampler = threading.Thread(target=sample, daemon=True)
    sampler.start()
    try:
        return wait(condition, TIMEOUT_S), highest[0]
    finally:
        done.set()
        sampler.join()


def test_the_first_reconcile_after_0008_fits_in_the_memory_limit() -> None:
    assert docker("image", "inspect", IMAGE, check=False).returncode == 0, (
        f"no image {IMAGE}: docker build --target runtime -t {IMAGE} ."
    )
    name = f"homebrewrec-{uuid.uuid4().hex[:8]}"
    passwords = {key: secrets.token_urlsafe(16) for key in ("superuser", "owner", "app")}
    net, pg, app = f"{name}-net", f"{name}-pg", f"{name}-app"
    docker("network", "create", net)
    try:
        docker(
            "run", "-d", "--name", pg, "--network", net, "--network-alias", "pg", "-p", "127.0.0.1::5432",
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
        in_net = f"{PROJECT}:{passwords['owner']}@pg:5432/{PROJECT}"
        migrate = docker("run", "--rm", "--network", net, "-e", f"HOMEBREW_DATABASE_URL=postgresql://{in_net}",
                         IMAGE, "python", "-m", "homebrew.db", "migrate", check=False)  # fmt: skip
        assert migrate.returncode == 0, migrate.stdout + migrate.stderr
        port = docker("port", pg, "5432/tcp").stdout.split()[0].rsplit(":", 1)[1]
        owner_url = f"postgresql://{PROJECT}:{passwords['owner']}@127.0.0.1:{port}/{PROJECT}"
        seed(owner_url, ENTRIES)

        started = time.monotonic()
        docker(
            "run", "-d", "--name", app, "--network", net, "--memory", LIMIT, "--memory-swap", LIMIT,
            "-e", f"HOMEBREW_DATABASE_URL=postgresql://{PROJECT}_app:{passwords['app']}@pg:5432/{PROJECT}",
            "-e", "HOMEBREW_ID_CLIENT_ID=401868853128265733",
            "-e", f"HOMEBREW_LOGIN_KEY={secrets.token_hex(32)}",
            IMAGE,
        )  # fmt: skip
        finished, highest = sampled_until(app, lambda: searchable(owner_url) == ENTRIES)
        seconds = round(time.monotonic() - started, 1)
        peak = mib(cgroup(app, "memory.peak"))
        state = json.loads(docker("inspect", "-f", "{{json .State}}", app).stdout)
        report = (
            f"reconcile of {ENTRIES} entries with descriptions and effects, image {IMAGE}: "
            f"{seconds} s from the start, "
            f"sampled max {round(highest / MIB, 1)} MiB, memory.peak {peak} MiB, "
            f"searchable {searchable(owner_url)}, OOMKilled {state['OOMKilled']}"
        )
        logger.info("%s", report)
        if path := os.environ.get("HOMEBREW_MEMORY_REPORT"):
            with Path(path).open("a", encoding="utf-8") as file:
                file.write(report + "\n")

        assert finished, report + "\n" + docker("logs", app, check=False).stderr[-4000:]
        assert (state["Running"], state["OOMKilled"]) == (True, False), report
        with psycopg.connect(owner_url) as conn:
            assert conn.execute("SELECT count(*) FROM catalog_entries").fetchone()[0] == ENTRIES
        assert highest / MIB < CEILING_MIB, report
        assert peak is None or peak < CEILING_MIB, report
    finally:
        names = docker("ps", "-aq", "--filter", f"name={name}", check=False).stdout.split()
        if names:
            docker("rm", "-f", "-v", *names, check=False)
        docker("network", "rm", net, check=False)
