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

**Rollback after imports**: once open materials are imported, roll forward instead too. A release before the credit
line draws cards without it, and those stored PNGs are still served after rolling forward (a stored card is dropped
only on an event). If you did roll back, after rolling forward drop the stored cards of the open materials and of
their forks, as the owner role:
`UPDATE entry_versions SET card_png = NULL WHERE entry_id IN (WITH RECURSIVE t(id) AS (SELECT entry_id FROM
entry_sources UNION SELECT e.id FROM entries e JOIN t ON e.forked_from = t.id) SELECT id FROM t);` They are drawn
again, with the credit, on the next request.

**Cards after a change of their lines**: a stored PNG is drawn once and dropped only on an event, so a release that
changes what a card says drops the stored cards it changes in a migration (0010: the species' and backgrounds', for
«Мови»; 0011: those whose text has `**`, `__` or a table row, for bold runs and tables). A card the previous release
draws between that migration and the new release's start, or after a rollback below that release, keeps the old
lines; drop them again as the owner role, e.g. for 0010:
`UPDATE entry_versions v SET card_png = NULL FROM entries e WHERE e.id = v.entry_id AND e.category IN ('species',
'background') AND v.card_png IS NOT NULL;` and for 0011: `UPDATE entry_versions SET card_png = NULL WHERE card_png IS
NOT NULL AND (strpos(compendium ->> 'text_uk', '**') > 0 OR strpos(compendium ->> 'text_uk', '__') > 0 OR
compendium ->> 'text_uk' ~ '(^|\n)[ \t]*\|');` They are drawn again on the next request.

**Runbook**: Sentry reports a failed catalog refresh → the row was dropped (fail closed); the next event or a restart
(the startup reconcile) repairs it. A failed recount after a library save («catalog row of … was not recounted»)
leaves that row's «додали N» stale until the next save of it or a restart. The first start after migrations 0007 and
0008 reads every public entry whole once (its description and its effect facets: what it gives, tags, an item's
attunement, charges, bonus and base), one entry at a time, in the background reconcile (a few seconds of CPU for
~2 000 entries; a failing entry is reported and skipped, the next start tries it again); later starts read only rows
a batch moved to a new version, or every row again after `READ_REVISION` (`catalog/domain/catalog.py`) is raised, which
a change of `effect_facets` needs. Until a row is read, the effect filters do not find it and it shows no chips. Until
that reconcile's recount (seconds after the first start with 0007), every «додали N» is 0, so «Найчастіше додають» is
newest first.
Migration 0009 adds the table `catalog_author_handles` (each author's random public handle, `?author=`); it starts
empty and the startup reconcile's batches fill it, so for those seconds no result carries `author_handle`.
`READ_REVISION` is 3 since the catalog facets (a background's skills, a feat's abilities, a species' darkvision): the
first start after that release reads every row whole again, and until it ends (the log line `catalog reconciled: N
public entries in … s`) the `skill`, `ability` and `darkvision` filters find only the rows read so far.

**Catalog filters** (`GET /api/v1/catalog`, the page keeps them in its URL): `q`, `in_text`, `sort` (`new`, `name`,
`popular`), `page` and `kind`; for any kind and without one `source` (`open`, `players`), `system` (`5e-2014`, `a5e`,
`5e-2024`) and `author` (a handle); the effect filters `effect`, `coverage`, `tag`, `spell` per kind as
`catalog/domain/effect_facets.FILTERS` allows; spell `level`, `school`, `class`, `ritual`, `concentration`, `cast`;
item `rarity`, `type`, `attunement`, `charges`, `magic_bonus`, `base`; subclass `class`; species `subrace`, `size`,
`speed`, `darkvision`; feat `prerequisite`, `ability`; optional feature `feature_type`; background `skill`. Yes/no is
`1`/`0`; a value or filter the kind does not take is 422 `invalid` (`kind_facets.filters_of`).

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

### Open materials: the import command (owner runbook)

Translated open-licensed entries (Open5e documents under CC-BY-4.0, OGL 1.0a or ORC; `docs/superpowers/specs/2026-11-30-open5e-import-design.md`)
go on the site through `python -m homebrew.imports.open5e apply`. It never runs inside the app container: it runs in
a one-off container of the **image the app is running**, on the `pg` network, as the app role (`database.env`), with
the app's settings (`.env`). It uses the app's own services and event subscribers (`homebrew.main.wire`), so the
catalog rows are written as a publish in the app writes them. PNG cards are not drawn by the import: the card route
draws a missing card on its first request and stores it.

The batch directory you mount must be readable by the image's user (uid 10001): `chmod 755` the directory and `chmod 644` the files, or the command sees no batch files (exit 2).

For each record it does the following:

- Creates or updates the entry by its `source_key`. The id is deterministic, the author is «Відкриті матеріали»,
  the entry is public, and no quota applies.
- Publishes a new version only when the translation changed.
- Stores the provenance. A changed provenance drops the entry's stored cards, so their credit line is redrawn. The
  provenance also goes to dnd-sheet: in `GET /api/v1/library`, an open material has `source` and a fork of one has
  `based_on` (the same object as on the entry page). Other entries are unchanged, and so is their ETag.

A re-run with the same files changes nothing.

**Wave 2 (species, subspecies, subclasses)** goes through the same steps and the same one-off container command,
in **one run with all the wave's files**: copy every translated batch of the wave (`species/`, `subclass/`, and
`class/` if there is one) into one `<wave>` directory and apply `/import`. The command applies the records of all its
files parents first: every other kind, then classes, then base species, then subspecies and subclasses. A subspecies
names its parent species by `parent_key` (its Open5e key), and the command turns that into the parent's entry, so
the parent must be in the same run or imported before. A subclass's wave-1 spells (`{"open5e": <key>}`) must be
imported already (wave 1) or be in the same run.

- A subspecies is built on its parent's latest version. A run that changes a parent gives its subspecies a new
  version in the same run. A re-run with the same files is all `unchanged`, subspecies included.
- Rejected, with the key and the reason: a parent or spell that is neither on the site nor accepted earlier in the
  run (`parent_key: запису … немає ні на сайті, ні серед прийнятих записів цього запуску`); a name a player already
  sees for another species or subclass (`name_uk: Назва «…» уже є …`); a homebrew parent that is not public; a draft
  the builder or the contract refuses. When a parent is rejected, its subspecies is rejected too only if that
  parent was never imported before; if an earlier run imported it, the subspecies is built on that imported
  version. Fix the parent and apply the same files again.
- The dry run checks each record against what the run's earlier records would write (their parents, names and
  spells), so it reports what the run will do.

