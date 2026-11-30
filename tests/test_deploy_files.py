"""The deploy files keep the platform's rules (vps-infra docs/platform.md) and the plan's limits."""

import base64
import hashlib
import importlib.util
import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "deploy"
WORKFLOWS = ROOT / ".github" / "workflows"
PLATFORM = "ihor-voronin/vps-infra/.github/workflows/deploy-app.yml@v1"


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def csp() -> dict[str, list[str]]:
    """The site's Content-Security-Policy as {directive: sources}."""
    found = re.search(r'Content-Security-Policy "([^"]+)"', text(DEPLOY / "site.caddy"))
    assert found, "site.caddy has no Content-Security-Policy header"
    policy: dict[str, list[str]] = {}
    for part in found.group(1).split(";"):
        name, *sources = part.split()
        policy[name] = sources
    return policy


def csp_hashes():
    """scripts/csp_hashes.py, loaded by path (scripts/ is not a package)."""
    spec = importlib.util.spec_from_file_location("csp_hashes", ROOT / "scripts" / "csp_hashes.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def status_page_script_sources() -> list[str]:
    return csp_hashes().script_sources()


def test_csp_hashes_takes_inline_scripts_only(tmp_path: Path):
    """`data-src` is not `src`: such a script is inline and needs its hash; only `src=` scripts are skipped."""
    (tmp_path / "a.html").write_text(
        '<script data-src="x">one()</script><script src="/a.js"></script><script SRC = "/b.js"></script>'
        '<script type="module">two()</script>',
        encoding="utf-8",
    )
    module = csp_hashes()
    found = module.script_sources(tmp_path)
    assert len(found) == 2
    assert found == sorted(
        f"'sha256-{base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()}'" for body in ("one()", "two()")
    )


def test_compose_app_service():
    compose = text(DEPLOY / "compose.yml")
    assert re.search(r"^name: homebrew$", compose, re.MULTILINE)
    assert re.search(r"^  app:$", compose, re.MULTILINE)
    assert len(re.findall(r"^  \w[\w-]*:$", compose, re.MULTILINE)) == 1 + 2  # app; networks edge, pg
    assert "image: ${DEPLOY_IMAGE:-homebrew:local}" in compose
    assert "container_name: homebrew-app" in compose
    assert "env_file: [.env, database.env]" in compose
    assert "mem_limit: 160m" in compose
    assert "driver: json-file" in compose
    assert 'options: { max-size: "10m", max-file: "3" }' in compose
    assert "networks: [edge, pg]" in compose
    assert "restart: unless-stopped" in compose
    assert re.search(r"^networks:\n  edge:\n    external: true\n  pg:\n    external: true\n", compose, re.MULTILINE)


def test_project_file():
    project = tomllib.loads(text(DEPLOY / "project.toml"))
    assert project["slug"] == "homebrew"
    assert project["image"] == "homebrew:local"
    assert project["compose"] == "deploy/compose.yml"
    assert project["site"] == "deploy/site.caddy"
    assert project["container"] == "homebrew-app"
    assert project["health_url"] == "https://homebrew.voronin.app/healthz"
    assert project["server"] == "deploy/secrets/server.toml"
    assert project["ssh_key"] == "deploy/secrets/ssh/deploy_ed25519"
    assert project["migrate"] == ["python", "-m", "homebrew.db", "migrate"]
    assert project["migrate_env"] == "deploy/secrets/migrate.env"
    assert project["files"] == {".env": "deploy/secrets/prod.env", "database.env": "deploy/secrets/database.env"}


def test_site_block():
    site = text(DEPLOY / "site.caddy")
    assert re.search(r"^homebrew\.voronin\.app \{$", site, re.MULTILINE)
    assert re.search(r"^\timport status homebrew$", site, re.MULTILINE)
    assert re.search(r"request_body \{\s*max_size 512KB\s*\}", site)
    assert re.search(r"^\treverse_proxy homebrew-app:8000$", site, re.MULTILINE)
    assert "encode zstd gzip" in site
    assert '"public, max-age=31536000, immutable"' in site
    assert "not path /assets/brand/*" in site  # the brand's files keep their names: the app caches them a day
    for header in ("Strict-Transport-Security", "X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy"):
        assert header in site


def test_csp():
    policy = csp()
    assert policy["default-src"] == ["'self'"]
    assert policy["script-src"][:2] == ["'self'", "https://www.googletagmanager.com"]
    assert policy["connect-src"] == [
        "'self'",
        "https://*.google-analytics.com",
        "https://*.analytics.google.com",
        "https://www.googletagmanager.com",
        "https://o4512520735293440.ingest.de.sentry.io",
    ]
    assert policy["img-src"] == [
        "'self'",
        "data:",
        "https://*.google-analytics.com",
        "https://www.googletagmanager.com",
    ]
    # The status pages are self-contained: one inline <style> each.
    assert policy["style-src"] == ["'self'", "'unsafe-inline'"]
    assert policy["font-src"] == ["'self'"]
    assert policy["frame-ancestors"] == ["'none'"]
    assert policy["base-uri"] == ["'self'"]
    assert policy["form-action"] == ["'self'", "https://id.voronin.app"]
    assert "'unsafe-inline'" not in policy["script-src"]
    assert "'unsafe-eval'" not in policy["script-src"]


def test_csp_allows_exactly_the_status_pages_inline_scripts():
    expected = status_page_script_sources()
    assert expected, "the status pages have an inline script (it fills the address and the time)"
    hashes = sorted(source for source in csp()["script-src"] if source.startswith("'sha256-"))
    assert hashes == expected, f"update script-src in deploy/site.caddy: python scripts/csp_hashes.py → {expected}"


def test_dockerfile():
    dockerfile = text(ROOT / "Dockerfile")
    for stage in ("FROM node:22-alpine AS web", "FROM python:3.12-slim AS deps", "FROM python:3.12-slim AS runtime"):
        assert stage in dockerfile
    assert "COPY contract/ /app/contract/" in dockerfile  # ruling R9
    assert "HOMEBREW_CONTRACT_DIR=/app/contract" in dockerfile
    assert "COPY translation/licenses/ /app/licenses/" in dockerfile  # served on /licenses
    assert "HOMEBREW_LICENSES_DIR=/app/licenses" in dockerfile
    assert "COPY --from=web /web/dist /app/frontend/dist" in dockerfile
    assert "HOMEBREW_SPA_DIST=/app/frontend/dist" in dockerfile
    assert "useradd --create-home --uid 10001 app" in dockerfile
    assert "USER app" in dockerfile
    assert "HEALTHCHECK" in dockerfile and "/healthz" in dockerfile
    assert "ENV HOMEBREW_RELEASE=$HOMEBREW_RELEASE" in dockerfile
    assert 'CMD ["uvicorn", "homebrew.main:app", "--host", "0.0.0.0", "--port", "8000"]' in dockerfile
    assert "--no-dev" in dockerfile


def test_image_has_no_secrets():
    ignored = text(ROOT / ".dockerignore").splitlines()
    assert "deploy" in ignored
    assert ".git" in ignored


def test_deploy_and_rollback_workflows():
    deploy = text(WORKFLOWS / "deploy.yml")
    assert f"uses: {PLATFORM}" in deploy
    assert "platform-ref: v1" in deploy
    assert "target: runtime" in deploy
    assert "git-sha: true" in deploy  # the build arg GIT_SHA → HOMEBREW_RELEASE
    assert "url: https://homebrew.voronin.app" in deploy
    assert "group: deploy-homebrew" in deploy
    assert "vars.DEPLOY_ENABLED == 'true'" in deploy
    rollback = text(WORKFLOWS / "rollback.yml")
    assert f"uses: {PLATFORM}" in rollback
    assert "action: rollback" in rollback
    assert "url: https://homebrew.voronin.app" in rollback
    assert "group: deploy-homebrew" in rollback
    # Only the secret deploy-app.yml@v1 declares (on.workflow_call.secrets), not every repository secret.
    secrets = "    secrets:\n      GIT_CRYPT_KEY: ${{ secrets.GIT_CRYPT_KEY }}\n"
    for workflow in (deploy, rollback):
        assert re.sub(r" *#[^\n]*", "", workflow).count(secrets) == 1
        assert "inherit" not in workflow


def test_prod_env_has_the_settings():
    raw = (DEPLOY / "secrets" / "prod.env").read_bytes()
    if raw.startswith(b"\x00GITCRYPT"):
        pytest.skip("prod.env is encrypted (no git-crypt key)")
    names = {line.split("=", 1)[0] for line in raw.decode().splitlines() if "=" in line and not line.startswith("#")}
    assert {
        "HOMEBREW_ID_CLIENT_ID",
        "HOMEBREW_LOGIN_KEY",
        "HOMEBREW_DND_JWKS_URL",
        "HOMEBREW_PUBLIC_URL",
        "HOMEBREW_GA_ID",
        "HOMEBREW_SENTRY_DSN",
        "HOMEBREW_SENTRY_WEB_DSN",
    } == names  # exactly these: HOMEBREW_DATABASE_URL is database.env's (vps-infra), the app role
