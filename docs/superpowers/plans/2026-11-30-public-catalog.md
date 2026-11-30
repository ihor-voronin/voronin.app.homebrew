# Public catalog Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A public, searchable catalog of «Публічний» homebrew entries at `/catalog`, anonymous page 1, sign-in for
more, saving to the library, indexable.

**Architecture:** A new visibility level `public` in authoring; a new bounded context `homebrew.catalog` with its
own read table `catalog_entries`, kept up to date by domain-event subscribers that re-read one entry through
authoring's application service; search in PostgreSQL over Ukrainian lemmas computed in the app (pymorphy3) plus
`pg_trgm`; a `/api/v1/catalog` route; a `/catalog` SPA page; SEO head and sitemap for public cards.

**Tech Stack:** Python 3.12, FastAPI, psycopg 3, PostgreSQL 18.7 (`pg_trgm`, `simple` tsvector), pymorphy3 + pymorphy3-dicts-uk (Ukrainian lemmas in the app),
import-linter; React 18 + TypeScript + react-query on the voronin.app.brand kit (pin 701ef46); Playwright suite
(homebrew-e2e, moved into the repo here).

**Spec:** `docs/superpowers/specs/2026-11-30-public-catalog-design.md` (approved 2026-11-30).

## Global Constraints

- Everything in stage 1's Global Constraints still holds (Ukrainian UI addressing «ви», problem+json with
  Ukrainian title/detail and a machine `code`, DDD import contracts, no attribution in commits, brand `vo-*` only).
- Production `mem_limit: 160m` (raised from 128m by vps-infra on 2026-11-30 for the analyzer): no catalog path loads drafts or version bodies; one query per catalog page
  (+ one capped count); names and facets are extracted in SQL when rows are (re)built.
- Visibility values: `private`, `link`, `public`. Labels: «Приватний», «За посиланням», «Публічний (у каталозі)».
  PUBLIC grants everything LINK grants (card, PNG `public, max-age=3600`, save to library, dnd library).
- A catalog row exists iff the entry is `public`, `latest_version ≥ 1` and not archived; its content comes from
  the latest **published** version only.
- Page size 24; `page` 1..1000; `q` trimmed, ≤ 100 chars; catalog queries run with `SET LOCAL statement_timeout
  = '2s'`.
- Anonymous visitors: any `q`/filters, `page = 1` only; `page > 1` → 401, problem `code: sign_in_required`, title
  «Потрібно увійти», detail «Увійдіть, щоб переглянути всі записи каталогу.»; `total` and `pages` are returned.
- Text search: lemmas from pymorphy3 + pymorphy3-dicts-uk in the app (one analyzer per process), stored as a
  `simple`-config `tsvector` (`name_uk` lemmas weight A, `english` `name_en` weight B); queries lemmatized the same
  way. No text-search dictionary on the server. Apostrophes `ʼ` and `’` are normalised to ASCII `'` in both stored
  text and queries.
- GA4: page template `/catalog`, title «Каталог»; event `catalog_search` with at most `{kind}` — never the query
  text, filters other than kind, or ids.
- SEO: `/catalog` (no query) and public card pages `index`; link-only/private cards, `/catalog?…` `noindex`;
  `/sitemap.xml` lists the landing, `/catalog` and public cards (≤ 50 000 URLs per file, sitemap index above).
- App memory: measure RSS with the analyzer loaded; above ~105 MiB peak of 128 MB, ask vps-infra for more.

## Review Focus

1. Visibility flips (public → link → private → public, archive, re-publish) and repeated/out-of-order events
   must never leave a non-public entry in the catalog, the API or the sitemap. → Task 2 handler tests, Task 3
   integration test.