**Effects** (what an entry grants on the sheet: `data.effects`, `data.item_base`, `data.magic_bonus`, a feature's
`effects`) come from an overlay next to a batch: `<doc>-NNN.effects.json` beside `<doc>-NNN.uk.json`
(`tools.effects.parse` writes it from the English batch and never writes over one already there without `--force`,
agents complete it, `uv run python -m tools.effects.check <dir>` must print no problem, warnings allowed;
`src/homebrew/imports/effects.py` has the format). The command merges each overlay record into the Ukrainian record of
the same `source_key` before anything else:

- A feature is matched by its `index` (its position in the record's `features`) and its level, not by its name: the
  overlay's name is the English one, and the checker has matched it against the English batch.
- A wave-1 spell in an effect (`{"open5e": <key>}`) must be imported already or accepted earlier in the run, as a
  subclass's spells.
- Rejected, with the key: an overlay record whose `source_key` is not in its batch (`оверлей ефектів: запису з таким
  source_key немає в пакеті`), a key twice in the overlay, a feature the draft does not have at that index and level,
  a value the translation already has differently, an unknown field, and effects the builder or the contract refuses.
  A record with an overlay that does not fit is never imported without its effects. An overlay file that is not JSON
  or not `{"records": [...]}` leaves its whole batch file unapplied (`not applied, its effects overlay …`).
- A record with only `coverage` and `notes` merges nothing. Merging is deterministic: a re-run with the same files is
  all `unchanged`, and only a record whose overlay changed gets a new version. The dry run merges the same way.
- Before the `total:` line the report says `effects overlays: F files, R records merged` (the overlay files read, the
  accepted records with something of their overlay merged). `0 files` means the overlays were not copied.
- Items and feats apply before spells of a later file, so on an **empty database** a one-directory run (`/import`
  with `feat/`, `item/`, `spell/`) rejects the items and feats naming a wave-1 spell: apply the spell batches first
  (or apply the same directory twice).

1. **Batch files to the server**, readable by the image's user (uid 10001). Only translated batches that pass
   `tools.open5e.check` (`*.uk.json`; the command takes nothing else, but copy only those), each with its effects
   overlay (`*.effects.json`, when it has one) that passes `tools.effects.check`:
   `scp -r <batch dir> <server>:/tmp/<wave>`, then on the server (a fresh directory each time: `mv` into a directory
   left by an earlier run would nest the new copy inside the old one, and both would be read)
   `sudo rm -rf /opt/homebrew/import/<wave> && sudo mkdir -p /opt/homebrew/import && sudo mv /tmp/<wave> /opt/homebrew/import/ && sudo chmod -R a+rX /opt/homebrew/import`.
2. **The running image**: `IMAGE=$(docker inspect -f '{{.Image}}' homebrew-app)`, the image id of the running
   container. A tag such as `homebrew:local` may already point at a newer build. The import must match the code
   that serves the site: the same contract, build key and card renderer.
3. **Check first** (writes nothing, takes no lock; reports what would be created, updated or unchanged and every
   rejected record):

   ```
   docker run --rm --no-healthcheck --network pg --memory 256m --memory-swap 256m \
     --env-file /opt/homebrew/.env --env-file /opt/homebrew/database.env \
     -v /opt/homebrew/import/<wave>:/import:ro "$IMAGE" \
     python -m homebrew.imports.open5e apply --dry-run /import
   ```

4. **Apply**: the same command without `--dry-run`. After the records, the catalog is reconciled once (as the app
   does at every start; `catalog reconciled: N rows`), so a row its subscriber had to drop is back.
5. **Read the report.** It has one line per file: `created N, updated N, unchanged N, rejected N`. Under each file
   is every `rejected <source_key>: <reason>`, then a `total:` line.
   - Exit codes: `0` when all is applied, `1` when anything was rejected (the rest of its file is still applied), `2`
     for a usage error (a named file that is not a `*.uk.json` translation batch, or one under `_excluded/`), `3`
     when another import is running, `4` when the run was aborted.
   - A record whose document has no license text in the image (`<document_key>.md` with its license's heading, and
     `OGL-1.0a.md` for an OGL record) is rejected: «немає тексту ліцензії …». An image without `OGL-1.0a.md` imports
     nothing (exit 4).
   - An abort prints `aborted: <error>` on stderr after the tallies so far (a file the run never read says
     `not reached`; one it stopped inside adds `N records not reached`). A failure outside a record is an abort:
     the database or the catalog reconcile failing, missing settings. What was printed is done. Fix the cause and
     apply the same files again.
   - `updated` includes a provenance-only change (no new version then; the entry's cards are redrawn).
   - Fix the rejected records and apply the same files again: what is already there reports `unchanged`.
6. **Clean up**: `sudo rm -r /opt/homebrew/import/<wave>`.

**Takedown** (a publisher asks for a book or some records to be removed, for example a Product Identity name):
`python -m homebrew.imports.open5e withdraw`, in the same one-off container as `apply` (the batch mount is not
needed):

```
docker run --rm --no-healthcheck --network pg --memory 256m --memory-swap 256m \
  --env-file /opt/homebrew/.env --env-file /opt/homebrew/database.env "$IMAGE" \
  python -m homebrew.imports.open5e withdraw --dry-run --document <document key>
```

Then run the same command without `--dry-run`. Records can be named instead of a document: `withdraw <source_key>...`.
Each entry is archived with its events: its catalog row and stored cards go, its page answers 410, and the sitemap
drops it. The output is one line per key (`withdrawn`, `unchanged` for already withdrawn, `unknown` for never
imported, exit 1), then a `total:` line and the catalog reconcile. A later `apply` of the same records is rejected
(«в архіві»), so a withdrawal sticks; take the records out of the batches as well. The provenance stays, so the forks
users made keep their credit. Withdraw a parent species together with its subspecies (`--document` does that): a
subspecies left on the site names a parent dnd-sheet can no longer fetch. A later `apply` of a subspecies whose parent
was withdrawn is rejected (the parent is unavailable, exit 1).

What `withdraw` leaves: a version's URLs are immutable (`/api/v1/entries/<id>/versions/<n>` and its `card.png`, the
card drawn again on request). They still answer, as for any deleted entry, so a character that took the entry keeps
working. dnd-sheet's characters keep their own saved snapshots, which homebrew cannot reach. Ask the dnd-sheet owner
if those must go too. A full purge of the versions is a manual step on the database, as the owner role (`migrate.env`),
after the `withdraw`:

```
BEGIN;
DELETE FROM library_saves WHERE entry_id IN (SELECT entry_id FROM entry_sources WHERE document_key = '<key>');
UPDATE entry_versions SET compendium = '{}', mechanics = NULL, card_png = NULL
  WHERE entry_id IN (SELECT entry_id FROM entry_sources WHERE document_key = '<key>');
COMMIT;
```

The rows stay, because forks, the provenance and the version numbers point at them. Their content is emptied, so a
version URL answers an empty record. Forks are the users' own entries: they keep their text and their credit. A fork
of a withdrawn book is the user's to delete, or a separate ruling.

Notes:

- **Paths.** Give the directory (`/import`; its `*.uk.json` are read recursively, in name order), `*.uk.json` files,
  or a *quoted* pattern (`'/import/*.uk.json'`). Whatever the form, only `*.uk.json` outside `_excluded/` is ever
  taken: a pattern's other matches are skipped, and a named `*.en.json` is a usage error. An unquoted pattern is
  expanded by the server's shell, which cannot see the container's `/import`, so it reaches the command unexpanded;
  the command expands patterns itself.
- **One run at a time.** A writing run holds a PostgreSQL advisory lock (the bytes of `hbimport`) for its whole
  length. A second run exits at once with code 3 («another import is running»). The lock ends with the run's
  connection, so a killed run never leaves it behind.
- **Batch format.** `{"records": [{"source_key", "kind", "draft", "source"}]}`:
  - `kind`: the category as the editor names it (`spell`, `item`, `feat`, …).
  - `draft`: the editor's draft JSON, in Ukrainian.
  - `source`: `document_key`, `document_title`, `publisher`, `authors`, `game_system`, `license` (`CC-BY-4.0` |
    `OGL-1.0a` | `ORC`), `url` (http(s)).
  - A `source_key` that appears twice in one run is rejected the second time.
  - A record or `source` with any other key is rejected, so a misspelt field is never dropped silently. A UTF-8
    BOM is fine.
  - Any refusal of the authoring domain (contract, size, archived entry, …) rejects only its record.
- **Rights.** The app role's DML is enough: `entries`, `entry_versions`, `entry_sources`, `catalog_entries`,
  `catalog_author_handles`. The system
  author's `users` row comes from migration 0005, so the release that adds the command must be deployed (migrated)
  first.
- **Connections.** The app role may hold 10 connections (vps-infra's `create-project.sql`). The app's pool takes up to
  5, and the command takes up to 3: a pool of 2 and the lock's own connection.
- **Storage.** The import stores no PNG card. A card is drawn and stored in `entry_versions.card_png` when someone
  opens it, about 140 KiB each (measured 2026-12-01 on cards with ~2 KB of text). So the database grows only by what
  people view: at most ~270 MB if all of wave 1 (~1 900 records) were opened, plus the records themselves (a few KB
  each). A new version or a changed provenance drops the stored cards, which are drawn again on request.
- **Memory.** Measured 2026-11-30 on the runtime image: a 40-record file (spells, magic items, feats with ~2 KB of
  text each) peaks at 77 MiB (cgroup `memory.peak`, page cache included), with the Ukrainian analyzer and, then, 40
  PNG cards drawn; the import draws none now. `--memory 256m` leaves room for longer texts; the app's own 160 MB is
  not touched (`tests/integration/test_image.py::test_import_command_in_a_one_off_container`).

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
