# Open5e import Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Open-licensed homebrew from Open5e (spells, magic items, feats in wave 1), translated into Ukrainian by
dnd-sheet's rules, published in the catalog by «Відкриті матеріали» with source, authors, system and license.

**Architecture:** authoring gains provenance (`entry_sources`) and an import path (system author, deterministic ids,
no quotas); an application command `homebrew.imports.open5e apply` creates/updates/publishes entries through the
authoring service with the app's event subscribers; offline tools fetch and map Open5e into English batches; agents
translate batches; a checker gates them; the command runs on the server in a one-off container.

**Tech Stack:** Python 3.12, FastAPI, psycopg 3, PostgreSQL 18, React SPA (brand kit), Open5e API v2.

**Spec:** `docs/superpowers/specs/2026-11-30-open5e-import-design.md` (approved 2026-11-30).

## Global Constraints

- Stage 1 and catalog constraints hold (Ukrainian «ви», problem+json codes, DDD contracts, no attribution, 160 MB).
- Sources: Open5e v2 documents with an open license, minus `srd-2014`, `srd-2024`, creature-only books (`tob`,
  `tob-2023`, `tob2`, `tob3`, `ccdx`, `a5e-mm`), `core`, `elderberry-inn-icons`. Wave 1 kinds: spells
  (`/v2/spells/`), magic items (`/v2/magicitems/`, filtered by `document.key` client-side), feats (`/v2/feats/`).
- System author: sub `system:open-materials`, display name «Відкриті матеріали»; imported entries are `public`,
  published; users cannot edit them (not the author) but can save them and add them to characters.
- Ids: `hb-` + first 10 chars of base32(sha256(`open5e:` + source_key)) lowercased; collision → append a counter to
  the hash input; stable across runs.
- Provenance per entry: `source_key`, `document_key`, `document_title`, `publisher`, `authors`, `game_system`
  (Open5e gamesystem key), `license` (`CC-BY-4.0` | `OGL-1.0a` | `ORC`), `url` (link to the original), shown on the
  card: «Джерело: <книга>, <видавець> · Автори: … · Ліцензія: … · Оригінал ↗» + «Переклад українською:
  homebrew.voronin.app (перекладено й адаптовано)»; a non-`5e-2014` system shows «Інша система: <назва>» (A5E) or
  «Правила 2024».
- Dual-licensed (CC-BY + OGL) → card says CC-BY-4.0; `/licenses` lists both. No verifiable Section 15 → the
  document is not imported.
- Duplicates: English name equal (normalised) to a dnd compendium entry of the same kind → skipped; same
  normalised name in several documents → imported once, original book preferred, `kp` last.
- Translation: rules and glossary pinned from dnd-sheet (commit d600d24) under `translation/`; homebrew's extra
  `avoid` list (Russianisms); names dnd already has → dnd's name; numbers/dice/markdown identical; apostrophe `’`.
- The import command never runs inside the app container; it runs in a one-off container of the deployed image on
  the `pg` network with the app role's database URL, wiring the app's event subscribers (catalog, cards).

## Review Focus

1. A re-run of `apply` with the same files changes nothing (no new versions, no duplicate entries); with an edited
   translation it publishes exactly one new version. → Task 2.
2. A batch with a missing entry, a changed number/dice, a Latin-letter leftover or a glossary-forbidden word is
   rejected by the checker with the entry key and reason. → Task 4.
3. An imported entry can't be edited, archived or have its sharing changed by any user; it can be saved and
   forked. → Task 1.
4. Provenance never leaks into analytics (GA templates unchanged) and the source link opens the original in a new
   tab without an entry id in GA's outbound click. → Task 5.
5. An Open5e record that the mapper can't map (unknown school, missing required field) ends up in the report,
   never imported half-empty. → Task 3.

---

### Task 1: Provenance, system author and the import path in authoring

**Files:** Create `src/homebrew/db/migrations/0005_entry_sources.sql`, `tests/authoring/test_import_path.py`.
Modify `authoring/domain/entry.py` (`EntrySource`), `authoring/domain/ports.py`, `authoring/infrastructure/postgres_entries.py`
(+ fake), `authoring/application/service.py`, `authoring/api/router.py` + schemas (entry/card `source`),
identity name fallback for `system:open-materials`.

**Interfaces — produces:** `EntrySource` (fields per Global Constraints); `AuthoringService.import_entry(source:
EntrySource, category: str, draft: Draft, *, now) -> ImportResult` (`created` | `updated` | `unchanged`, entry id,
version n) — deterministic id, system author, no quotas, save draft, publish if the built hash changed, visibility
public, upsert provenance, events as usual; `AuthoringService.source_of(entry_id) -> EntrySource | None`; entry and
card API responses gain `source: {document_title, publisher, authors, game_system, license, url} | null`.

- [ ] Tests: `test_import_creates_public_published_entry_with_source`; `test_import_same_draft_is_unchanged` (no new
  version); `test_import_changed_draft_publishes_v2`; `test_import_ignores_quotas` (60 imports in a day);
  `test_users_cannot_edit_archive_or_share_imported_entries` (403); `test_imported_entry_can_be_saved_and_forked`;
  `test_deterministic_id_and_collision_counter`; API `source` present for imported, `null` for user entries.
- [ ] Migration 0005: `entry_sources` (entry_id PK FK, source_key UNIQUE, the provenance columns, imported_at), lock
  timeout, app-role grants. Integration test applies it on a live 0004 DB.
- [ ] Implement; `uv run pytest -q`, `lint-imports`, integration; commit «Open materials: provenance and the import
  path».

### Task 2: The import command

