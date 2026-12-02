# Catalog facets (§5.1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:subagent-driven-development. Steps use checkbox syntax.

**Goal:** every catalog filter §5.1 of `docs/superpowers/specs/2026-12-02-granted-effects-analysis.md` lists that the
catalog lacks today — 18, per the inventory in `.superpowers/sdd/parked-report.md` (C) — works in the API and the
catalog page. Owner: «All 18» (2026-12-02).

**Architecture:** a catalog row's `facets` (jsonb) already holds per-category keys picked in SQL
(`authoring/infrastructure/postgres_entries.py` `PUBLIC`: written by every reconcile batch, no revision bump) and
effect facets computed on a full read (`catalog/domain/effect_facets.py`, bump `catalog.READ_REVISION`). A filter is
a `CatalogQuery` field → `facets()` (`@>`), allowed per kind by `effect_facets.FILTERS`, checked by the router's
`effect_filters`, shown by `frontend/src/features/catalog/{CatalogPage,EffectFilters}.tsx`, kept in the URL by
`paramsOf`. Follow that path for every new filter; the in-memory store must match Postgres.

**Spec:** §5.1–5.4 of the granted-effects analysis (owner-approved). Inventory: `.superpowers/sdd/parked-report.md`.

## Global Constraints

- No Co-Authored-By / «Generated with Claude Code» / "Claude" in commits; Ukrainian «ви» UI; 17 import-linter
  contracts; 160 MB app — no per-request full scans beyond what the catalog search already does.
- A filter value outside the known set → 422 `invalid` (as today), never an empty search that can't match.
- Labels in Ukrainian from dnd's pinned labels where they exist (`dnd_reference.json` labels: skills, abilities, …).
- Checks: `uv run pytest -q`, `uv run ruff check`, `uv run ruff format --check`, `uv run lint-imports`,
  `npm --prefix frontend run test|typecheck|lint`. Postgres integration tests run in CI.

## Decisions (controller rulings, owner may override)

- **D1 system:** values `5e-2014`, `a5e`, `5e-2024`. A user's entry (no `game_system`) counts as `5e-2014` — homebrew's
  editor writes dnd's 2014-rules format. Filter on the row column, not facets, if simpler.
- **D2 source:** `open` (Open5e / `system:open-materials` author) or `players` (everyone else).
- **D3 author:** filter by an opaque public handle, never the raw `sub`: `handle = "a" + base32(sha256("homebrew-author:" +
  sub))[:10].lower()`, computed server-side; the catalog item carries `author_handle` only when `show_author`; the
  author's name in a row links to `/catalog?author=<handle>`. Only entries with `show_author` match. An unknown handle
  → 200 with no results (not 422: handles are not enumerable).
- **D4 casting time:** facet `cast` ∈ `action`, `bonus`, `reaction`, `longer` (minutes/hours), `other`, from the
  Ukrainian `casting_time` text by prefix: «1 дія» → action, «1 бонусна дія» → bonus, «1 реакція» → reaction, a number +
  «хвилин/хвилина/година/годин» → longer, else other. Measure Open5e coverage in a test (every committed spell gets a
  non-`other` value or is listed).
- **D5 background skills:** facet `skills` (list): fixed `skill_proficiencies` ∪ every skill named in a skill
  `choose.from` list of the record's effects. Filter `skill=<key>` matches either. dnd's 18 + culture, engineering.
- **D6 feat ability:** facet `abilities` (list): `ability` grants' `ability`, and their `choose.from` (`"any"` → all six).
- **D7 species:** `size` (dnd sizes), `speed` (exact walking speed: select of values present), `darkvision` (yes/no:
  `mechanics.darkvision > 0` or a `sense` darkvision grant), `subrace` (base / sub from `subrace_of`). Weak data is fine:
  a record without the value simply doesn't match a set filter.
- **D8 effect words:** a small table (Ukrainian phrases → filter) in the frontend: when the search text equals or
  contains a known phrase («темний зір», «політ», «опір вогню», «швидкість», «заряди», «налаштування»…), the page shows a
  chip «Шукати як фільтр: …» that applies the filter (and clears the phrase). No backend change.
- **Item line:** «рідкість · тип · база» (`catalog/api/lines.py`).

## Tasks

### Task 1: backend — cheap facets
Spell `school`, `classes` (list), `ritual`, `concentration`; item `type`; subclass `class`; species `subrace`,
`size`, `speed`; feat `prerequisite` (bool: has one); optionalfeature `feature_type`; `source` (D2); `system` (D1);
item line. SQL picks in `PUBLIC` + `CatalogQuery` fields + `FILTERS` per kind + router validation + in-memory store.
Tests: each filter matches the right rows in both stores; 422 for unknown values / wrong kind; counts on a seeded
catalog. Commit.

### Task 2: backend — derived facets
`cast` (D4), background `skills` (D5), feat `abilities` (D6), species `darkvision` (D7) in `effect_facets` (or SQL
where the data is plain), `READ_REVISION` bump; filters as Task 1. Tests incl. the D4 coverage measurement over
`content/open5e/spell/*.uk.json`. Commit.

### Task 3: author handle (D3)
Handle function (domain, pure), `author` filter, `author_handle` on catalog items with `show_author`, never for hidden
authors; tests that a hidden author's entries never match and that the raw sub never appears in any response. Commit.

### Task 4: frontend
All new filters in `CatalogPage`/`EffectFilters` per kind (selects/toggles with Ukrainian labels), URL round-trip in
`paramsOf`, author name links to `?author=`, item line, D8 phrase chips. Tests per filter. Check in a browser (desktop +
375 px). Commit.

### Task 5 (controller): whole-branch review, PR, merge, deploy; trigger the catalog re-read (READ_REVISION bump is
picked up by the next reconcile — run an import dry-run/apply or the reconcile path the app uses) and verify a few
filters on prod.
