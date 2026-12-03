"""The list paths under the production memory limit (N1, `pytest -m integration`): one author with
`HOMEBREW_MEMORY_ENTRIES` (default 200, the per-author cap) entries whose drafts are near the 256 KB limit, all
published, written as an older release left them
(a stored draft hash under another build key; on an image from before N1, no hash at all), so the first `/mine`
recomputes every hash, as it does after any release that changes the build.

The image runs with `--memory 160m --memory-swap 160m` (production's `mem_limit`; no swap to hide in), with the
Ukrainian analyzer of the catalog loaded at startup (pymorphy3, ~18 MiB), and is called from outside the container:
every entry made public through `PUT /api/v1/entries/{id}/sharing` (the app writes 200 catalog rows, lemmatizing each
name), `GET /api/v1/catalog` (a word-form search, page 1, page 2 signed in, five rounds), `/api/v1/mine`
(cold, then warm), `/api/v1/library/me`, dnd-sheet's `/api/v1/library` (the whole ~100 MB
body, then 304, then three bodies at once) and `/api/v1/versions/latest` for every id. The container must not be
OOM-killed; the cgroup's memory is sampled during each call and logged (`-o log_cli=true --log-cli-level=INFO`, or
written to the file `HOMEBREW_MEMORY_REPORT` names). `HOMEBREW_MEMORY_IMAGE` runs the same load against another
image (e.g. one built from an older commit, to compare); `HOMEBREW_MEMORY_CALLS` picks the calls.

Each entry is a class (`near_max_class`): a draft near 256 KB within every length limit (`limits.py`: a text is at
most 20 000 characters) takes the author's text and several feature texts, which only a class, subclass or species
has; a class is not name-checked, so all 200 can be public under one name. Its version is ~0.7 MB (the author's text
and the features' are both `text_uk` and `text_en`, and each feature's text is in `data.homebrew.features` too), a
heavier load than the spell of before the limits (~0.5 MB).
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import secrets
import threading
import time
import urllib.request
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from conftest import FIXTURES, PROJECT, docker, wait
from psycopg.types.json import Jsonb
from publishing.dnd_keys import DndKey

from homebrew.authoring.application.service import MAX_DRAFT_BYTES
from homebrew.authoring.domain.build import build_compendium, build_mechanics, normalize_data
from homebrew.authoring.domain.draft import Draft, Feature
from homebrew.authoring.domain.entry import content_hash
from homebrew.authoring.domain.limits import MAX_TEXT, length_problems
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.catalog.application.service import PAGE_SIZE
from homebrew.catalog.domain.catalog import CatalogQuery
from homebrew.catalog.infrastructure.lemmas import lemmas
from homebrew.catalog.infrastructure.postgres_catalog import PostgresCatalogStore
from homebrew.shared.ids import new_entry_id

pytestmark = pytest.mark.integration
logger = logging.getLogger(__name__)

IMAGE = os.environ.get("HOMEBREW_MEMORY_IMAGE", "homebrew:local")
ENTRIES = int(os.environ.get("HOMEBREW_MEMORY_ENTRIES", "200"))
#: Which calls to make (to measure one path alone against an image where an earlier one is fatal).
CALLS = os.environ.get("HOMEBREW_MEMORY_CALLS", "catalog,catalog_api,mine,library_me,dnd_library,latest").split(",")
CLASS = Path(__file__).resolve().parents[1] / "authoring" / "fixtures" / "class.json"
CATEGORY = "class"
#: The seeded entries' name: the catalog search below finds it by a word form («ланцюгом»).
NAME = "Іскристий ланцюг"
SUB = "sub-memory"
#: Production's `mem_limit` (deploy/compose.yml) and the peak this load must stay under.
LIMIT = "160m"
CEILING_MIB = 140
MIB = 1024 * 1024
KEY = DndKey("k-memory")


#: How close to `MAX_DRAFT_BYTES` a seeded draft is.
NEAR = 16 * 1024
_UNIT = "Ланцюг іскор перескакує між трьома істотами. "


def _text(chars: int) -> str:
    return (_UNIT * (chars // len(_UNIT) + 1))[:chars]


def _size(draft: Draft) -> int:
    return len(json.dumps(draft.to_json(), ensure_ascii=False).encode())


def near_max_class() -> Draft:
    """The class fixture named `NAME`, its text and its features' texts grown until the draft's JSON is just under
    `MAX_DRAFT_BYTES` (Cyrillic: 2 bytes a char), each text within `MAX_TEXT` characters: the author's text, then a
    feature of `MAX_TEXT` at a time, the last one as long as what is left."""
    base = Draft.from_json(json.loads(CLASS.read_text(encoding="utf-8")))
    draft = replace(base, name_uk=NAME, text_uk=_text(MAX_TEXT), features=base.features[:1])
    while (room := MAX_DRAFT_BYTES - _size(draft) - 256) > 1024:  # 256: a feature's own keys
        chars = MAX_TEXT
        while len(_text(chars).encode()) > room:
            chars = chars * room // len(_text(chars).encode()) - 1
        level = min(len(draft.features) + 1, 20)
        feature = Feature(f"Вміння {len(draft.features) + 1}", level, _text(chars))
        draft = replace(draft, features=(*draft.features, feature))
    assert MAX_DRAFT_BYTES - NEAR < _size(draft) <= MAX_DRAFT_BYTES, _size(draft)
    assert length_problems(draft) == []
    return draft


@dataclass
class App:
    name: str
    url: str
    owner_url: str
    token: str
    ids: list[str] = field(default_factory=list)


@dataclass
class Sample:
    """The container's cgroup memory during one call: the largest `memory.current` sampled and `memory.peak`
    (the kernel's high-water mark since the container started) afterwards, in MiB."""

    name: str
    seconds: float
    sampled_max: float
    peak: float | None
    detail: str = ""


def cgroup(app: str, file: str) -> int | None:
    result = docker("exec", app, "cat", f"/sys/fs/cgroup/{file}", check=False)
    return int(result.stdout.strip()) if result.returncode == 0 and result.stdout.strip().isdigit() else None


def measured(app: str, name: str, call: Callable[[], str]) -> Sample:
    """Runs `call` while a thread samples the container's `memory.current`."""
    highest = [cgroup(app, "memory.current") or 0]
    done = threading.Event()

    def sample() -> None:
        while not done.is_set():
            value = cgroup(app, "memory.current")
            if value:
                highest[0] = max(highest[0], value)

    sampler = threading.Thread(target=sample, daemon=True)
    sampler.start()
    started = time.monotonic()
    try:
        detail = call()
    except Exception as error:  # recorded: a killed container still reports what it saw
        detail = f"FAILED {type(error).__name__}: {error}"[:300]
    finally:
        seconds = time.monotonic() - started
        done.set()
        sampler.join()
    return Sample(name, round(seconds, 2), round(highest[0] / MIB, 1), mib(cgroup(app, "memory.peak")), detail)


def mib(value: int | None) -> float | None:
    return None if value is None else round(value / MIB, 1)


def get(
    url: str, headers: dict[str, str], *, method: str = "GET", body: dict | None = None
) -> tuple[int, dict[str, str], bytes]:
    data = None if body is None else json.dumps(body).encode()
    if data is not None:
        headers = {**headers, "Content-Type": "application/json"}
    request = urllib.request.Request(url, headers=headers, method=method, data=data)
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            chunks = []
            while chunk := response.read(1 << 20):
                chunks.append(chunk)
            return response.status, {k.lower(): v for k, v in response.headers.items()}, b"".join(chunks)
    except urllib.error.HTTPError as error:
        with error:  # closed here: an open 4xx is a ResourceWarning later
            return error.code, {k.lower(): v for k, v in error.headers.items()}, error.read()


def seed(owner_url: str, token: str, count: int) -> list[str]:
    """`count` published entries of one author, written as the owner role straight into the tables (the API caps
    creations at 50 a day): drafts near the size limit, each with its built version, and the right draft hash
    stored under another release's build key (so it does not count)."""
    contract = JsonFormatContract.load(repo_contract_dir())
    draft = near_max_class()
    draft_json = Jsonb(draft.to_json())
    start = datetime(2026, 11, 1, tzinfo=UTC)
    ids: list[str] = []
    with psycopg.connect(owner_url, autocommit=True) as conn:
        conn.execute("INSERT INTO users (sub, name) VALUES (%s, 'Памʼять')", (SUB,))
        conn.execute(
            "INSERT INTO sessions (token_hash, sub, sid, id_token, expires_at) VALUES (%s, %s, 'sid', 'id', %s)",
            (hashlib.sha256(token.encode()).digest(), SUB, datetime.now(UTC) + timedelta(hours=2)),
        )
        for n in range(count):
            entry_id = new_entry_id()
            compendium = build_compendium(entry_id, CATEGORY, draft)
            compendium["data"] = normalize_data(compendium["data"], contract.data_keys(CATEGORY))
            mechanics = build_mechanics(entry_id, CATEGORY, draft)
            with conn.transaction():
                conn.execute(
                    "INSERT INTO entries (id, author_sub, category, draft, latest_version, created_at) "
                    "VALUES (%s, %s, %s, %s, 1, %s)",
                    (entry_id, SUB, CATEGORY, draft_json, start + timedelta(minutes=n)),
                )
                conn.execute(
                    "INSERT INTO entry_versions (entry_id, n, compendium, mechanics, hash) VALUES (%s, 1, %s, %s, %s)",
                    (entry_id, Jsonb(compendium), Jsonb(mechanics), content_hash(compendium, mechanics)),
                )
            ids.append(entry_id)
        has_build = conn.execute(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = 'entries' AND column_name = 'draft_hash_build'"
        ).fetchone()
        if has_build:
            conn.execute(
                "UPDATE entries SET draft_hash = v.hash, draft_hash_rev = draft_rev, "
                "draft_hash_build = 'an-older-release' FROM entry_versions v WHERE v.entry_id = entries.id"
            )
    return ids


def at_once(count: int, url: str, headers: Callable[[], dict[str, str]]) -> str:
    """`count` GETs of `url` at the same time: each must be a whole 200 body, all of the same length."""
    results: list[tuple[int, int, bytes] | BaseException] = []

    def one() -> None:
        try:
            results.append(size_of(url, headers()))
        except Exception as error:  # recorded: checked below
            results.append(error)

    threads = [threading.Thread(target=one) for _ in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert all(isinstance(r, tuple) and r[0] == 200 and r[2].endswith(b"]}") for r in results), results
    assert len({r[1] for r in results}) == 1, results
    return f"{count} x {results[0][1] / MIB:.1f} MiB"


def size_of(url: str, headers: dict[str, str]) -> tuple[int, int, bytes]:
    """Status, body length and the body's last bytes, without keeping the body."""
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=300) as response:
        size, tail = 0, b""
        while chunk := response.read(1 << 20):
            size += len(chunk)
            tail = (tail + chunk)[-16:]
        return response.status, size, tail


#: dnd-sheet's `/.well-known/jwks.json` for the app, run in the image itself on the test network. The JWKS comes in
#: through the environment, not a mounted file: a pytest temp dir is 0700 and owned by the runner's user, which the
#: image's uid 10001 cannot read on Linux (Docker Desktop's mounts hide that).
JWKS_SERVER = """
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
body = os.environ["JWKS"].encode()
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        found = self.path == "/.well-known/jwks.json"
        self.send_response(200 if found else 404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body) if found else 0))
        self.end_headers()
        if found:
            self.wfile.write(body)
    def log_message(self, *args):
        pass
ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
"""
JWKS_URL = "http://dndsheet-app:8000/.well-known/jwks.json"
#: Run inside the app container: can it fetch the JWKS (exit 0) or not.
JWKS_PROBE = f"import urllib.request; urllib.request.urlopen({JWKS_URL!r}, timeout=2).read()"


def make_public(app: App, cookie: dict[str, str]) -> str:
    """Every entry public: each `SharingChanged` makes the app lemmatize the name and write the catalog row."""
    for entry_id in app.ids:
        status, _, body = get(
            f"{app.url}/api/v1/entries/{entry_id}/sharing",
            cookie,
            method="PUT",
            body={"visibility": "public", "show_author": True},
        )
        assert status == 200, body[:500]
    # The rows the app wrote, searched as the app does (the HTTP route belongs to the catalog API's task).
    store = PostgresCatalogStore(lambda: psycopg.connect(app.owner_url), lemmas)
    assert store.ids() == set(app.ids)
    page = store.search(CatalogQuery(q="ланцюгом"), PAGE_SIZE)  # `NAME`, «Іскристий ланцюг», by a word form
    assert page.total == len(app.ids) and len(page.items) == min(PAGE_SIZE, len(app.ids)), page.total
    return f"{len(app.ids)} rows; search «ланцюгом»: {page.total} hits"


def catalog_api(app: App, cookie: dict[str, str]) -> str:
    """The route itself over the 200 rows: a word-form search and a plain page, anonymous, then page 2 signed in,
    each several times (the query path, its names join and the response)."""
    for _ in range(5):
        status, headers, body = get(f"{app.url}/api/v1/catalog?q=%D0%BB%D0%B0%D0%BD%D1%86%D1%8E%D0%B3%D0%BE%D0%BC", {})
        assert status == 200, body[:500]
        found = json.loads(body)
        assert found["total"] == ENTRIES and len(found["items"]) == min(PAGE_SIZE, ENTRIES), body[:300]
        assert headers["cache-control"] == "private, no-store"
        assert found["items"][0]["author"] == "Памʼять"
        status, _, body = get(f"{app.url}/api/v1/catalog", {})
        assert status == 200, body[:500]
        status, _, body = get(f"{app.url}/api/v1/catalog?page=2", {})
        assert status == 401 and json.loads(body)["code"] == "sign_in_required", body[:300]
        status, _, body = get(f"{app.url}/api/v1/catalog?page=2&kind=class", cookie)
        assert status == 200, body[:500]
    for wildcard in ("%25", "_", "%5C", "%25%25"):  # `%`, `_`, `\`: literal text, never everything, never a 500
        status, _, body = get(f"{app.url}/api/v1/catalog?q={wildcard}", {})
        assert status == 200 and json.loads(body)["total"] == 0, (wildcard, body[:300])
    return f"{len(found['items'])} of {found['total']} items, {len(body)} B"


@pytest.fixture(scope="module")
def app() -> Iterator[App]:
    assert docker("image", "inspect", IMAGE, check=False).returncode == 0, (
        f"no image {IMAGE}: docker build --target runtime -t {IMAGE} ."
    )
    name = f"homebrewmem-{uuid.uuid4().hex[:8]}"
    passwords = {key: secrets.token_urlsafe(16) for key in ("superuser", "owner", "app")}
    net, pg = f"{name}-net", f"{name}-pg"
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
        token = secrets.token_urlsafe(32)
        ids = seed(owner_url, token, ENTRIES)

        # dnd-sheet's JWKS, served on the network under the name the app is told.
        dnd = f"{name}-dnd"
        docker(
            "run", "-d", "--name", dnd, "--network", net, "--network-alias", "dndsheet-app",
            "-e", f"JWKS={json.dumps({'keys': [KEY.jwk()]})}", IMAGE, "python", "-c", JWKS_SERVER,
        )  # fmt: skip

        app = f"{name}-app"
        docker(
            "run", "-d", "--name", app, "--network", net, "--memory", LIMIT, "--memory-swap", LIMIT,
            "-p", "127.0.0.1::8000",
            "-e", f"HOMEBREW_DATABASE_URL=postgresql://{PROJECT}_app:{passwords['app']}@pg:5432/{PROJECT}",
            "-e", "HOMEBREW_ID_CLIENT_ID=401868853128265733",
            "-e", f"HOMEBREW_LOGIN_KEY={secrets.token_hex(32)}",
            "-e", f"HOMEBREW_DND_JWKS_URL={JWKS_URL}",
            IMAGE,
        )  # fmt: skip

        def healthy() -> bool:
            state = docker("inspect", "-f", "{{.State.Health.Status}}", app, check=False).stdout.strip()
            assert state in {"starting", "healthy"}, docker("logs", app, check=False).stderr[-4000:]
            return state == "healthy"

        assert wait(healthy, 90), docker("logs", app, check=False).stderr[-4000:]

        # Before any dnd call: a failed JWKS fetch is remembered for a minute, so the app must reach it first time.
        def jwks_reachable() -> bool:
            return docker("exec", app, "python", "-c", JWKS_PROBE, check=False).returncode == 0

        assert wait(jwks_reachable, 30), (
            f"the app container cannot fetch the test JWKS at {JWKS_URL}: "
            + docker("exec", app, "python", "-c", JWKS_PROBE, check=False).stderr[-1000:]
            + "\nJWKS server: "
            + str(docker("logs", dnd, check=False).stderr[-2000:])
        )
        app_port = docker("port", app, "8000/tcp").stdout.split()[0].rsplit(":", 1)[1]
        url = f"http://127.0.0.1:{app_port}"
        bearer = {"Authorization": f"Bearer {KEY.sign(datetime.now(UTC), sub=SUB)}"}
        status, _, body = get(f"{url}/api/v1/versions/latest?ids=", bearer)
        assert status == 200, (
            f"a dnd call fails before the load ({status}): {body[:500]!r}; "
            + docker("logs", app, check=False).stderr[-2000:]
        )
        yield App(app, url, owner_url, token, ids)
    finally:
        names = docker("ps", "-aq", "--filter", f"name={name}", check=False).stdout.split()
        if names:
            docker("rm", "-f", "-v", *names, check=False)
        docker("network", "rm", net, check=False)


def test_list_paths_fit_in_the_memory_limit(app: App) -> None:
    cookie = {"Cookie": f"homebrew_session={app.token}"}

    def dnd() -> dict[str, str]:
        return {"Authorization": f"Bearer {KEY.sign(datetime.now(UTC), sub=SUB)}"}

    def mine() -> str:
        status, _, body = get(f"{app.url}/api/v1/mine", cookie)
        assert status == 200, body[:500]
        states = [row["state"] for row in json.loads(body)["entries"]]
        assert states == ["published"] * ENTRIES
        return f"{len(body)} B"

    def library_me() -> str:
        status, _, body = get(f"{app.url}/api/v1/library/me", cookie)
        assert status == 200, body[:500]
        assert [item["id"] for item in json.loads(body)["items"]] == app.ids
        return f"{len(body)} B"

    etag: list[str] = []

    def dnd_library() -> str:
        status, headers, body = get(f"{app.url}/api/v1/library", dnd())
        assert status == 200, body[:500]
        entries = json.loads(body)["entries"]
        assert [entry["id"] for entry in entries] == app.ids
        assert all(entry["version"] == 1 for entry in entries)
        etag.append(headers["etag"])
        return f"{len(body) / MIB:.1f} MiB body"

    def dnd_library_304() -> str:
        status, _, body = get(f"{app.url}/api/v1/library", {**dnd(), "If-None-Match": etag[0]})
        assert (status, body) == (304, b"")
        return "304"

    def dnd_library_three_at_once() -> str:
        return at_once(3, f"{app.url}/api/v1/library", dnd)

    def latest() -> str:
        status, _, body = get(f"{app.url}/api/v1/versions/latest?ids={','.join(app.ids)}", dnd())
        assert status == 200, body[:500]
        assert json.loads(body) == dict.fromkeys(app.ids, 1)
        return f"{len(body)} B"

    idle, idle_peak = mib(cgroup(app.name, "memory.current")), mib(cgroup(app.name, "memory.peak"))
    calls = [
        ("catalog", "catalog: every entry made public (rows written by the app)", lambda: make_public(app, cookie)),
        (
            "catalog_api",
            "GET /api/v1/catalog (q, anonymous page 1, 401 on page 2, signed-in page 2) x5",
            lambda: catalog_api(app, cookie),
        ),
        ("mine", "/api/v1/mine (cold: every stored hash is another build's, all recomputed)", mine),
        ("mine", "/api/v1/mine (warm)", mine),
        ("library_me", "/api/v1/library/me", library_me),
        ("dnd_library", "dnd /api/v1/library", dnd_library),
        ("dnd_library", "dnd /api/v1/library (If-None-Match)", dnd_library_304),
        ("dnd_library", "dnd /api/v1/library, three at once", dnd_library_three_at_once),
        ("latest", "dnd /api/v1/versions/latest", latest),
    ]
    samples = [measured(app.name, label, call) for key, label, call in calls if key in CALLS]
    stats = docker("stats", "--no-stream", "--format", "{{.MemUsage}}", app.name, check=False).stdout.strip()

    report = [
        f"{ENTRIES} entries, image {IMAGE}: idle memory.current {idle} MiB, memory.peak since start {idle_peak} MiB; "
        f"docker stats after: {stats or 'n/a'}"
    ]
    report += [
        f"{s.name}: {s.seconds} s, sampled max {s.sampled_max} MiB, memory.peak {s.peak} MiB ({s.detail})"
        for s in samples
    ]
    logger.info("memory under load:\n%s", "\n".join(report))
    if path := os.environ.get("HOMEBREW_MEMORY_REPORT"):
        Path(path).write_text("\n".join(report) + "\n", encoding="utf-8")

    state = json.loads(docker("inspect", "-f", "{{json .State}}", app.name).stdout)
    assert (state["Running"], state["OOMKilled"]) == (True, False), report
    assert not [s for s in samples if s.detail.startswith("FAILED")], report
    assert docker("inspect", "-f", "{{.RestartCount}}", app.name).stdout.strip() == "0"
    if "mine" in CALLS and IMAGE == "homebrew:local":  # the cold /mine stored every hash under this build
        with psycopg.connect(app.owner_url) as conn:
            builds = conn.execute("SELECT DISTINCT draft_hash_build FROM entries").fetchall()
        assert builds != [("an-older-release",)] and len(builds) == 1, builds
    # Headroom, not just survival: every call stays well under the limit, by the samples and by the kernel's
    # high-water mark (which also catches what the samples miss between them). vps-infra wants to hear before
    # production passes ~140 MiB of its 160 MB.
    assert max(s.sampled_max for s in samples) < CEILING_MIB, report
    assert all(s.peak is None or s.peak < CEILING_MIB for s in samples), report