**Files:** Create `src/homebrew/imports/{__init__,__main__,open5e}.py`, `tests/imports/test_open5e_apply.py`,
`tests/integration/test_import_command.py`. Modify `pyproject.toml` (import-linter: `homebrew.imports` may use
authoring/catalog/cards application + infrastructure wiring only via `homebrew.main` deps builder), README (runbook).

**Interfaces — consumes:** Task 1's `import_entry`. **Produces:** `python -m homebrew.imports.open5e apply FILE...`
reading batch files of the format `{"records": [{"source_key", "kind", "draft", "source": {...}}]}` (Ukrainian
drafts), printing per-file and total `created/updated/unchanged/rejected`, exit code non-zero on any rejection;
`--dry-run` validates only. Builds the same deps and event subscribers as the app (`homebrew.main` builder), so
catalog rows and cards are produced.

- [ ] Tests: apply twice → second run all `unchanged`; a record failing the contract → `rejected` with its key, the
  rest applied; dry-run writes nothing; catalog rows exist after apply (integration, Postgres); card PNGs rendered.
- [ ] README runbook: how to run it on the server in a one-off container (`docker run --rm --network pg --env-file
  /opt/homebrew/database.env -v <batch dir>:/import:ro <image> python -m homebrew.imports.open5e apply /import/*.json`),
  with the image tag of the running app.
- [ ] Commit «Import command for open materials».

### Task 3: Fetch and map (tools, offline)

**Files:** Create `tools/open5e/{fetch.py,map.py,common.py,README.md}`, `tests/tools/test_open5e_map.py` with
recorded fixtures `tests/tools/fixtures/open5e/*.json`. `.gitignore`: `var/open5e/`.

**Interfaces — produces:** `fetch.py` → `var/open5e/raw/<kind>/<document>.json` + `documents.json` (title,
publisher, author, licenses, gamesystem, permalink); `map.py` → `content/open5e/<kind>/<document>-NNN.en.json`
(40 records per file, records as in Task 2 but English), plus `content/open5e/report.md` (counts per document/kind,
skipped duplicates with reason, unmappable records with reason).

- [ ] Tests (fixtures): spell mapping (level, school, casting time, range, components incl. material, duration,
  concentration, ritual, classes `srd_wizard` → `wizard`, unknown class dropped, higher levels text); magic item
  mapping (type, rarity, attunement, armor/weapon stats onto flat fields); feat mapping (prerequisite, text);
  dedupe against a fixture of dnd compendium names; cross-document dedupe prefers the original book; unmappable →
  report; stable ordering → stable file contents.
- [ ] Commit «Open5e fetch and map tools».

### Task 4: Translation kit

**Files:** Create `translation/` (pinned copies from dnd-sheet d600d24: `translation-rules.md`,
`glossary.uk.yml`, `names/spells.json` and the other name layers needed, `SOURCE` with the commit), 
`translation/avoid-homebrew.yml` (Russianisms: «ячейка», «урон», «уровень», «заклинание», «персонаж уровня»…),
`translation/BRIEF.md` (for translator agents: rules, glossary use, output format = same JSON with Ukrainian
draft text fields and `name_uk`, keep `name_en`, keep numbers/dice/markdown, examples), `tools/open5e/check.py`,
`tests/tools/test_check.py`; `translation/licenses/<document>.md` (OGL Section 15 verbatim per OGL document,
CC-BY attribution lines) for every included document — a document without a verifiable Section 15 is removed from
the include list in `common.py`.

**Interfaces — produces:** `check.py FILE.uk.json [--en FILE.en.json]` → exit 0 or a list of `key: reason`
(missing record/field, number/dice mismatch, Latin word not in allow-list, glossary/homebrew `avoid` hit,
apostrophe, empty text, length ratio outside 0.6–1.8).

- [ ] Tests for each checker rule; a test that the pinned files equal dnd-sheet's at `SOURCE` commit (skip if the
  sibling repo is absent).
- [ ] Commit «Translation kit: dnd's rules and glossary, checker, brief, licenses».

### Task 5: Card source block, system marker, /licenses

**Files:** Modify `frontend/src/features/card/CardPage.tsx` (+ test), catalog result card (`features/catalog`),
`frontend/src/app` footer (link «Ліцензії»), `src/homebrew/web/spa.py` (route head for `/licenses`), create
`frontend/src/features/licenses/LicensesPage.tsx` (+ test) rendering `/api/v1/licenses` (served from
`translation/licenses/*.md` by a small endpoint) and the full OGL 1.0a text.

- [ ] Tests: imported card shows the source block with all fields and «Інша система…» when not 5e-2014; user
  entries show none; the original link has `rel="noopener noreferrer" target="_blank"` and no entry id in its
  href's query; catalog result shows the system marker; `/licenses` lists every included document with its
  notice; analytics template for `/licenses` is `/licenses` «Ліцензії».
- [ ] Commit «Source, system and licenses on the site».

### Task 6: Wave 1 data — fetch, map, translate, check, apply (controller-run)

Not an implementer task: the controller runs it after Tasks 1–5 are merged and deployed.
- [ ] Run fetch + map; review `report.md`; commit the English batches.
- [ ] Translate batches with translator agents (sonnet, up to 8 in parallel, one batch each, `translation/BRIEF.md`);
  run `check.py` on each; failures go back to the same agent; the controller reads a sample of each batch.
- [ ] Commit translated batches in PRs of ~20 batches; after each merge, apply on the server (one-off container),
  check counts, open a few cards and the catalog.
- [ ] Ledger: counts per kind/document imported, skipped, rejected.
