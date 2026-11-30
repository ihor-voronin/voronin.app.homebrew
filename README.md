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

Nothing runs yet. Stage 1 (MVP) plan: [docs/superpowers/plans/2026-11-30-stage-1-mvp.md](docs/superpowers/plans/2026-11-30-stage-1-mvp.md).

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
JSON-LD, the Umami script when `HOMEBREW_UMAMI_WEBSITE_ID` is set) into `index.html`; errors outside `/api` are the
brand's status pages (`src/homebrew/web/status_pages/`, copied from the brand at the pinned commit).

The schema is plain SQL in `src/homebrew/db/migrations/` (forward only, checksummed). Apply it as the
schema owner role with `python -m homebrew.db migrate` (`--url` or `HOMEBREW_DATABASE_URL`);
`python -m homebrew.db pending` lists what is missing. The app role has no DDL rights, so the app
never migrates. `tests/integration/fixtures/` are copies of vps-infra's `postgresql.conf` and
`create-project.sql`: keep them in step.

## How it fits together

| Who | What it does for homebrew |
| --- | --- |
| id.voronin.app | sign-in; homebrew keeps its own session (`homebrew_session`) and knows people by the id `sub` |
| dnd.voronin.app | reads a player's library server to server (`GET /api/v1/library`, an Ed25519 JWT signed by dnd-sheet, 60 s) and keeps snapshots of the versions a character took |
| homebrew | entries, versions, library, cards (screen, PNG, A4 print); never reads or writes characters |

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
| `prod.env` | the app's settings: `HOMEBREW_ID_CLIENT_ID` (id.voronin.app client), `HOMEBREW_LOGIN_KEY` (signs the sign-in flow cookie: hex of 32+ random bytes, `python -c "import secrets; print(secrets.token_hex(32))"`), other keys | stage 1 |

## Rules for main (only the owner merges)

Two rulesets in `.github/rulesets/`, the same model as dnd-sheet, voronin.app.id and vps-infra
(vps-infra docs/platform.md section 6):

| Ruleset | What it does |
| --- | --- |
| `main.json` | main changes only through a PR; required checks `checks` and `integration`; the branch up to date with main; conversations resolved; squash only, linear history; no force-push or deletion. Nobody bypasses it, the owner included |
| `main-merge.json` | blocks every update of main; the only bypass is the Repository admin role, and only through a PR. In a personal repository the owner is the only admin, so only the owner merges |

To apply them: Settings → Rules → Rulesets → New ruleset → Import a ruleset, once per file. Apply
`main.json` once CI has the `checks` and `integration` jobs.