2. Ukrainian apostrophes and case: «вʼязень», «в'язень», «В’язень» must all find the same entry. → Task 3.
3. Query text with SQL wildcard characters (`%`, `_`, `\`) or only spaces must not match everything or error. →
   Task 3 (escaped ILIKE) and Task 4 (blank `q` = no query).
4. `page` values `0`, `-1`, `abc`, `1001` → 422 problem; anonymous `page=2` → 401 `sign_in_required`; the SPA at
   `/catalog?page=2` anonymous shows the sign-in prompt, not an error. → Task 4, Task 6.
5. An author who hides their name, renames, or whose account is merged: the catalog shows the current name or
   none, never a stale one. → Task 2 (merge), Task 4 (names joined at query time, `show_author`).

---

### Task 1: Visibility «public» and SharingChanged

**Files:**
- Create: `src/homebrew/db/migrations/0003_visibility_public.sql`
- Modify: `src/homebrew/authoring/domain/entry.py` (`Visibility.PUBLIC`, property `shared`),
  `src/homebrew/shared/events.py` (`SharingChanged` replaces `VisibilityChanged`),
  `src/homebrew/authoring/application/service.py` (`set_sharing` publishes `SharingChanged`; `is_link` →
  `is_shared`; new `public_entries()`), `src/homebrew/authoring/api/schemas.py`, `src/homebrew/authoring/api/router.py:218`,
  `src/homebrew/authoring/api/errors.py:32`, `src/homebrew/cards/application/service.py:46`,
  `src/homebrew/cards/application/on_version_published.py`, `src/homebrew/library/infrastructure/authoring_catalog.py:41`,
  `src/homebrew/authoring/infrastructure/postgres_entries.py` (listing query)
- Test: `tests/authoring/test_visibility_public.py`, `tests/integration/test_migrations.py` (0003)

**Interfaces:**
- Produces: `Visibility.PUBLIC = "public"`; `Visibility.shared: bool` (True for LINK and PUBLIC);
  `SharingChanged(entry_id: str, visibility: str, show_author: bool)`;
  `AuthoringService.public_entries() -> list[PublicEntry]` and `AuthoringService.public_entry(entry_id: str) ->
  PublicEntry | None` where `PublicEntry` (authoring domain, frozen dataclass) = `id, author_sub, category,
  show_author, latest_version, published_at: datetime, name_uk: str, name_en: str | None, facets: dict[str, str |
  int]` built from the latest version by one SQL query (`compendium->>'name_uk'`, `->>'name_en'`, `data->>'level'`,
  `data->>'school'`, `data->>'rarity'`, `data->>'type'` — only the keys the category has), returning `None`/omitting
  entries that are not public, unpublished or archived.

- [ ] **Step 1: Failing tests** — `test_public_is_shared_everywhere`: a published PUBLIC entry: anonymous card 200,
  PNG `cache-control == "public, max-age=3600"`, another account can save it (library `available`), dnd library
  lists it for its saver, `is_shared` True; `test_set_sharing_publishes_sharing_changed` (event carries
  `show_author`); `test_public_entries_only_public_published_unarchived` (fake store: private, link, public
  unpublished, public archived, public published → only the last); API `PUT …/sharing` accepts `"public"`, rejects
  `"everyone"` with 422.
- [ ] **Step 2:** run them, expect FAIL (`Visibility` has no `PUBLIC`).
- [ ] **Step 3:** implement; migration 0003: `ALTER TABLE entries DROP CONSTRAINT <name>, ADD CONSTRAINT
  entries_visibility_check CHECK (visibility IN ('private','link','public'))` (look up the constraint name 0001
  created). Replace every `is Visibility.LINK` "shared" test with `.shared` (grep must find none left outside
  `Visibility` itself).
- [ ] **Step 4:** `uv run pytest -q`, `uv run lint-imports`, integration migrations test — PASS.
- [ ] **Step 5:** commit «Visibility public: everything link allows, SharingChanged, public entries listing».

### Task 2: Catalog context — domain, application, handlers (in memory)

**Files:**
- Create: `src/homebrew/catalog/{__init__,domain/__init__,domain/catalog.py,domain/ports.py,application/__init__,application/service.py,infrastructure/__init__,infrastructure/authoring_source.py,infrastructure/memory.py}`
- Modify: `pyproject.toml` (import-linter: catalog in the domain contract, a `catalog: api -> application ->
  domain` layers contract, a «catalog: no other context's infrastructure or api» contract; other contexts must not
  import catalog), `src/homebrew/main.py` (wire subscribers)
- Test: `tests/catalog/test_catalog_service.py`

**Interfaces:**
- Consumes: Task 1's `PublicEntry`, `public_entry`, `public_entries`, `SharingChanged`, `VersionPublished`,
  `EntryArchived`, `AccountsMerged`.
- Produces: domain `CatalogEntry` (= the row: `entry_id, category, name_uk, name_en, facets, author_sub,
  show_author, latest_version, published_at`), `CatalogQuery(q: str | None, kind: str | None, level: int | None,
  rarity: str | None, page: int)`, `CatalogPage(items: list[CatalogEntry], page: int, pages: int, total: int)`;
  ports `CatalogStore` (`upsert(entry)`, `delete(entry_id)`, `reassign(from_sub, to_sub)`, `is_empty() -> bool`,
  `search(query: CatalogQuery, page_size: int) -> CatalogPage`, `sitemap(offset: int, limit: int) ->
  list[tuple[str, datetime]]`) and `PublicEntrySource` (`entry(entry_id) -> CatalogEntry | None`, `all() ->
  list[CatalogEntry]`); `CatalogService(store, source)` with `refresh(entry_id)`, `on_accounts_merged(event)`,
  `rebuild_if_empty() -> int`, `search(query: CatalogQuery, *, signed_in: bool) -> CatalogPage` raising
  `SignInRequired` (catalog domain error) for anonymous `page > 1`; `PAGE_SIZE = 24`, `MAX_PAGE = 1000`.

- [ ] **Step 1: Failing tests** — `test_refresh_upserts_public_published`, `test_refresh_deletes_when_link_private_or_archived`,
  `test_repeated_and_out_of_order_events_converge` (publish v2 then a stale SharingChanged(public) for an entry now
  private → no row), `test_merge_reassigns_author`, `test_anonymous_page_two_raises_sign_in_required`,
  `test_rebuild_if_empty_fills_once` (second call returns 0, no duplicates).
- [ ] **Step 2:** run, expect FAIL (module missing).
- [ ] **Step 3:** implement; every handler (`VersionPublished`, `SharingChanged`, `EntryArchived`) calls
  `refresh(event.entry_id)`, which re-reads through the source and upserts or deletes — never trusts event fields;
  `AuthoringCatalogSource` adapts `AuthoringService` (same pattern as `library/infrastructure/authoring_catalog.py`).
- [ ] **Step 4:** `uv run pytest -q`, `uv run lint-imports` (now 16 contracts kept) — PASS.
- [ ] **Step 5:** commit «Catalog context: read model fed by events, anonymous page rule».

### Task 3: Postgres catalog store, Ukrainian search, migration 0004

Changed 2026-11-30 (owner: lemmatize in the app, «варіант B»): no server dictionary; pymorphy3 in the app.

**Files:**
- Create: `src/homebrew/db/migrations/0004_catalog.sql`, `src/homebrew/catalog/infrastructure/postgres_catalog.py`,
  `src/homebrew/catalog/infrastructure/lemmas.py`, `tests/catalog/test_lemmas.py`
- Modify: `pyproject.toml` (`pymorphy3`, `pymorphy3-dicts-uk`), `src/homebrew/main.py` (Postgres store and the
  analyzer in production deps), `tests/integration/test_memory.py` (RSS with the analyzer loaded)
- Test: `tests/integration/test_postgres_catalog.py`

**Interfaces:**
- Consumes: Task 2's `CatalogStore` port and `CatalogQuery`/`CatalogPage`.
- Produces: `PostgresCatalogStore(pool, lemmas: Callable[[str], list[str]])` implementing the port;
  `lemmas(text: str) -> list[str]` in `lemmas.py`.

- [ ] **Step 1: Failing integration tests** — fixtures: public entries «Вогняна іскра» (spell, level 1, school
  evocation), «Крижаний вʼязень» (spell, level 3), «Плащ тіней» (item, rarity rare). Assertions:
  `search(q="іскри")`, `q="іскрою"`, `q="вогняною"` → «Вогняна іскра» first; `q="іскар"`, `q="вогнянна"` (typos)
  → found; `q="в'язень"`, `q="В’ЯЗЕНЬ"` → «Крижаний вʼязень»; `q="%"`, `q="_"`, `q="\\"` → no rows (not all);
  `kind="spell", level=3` → only «Крижаний вʼязень»; `kind="item", rarity="rare"` → «Плащ тіней»; no `q` → newest
  first; `total` correct; the migration runs as the owner role (incl. `CREATE EXTENSION IF NOT EXISTS pg_trgm`);
  the app role can upsert/delete; a query count of 2 per `search`. Unit `test_lemmas`: «іскри», «іскрою» ->
  «іскра»; «вогняною» -> «вогняний»; «в’язнями», «вʼязнями» -> «в'язень»; Latin «Fire Bolt» kept, lowercased; the
  memory test reports RSS with the analyzer loaded and stays under the 128 MiB limit.
- [ ] **Step 2:** run, expect FAIL.
- [ ] **Step 3:** migration 0004: `CREATE EXTENSION IF NOT EXISTS pg_trgm`; table `catalog_entries` (columns per
  Task 2's `CatalogEntry` + `search_text text` (lowercased, apostrophes normalised, `name_uk || ' ' ||
  coalesce(name_en,'')`) and `search_lemmas tsvector` written on upsert from the app's lemma string as
  `setweight(to_tsvector('simple', lemmas), 'A') || setweight(to_tsvector('english', name_en), 'B')`); GIN on
  `search_lemmas`, GIN `gin_trgm_ops` on `search_text`, btree
  `(category, published_at DESC)`; grants to the app role like 0001. Search SQL per the spec (lemma tsquery OR trigram
  OR escaped ILIKE; `ts_rank` desc, `word_similarity` desc, `published_at` desc), `SET LOCAL statement_timeout`.
- [ ] **Step 4:** integration suite PASS; report a sample `EXPLAIN` using the GIN indexes.
- [ ] **Step 5:** commit «Catalog in PostgreSQL: Ukrainian word forms and typos».

### Task 4: Catalog API and startup rebuild

**Files:**
- Create: `src/homebrew/catalog/api/{__init__,router,schemas}.py`
- Modify: `src/homebrew/main.py` (router, `rebuild_if_empty()` on startup, author names injected),
  `src/homebrew/web/problem.py` if codes are listed there
- Test: `tests/catalog/test_catalog_api.py`

**Interfaces:**
- Consumes: Task 2's `CatalogService`, identity's `AuthService.names(subs) -> dict[str, str]` (injected callable).
- Produces: `GET /api/v1/catalog?q=&kind=&level=&rarity=&page=` → `{items: [{id, kind, name_uk, name_en, line,
  author, version}], page, pages, total}`; `line` = the card header line (spell «Закляття, 1-й рівень, втілення»,
  item «Предмет, рідкісний», others the kind label — reuse the card's wording); `author` = name when `show_author`
  and known, else `null`; `Cache-Control: private, no-store`.

- [ ] **Step 1: Failing tests** — anonymous page 1 200 with `total`/`pages`; anonymous `page=2` → 401 `{code:
  "sign_in_required", title: "Потрібно увійти"}`; signed in `page=2` → 200; `page` `0`, `-1`, `abc`, `1001` → 422
  problem; `q` of 101 chars → 422; `q="   "` → same as no `q`; `kind="monster"` → 422; author hidden → `null`;
  renamed author (identity names changed) → new name without a catalog refresh.
- [ ] **Step 2:** run, expect FAIL.
- [ ] **Step 3:** implement; `SignInRequired` mapped in the catalog api's error handler to the problem above.
- [ ] **Step 4:** `uv run pytest -q`, `lint-imports` — PASS.
- [ ] **Step 5:** commit «Catalog API: anonymous first page, sign in for more».

### Task 5: SEO — head, robots, sitemap

**Files:**
- Modify: `src/homebrew/web/spa.py` (route `/catalog` head: title «Каталог homebrew для D&D 5e», description,
  `index` without query, `noindex, follow` + canonical `/catalog` with any query; public card pages `index`;
  sitemap from the catalog store via an injected callable `sitemap_urls(offset, limit)`), `src/homebrew/main.py`
- Test: `tests/web/test_spa_seo.py`

- [ ] **Step 1: Failing tests** — `/catalog` has no robots noindex and no `X-Robots-Tag`; `/catalog?q=x` has
  `noindex, follow` and canonical `https://homebrew.voronin.app/catalog`; a public card is indexable, a link card
  and a private card keep `noindex`; `/sitemap.xml` lists `/`, `/catalog` and only public cards; > 50 000 public
  entries → `/sitemap.xml` is an index of `/sitemap-N.xml` files (use a fake source).
- [ ] **Step 2-4:** fail, implement, pass (`uv run pytest -q`).
- [ ] **Step 5:** commit «SEO: catalog and public cards indexable, sitemap».

### Task 6: SPA — catalog page, publish dialog, save, landing

**Files:**
- Create: `frontend/src/features/catalog/{CatalogPage.tsx,CatalogPage.test.tsx,catalog.css}`,
  `frontend/src/api/catalog.ts`
- Modify: `frontend/src/app/App.tsx` (route `/catalog`), `frontend/src/app/Header.tsx` (nav «Каталог»),
  `frontend/src/analytics.ts` (template `/catalog` «Каталог»; `catalog_search` `{kind}`),
  `frontend/src/features/landing/LandingPage.tsx` (search box → `/catalog?q=`),
  `frontend/src/features/editor/PublishDialog.tsx` (three options, «Публічний (у каталозі)» preselected when
  `latest_version === 0`), the card page's sharing settings (three options),
  `frontend/src/features/card/CardPage.tsx` («Зберегти в бібліотеку» for others' shared entries; anonymous →
  sign-in with return URL)

**Interfaces:**
- Consumes: Task 4's API shape; Task 1's `"public"` value.

- [ ] **Step 1: Failing tests** — renders results from a mocked API; typing debounced (300 ms) updates `?q=`;
  kind chips set `?kind=`; level select only for spells, rarity only for items; anonymous: no pager, a «Увійдіть,
  щоб побачити всі N» link to `/api/v1/auth/login?return=/catalog?…`; anonymous at `?page=2` shows the same prompt
  (API 401 handled, no error page); empty catalog → «Тут ще нічого немає — опублікуйте перший запис»; no results →
  «Нічого не знайдено»; analytics: `VoConsent.page("/catalog", "Каталог")` for any query, `catalog_search` with
  `{kind}` only; PublishDialog: first publish preselects public, a republish keeps the current visibility; card
  page: «Зберегти в бібліотеку» shown for another author's public/link entry when signed in, absent for own.
- [ ] **Step 2-4:** fail, implement with brand `vo-*` components, pass (`npm run typecheck && npm run lint &&
  npx vitest run && npm run build`); check 375 px in a browser (no horizontal overflow).
- [ ] **Step 5:** commit «Catalog page, three visibility levels, save from the card».

### Task 7: End-to-end suite in the repo, catalog scenarios

**Files:**
- Create: `e2e/` — moved from `C:\Users\User\Desktop\work_docs\homebrew-e2e` (package, config, lib, tests,
  scripts, README), without `.auth/`, `node_modules/`, `report/`, `test-results/`; `e2e/tests/catalog.spec.ts`
- Modify: `.gitignore` (`e2e/.auth/`, `e2e/node_modules/`, `e2e/report/`, `e2e/test-results/`), README (how to run;
  not in CI — it needs the owner's session)

- [ ] **Step 1:** catalog scenarios: a first publish defaults to «Публічний» and the entry appears in `/catalog`
  for anonymous and signed-in visitors; a «За посиланням» entry never appears; switching to «Приватний» removes it;
  anonymous `?page=2` → sign-in prompt; search with a word form and a typo finds the entry; GA requests carry
  `/catalog` and never the query text; a public card has no `noindex`; cleanup archives everything created.
- [ ] **Step 2:** `npx tsc --noEmit` in `e2e/`; run the `anon` project against production.
- [ ] **Step 3:** commit «E2E suite in the repo, catalog scenarios».

## Outside this repository

- vps-infra owner: nothing for search (owner chose app-side lemmas); only a memory limit change if the measured RSS needs one.
- dnd owner: confirm nothing switches on the raw visibility string before the release (they said their reader
  checks only id/category/source_id/edition/features).
