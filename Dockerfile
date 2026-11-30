# syntax=docker/dockerfile:1
# homebrew.voronin.app: the image `homebrew:local` on the server (deploy/project.toml).
#
#   web      the SPA (Node 22); node stays in this stage
#   deps     the Python environment from uv.lock, without the dev group, the package non-editable
#   runtime  python + the app + the built SPA + dnd-sheet's contract files + the license texts; what production runs
#
# The same image is the platform's migrate step: `python -m homebrew.db migrate` as the owner role
# (vps-infra deploy_app.py, step 4). The app itself connects as homebrew_app and never migrates.

# ---------------------------------------------------------------------------
# 1. The SPA
# ---------------------------------------------------------------------------
FROM node:22-alpine AS web

# The brand is a git dependency (package.json); npm needs git to fetch it.
RUN apk add --no-cache git

WORKDIR /web

# Manifests first: the dependency layer stays cached until the lock changes.
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
# tsc --noEmit && vite build (frontend/package.json)
RUN npm run build


# ---------------------------------------------------------------------------
# 2. Python dependencies with uv, from uv.lock: exactly the locked versions, no test tools.
#    The package is installed non-editable, so the final image needs no sources. No .pyc.
# ---------------------------------------------------------------------------
FROM python:3.12-slim AS deps

COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1

WORKDIR /src
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src/ src/
RUN uv sync --frozen --no-dev --no-editable


# ---------------------------------------------------------------------------
# 3. Runtime
# ---------------------------------------------------------------------------
FROM python:3.12-slim AS runtime

# MALLOC_ARENA_MAX: fewer glibc malloc arenas for the threadpool, less fragmentation in a 160 MB container.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH=/opt/venv/bin:$PATH \
    MALLOC_ARENA_MAX=2 \
    HOMEBREW_SPA_DIST=/app/frontend/dist \
    HOMEBREW_CONTRACT_DIR=/app/contract \
    HOMEBREW_LICENSES_DIR=/app/licenses

WORKDIR /app

# dnd-sheet's contract files: the format every draft is checked against (the app refuses to start without them).
COPY contract/ /app/contract/
# The license texts of the open materials (`/licenses`, GET /api/v1/licenses): the OGL 1.0a and each book's notice.
COPY translation/licenses/ /app/licenses/
COPY --from=deps /opt/venv /opt/venv
COPY --from=web /web/dist /app/frontend/dist

RUN useradd --create-home --uid 10001 app
USER app

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=30s --retries=6 \
    CMD python -c "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2).status == 200 else 1)"

# The git sha of the build groups errors by release in Sentry (homebrew.web.errors). vps-infra's
# deploy-app.yml passes it as the build arg GIT_SHA (`git-sha: true` in .github/workflows/deploy.yml);
# HOMEBREW_RELEASE can also be given directly. Last, so a new sha doesn't invalidate the layers above.
ARG GIT_SHA=
ARG HOMEBREW_RELEASE=$GIT_SHA
ENV HOMEBREW_RELEASE=$HOMEBREW_RELEASE

# 0.0.0.0: otherwise the port isn't reachable from the edge Caddy.
CMD ["uvicorn", "homebrew.main:app", "--host", "0.0.0.0", "--port", "8000"]
