# voronin.app.homebrew

**homebrew.voronin.app**: a D&D 5e homebrew constructor for [dnd.voronin.app](https://dnd.voronin.app).
People create their own classes, subclasses, species, backgrounds, feats, optional features,
spells and items (no monsters) in the same format as dnd-sheet's compendium. What a player creates
or saves lands in their library, and a dnd-sheet character with the «Homebrew» checkbox on can
pick from it in the wizard and on level-up.

- Concept and plan: https://claude.ai/artifact/S2fB6jLFSZWDDchpnR8onL
- Sign-in: [id.voronin.app](https://github.com/ihor-voronin/voronin.app.id) (OIDC client, code + PKCE)
- Platform (server, Postgres, edge Caddy, deploys): [vps-infra](https://github.com/ihor-voronin/vps-infra)
- Brand (accent `#d1a654`, mark, `css/projects/homebrew.css`): [voronin.app.brand](https://github.com/ihor-voronin/voronin.app.brand)

## Status

The deploy files are ready (stage 1, Task 14); the first deploy waits for vps-infra (see «First deploy» below). Stage 1 (MVP) plan: [docs/superpowers/plans/2026-11-30-stage-1-mvp.md](docs/superpowers/plans/2026-11-30-stage-1-mvp.md).

## Develop

```
uv sync                                  # dependencies (Python 3.12+)
uv run ruff check . && uv run ruff format --check .
uv run pytest                            # unit tests
uv run pytest -m integration             # migrations and schema on PostgreSQL 18; needs Docker
uv run lint-imports                      # DDD layer contracts
```

The SPA lives in `frontend/` (React, TypeScript, Vite, on the [voronin.app.brand](https://github.com/ihor-voronin/voronin.app.brand)
UI kit pinned in `package.json`). Node 22:

```
cd frontend
npm ci
npm run typecheck && npm run lint && npx vitest run
npm run build                            # frontend/dist; the server serves it from HOMEBREW_SPA_DIST
npm run dev                              # Vite on :5173, /api proxied to :8000 (VITE_API_TARGET)
```

The server (`src/homebrew/web/spa.py`) serves `dist/` and writes each route's `<head>` (title, robots, Open Graph,
JSON-LD; the consent banner script when `HOMEBREW_GA_ID` is set) into `index.html`; errors outside `/api` are the
brand's status pages (`src/homebrew/web/status_pages/`, copied from the brand at the pinned commit).

The schema is plain SQL in `src/homebrew/db/migrations/` (forward only, checksummed). Apply it as the
schema owner role with `python -m homebrew.db migrate` (`--url` or `HOMEBREW_DATABASE_URL`);
`python -m homebrew.db pending` lists what is missing. The app role has no DDL rights, so the app
never migrates. `tests/integration/fixtures/` are copies of vps-infra's `postgresql.conf` and
`create-project.sql`: keep them in step.

## End-to-end tests (`e2e/`)

Playwright checks of the live site as a signed-in owner: every entry kind, versions, sharing, the public catalog,
consent and analytics privacy, mobile layout. Not part of CI: it needs the owner's own sign-in (saved by hand with
`npm run login -- main`, never typed by the script) and it creates a few entries named `e2e …` on the real site
(a per-run budget guards the 50-a-day limit). The catalog scenarios skip themselves while `GET /api/v1/catalog`
answers 404. See `e2e/README.md` (Ukrainian):

```
cd e2e && npm ci && npx playwright install chromium
npm run login -- main        # a headed browser; you sign in
npm run test:anon            # anonymous checks only
npm test                     # anon + main + second
```

## How it fits together

| Who | What it does for homebrew |
| --- | --- |
| id.voronin.app | sign-in; homebrew keeps its own session (`homebrew_session`) and knows people by the id `sub` |
| dnd.voronin.app | reads a player's library server to server (`GET /api/v1/library`, an Ed25519 JWT signed by dnd-sheet, 60 s) and keeps snapshots of the versions a character took |
| homebrew | entries, versions, library, cards (screen, PNG); never reads or writes characters |

## Names (voronin.app convention)

Repo `voronin.app.homebrew`, domain `homebrew.voronin.app`, slug `homebrew` (database `homebrew`,
roles `homebrew`/`homebrew_app`, `/opt/homebrew`), containers `homebrew-*`, bot `@voronin_homebrew_bot`.

## Secrets (`deploy/secrets/`, git-crypt)

Every file in `deploy/secrets/` goes into git encrypted with git-crypt (`deploy/secrets/.gitattributes`);
CI's `checks` fails if one reaches the index as plaintext (`scripts/check_secrets_encrypted.py`).
The key is the Actions secret `GIT_CRYPT_KEY` (`git-crypt export-key` → base64); the owner keeps a
copy in `deploy/secrets/local/` (ignored, never committed). On a new machine: `git-crypt unlock <key file>`.

| File | What | Written by |
| --- | --- | --- |
| `prod.env` | the app's settings, `/opt/homebrew/.env`: `HOMEBREW_ID_CLIENT_ID` (id.voronin.app client), `HOMEBREW_LOGIN_KEY` (signs the sign-in flow cookie: hex of 32+ random bytes, `python -c "import secrets; print(secrets.token_hex(32))"`), `HOMEBREW_DND_JWKS_URL`, `HOMEBREW_PUBLIC_URL`, `HOMEBREW_GA_ID`, `HOMEBREW_SENTRY_DSN`, `HOMEBREW_SENTRY_WEB_DSN` | stage 1 |
| `database.env` | `HOMEBREW_DATABASE_URL` of the app role `homebrew_app`, `/opt/homebrew/database.env` | vps-infra `new_project_secrets.py` |
| `migrate.env` | `HOMEBREW_DATABASE_URL` of the owner role `homebrew`, only for the migrate step | vps-infra `new_project_secrets.py` |
| `server.toml` | host, user, port of the VPS | stage 1 |
| `ssh/deploy_ed25519` | this project's deploy key (`ssh-keygen -t ed25519 -C homebrew-deploy`); the public half goes to vps-infra `projects/homebrew.toml` | stage 1 |

## Deploy

Production runs on the shared VPS of [vps-infra](https://github.com/ihor-voronin/vps-infra): one container
`homebrew-app` (`deploy/compose.yml`, `mem_limit: 160m`, logs rotated 3 × 10 MB) on the networks `edge` (the
shared Caddy, `deploy/site.caddy`) and `pg` (the shared PostgreSQL). A green CI on main runs
`.github/workflows/deploy.yml`, which calls vps-infra's `deploy-app.yml@v1`: it builds the `runtime` image
(`Dockerfile`: the SPA, the Python environment from `uv.lock`, dnd-sheet's `contract/`; uid 10001; `HEALTHCHECK` on
`/healthz`; the build arg `GIT_SHA` becomes `HOMEBREW_RELEASE`, the release in Sentry), migrates with
`python -m homebrew.db migrate` as the owner role (`deploy/project.toml`), starts the app as `homebrew_app`, waits
for its health and `https://homebrew.voronin.app/healthz`, and rolls back on failure. Actions → Rollback swaps the
running release with the previous one.

**Rollback**: once any entry is `public`, rolling back to a release before the one that added that visibility breaks
reads of it (the old code does not know `public`: its entry, its author's list and the libraries of everyone who saved
it answer 500). Roll forward instead. To roll back below this release anyway, first switch the public entries to
`link` (save their ids), then roll back; flip them back after rolling forward.

**Runbook**: Sentry reports a failed catalog refresh → the row was dropped (fail closed); the next event or a restart
(the startup reconcile) repairs it.

The edge (`deploy/site.caddy`): HSTS, `nosniff`, no frames, a Content-Security-Policy (the app's own scripts, gtag
after consent, the brand status pages' one inline script by its sha256: `python scripts/csp_hashes.py`; a test fails
when a status page's script changes and the CSP did not), request bodies up to 512 KB, a year of cache for the
hashed `/assets/*`, and vps-infra's 502/503/504 and «оновлюється» pages through `import status homebrew`.

**Memory**: the budget is 160 MB (`mem_limit: 160m`, set by vps-infra; 128 MB until the catalog's analyzer, raised
2026-11-30; vps-infra wants to hear before the peak passes ~140 MiB). Measured 2026-11-30 on the runtime image
(Sentry SDK loaded, `docker stats --no-stream`): 62 MiB right after start, 66–68 MiB once warm, at most 76 MiB in
samples while publishing ~50 entries with their PNG cards (cgroup `memory.peak`, page cache included: 87 MiB).
The list paths never load drafts (`/mine` and the library read one summary query; `entries.draft_hash`, migration
0002), and dnd-sheet's `/api/v1/library` streams its body a few versions per query: with one author's 200 published
entries near the 256 KB draft limit (a ~100 MB library body) the cgroup peak stays at ~74 MiB, ~83 MiB with three
library bodies at once, under `--memory 128m --memory-swap 128m`, including the first `/mine` after a release that
changes the build (every stored hash recomputed) (`tests/integration/test_memory.py`; the code before this was
OOM-killed by each of `/mine`, `/library/me` and dnd's `/library`). The catalog's Ukrainian analyzer (pymorphy3,
loaded at startup) adds ~18 MiB: measured 2026-11-30 with the same 200 entries all made public, idle 80 MiB (62
before), cgroup peak 104–107 MiB with three library bodies at once (84 before), all at 128m. The memory test now
runs under `--memory 160m --memory-swap 160m` and fails above 140 MiB.

### First deploy (owner runbook)

1. **Repository.** Add the git-crypt key as the Actions secret `GIT_CRYPT_KEY` (`git-crypt export-key` → base64,
   as in dnd-sheet). The deploy key is already in `deploy/secrets/ssh/deploy_ed25519` (its public half:
   `deploy_ed25519.pub`).
2. **vps-infra.** `projects/homebrew.toml` (slug `homebrew`, domain `homebrew.voronin.app`, `database = true`,
   the deploy key's public half), then
   `python scripts/new_project_secrets.py homebrew --app-repo ../voronin.app.homebrew --url-env HOMEBREW_DATABASE_URL`
   (writes `deploy/secrets/database.env` and `migrate.env` here: commit them). vps-infra set the memory
   budget to 128 MB, raised to 160 MB for the public catalog (measured at stage 1: idle ~62–68 MiB, peak ~76 MiB, cgroup peak 87 MiB). Merge, `terraform apply` (DNS `homebrew`), then the
   platform deploy (database, roles, the edge status pages).
3. **Deploy.** Set the repository variable `DEPLOY_ENABLED` to `true` (Settings → Secrets and variables → Actions →
   Variables); until then deploy.yml does nothing. Then press Deploy or push to main.
4. **id.voronin.app.** Once DNS answers, the client `homebrew-web` gets its back-channel logout URL
   `https://homebrew.voronin.app/api/v1/auth/backchannel-logout` (the «id.voronin.app owner»).
5. **Check.** `https://homebrew.voronin.app/healthz` → 200; sign in, create a spell, publish it, open its card and
   its PNG.

## Rules for main (only the owner merges)

Two rulesets in `.github/rulesets/`, the same model as dnd-sheet, voronin.app.id and vps-infra
(vps-infra docs/platform.md section 6):

| Ruleset | What it does |
| --- | --- |
| `main.json` | main changes only through a PR; required checks `checks` and `integration`; the branch up to date with main; conversations resolved; squash only, linear history; no force-push or deletion. Nobody bypasses it, the owner included |
| `main-merge.json` | blocks every update of main; the only bypass is the Repository admin role, and only through a PR. In a personal repository the owner is the only admin, so only the owner merges |

To apply them: Settings → Rules → Rulesets → New ruleset → Import a ruleset, once per file. Apply
`main.json` once CI has the `checks` and `integration` jobs.
