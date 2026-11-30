# Public catalog: find others' homebrew, save it, add it to a character

Status: draft for the owner's approval (2026-11-30). Stage 2 item «public catalog» from the concept, pulled forward.

## Why

Players should find homebrew other people made and take it into their characters on dnd.voronin.app. Today a
player only reaches someone else's entry through a link the author sent them. The catalog is also the site's
shop window: a visitor who is not signed in sees that there is real content and is asked to sign in to go further.

## What the owner decided

- **Who sees what.** A visitor without a session gets the search, the filters and the **first page** of results,
  and can open any card from it. A second page, saving to the library and «Додати до персонажа» need sign-in
  (the visitor is sent to sign-in and comes back to the same place).
- **What is in the catalog.** A new visibility level **«Публічний»** next to «Приватний» and «За посиланням».
  Only public entries are listed. Entries already published «За посиланням» stay unlisted, as the publish
  dialog promised their authors; an author can switch any of them to «Публічний».
- **Default.** In the publish dialog «Публічний» is preselected for an entry that has never been published.
- **Purpose.** Search by name, filter by kind, save to the library (which is what dnd-sheet reads), so players
  add others' entries to characters.
- **Architecture.** A catalog read table in PostgreSQL kept up to date from domain events; search in that table
  with `pg_trgm` (typo-tolerant, no new service, no new memory on the box).
- **Ukrainian morphology now** («1+»): full-text search with a Ukrainian hunspell dictionary in the shared
  PostgreSQL («іскри», «іскрою» find «Іскра»), combined with `pg_trgm` for typos. The dictionary is a platform
  piece (vps-infra), usable by every project's database.

## Goals

- `/catalog` page: search box, kind filter, (spells) level filter, (items) rarity filter, results as cards with
  name, kind, the key line (spell level and school, item type and rarity, …), author when shown, newest first or
  by relevance when searching; 24 per page.
- Anonymous: page 1 only, enforced by the API, not only the UI.
- Card page of a public entry: «Зберегти в бібліотеку» (signed in) / sign-in prompt (anonymous); «Додати до
  персонажа» as today.
- Publish dialog and sharing settings: three levels, «Публічний» preselected for a first publish.
- Landing page links to the catalog (search box on the landing that opens `/catalog?q=`).

## Non-goals (now)

- Meilisearch or any search service. The catalog's search goes through one port (`CatalogSearch`) so a service
  can replace it later without touching the API or the page.
- Ratings, comments, complaints/moderation, collections, author pages, sorting by popularity.
- Forks of others' entries from the catalog (stage 2 as before).

## Anti-goals

- An entry appears in the catalog without its author choosing «Публічний».
- The catalog, its API or analytics expose a private or link-only entry, its id or its name.
- A catalog request loads drafts or full version bodies (the 128 MB lesson from N1).
- Search breaks or crawls when the catalog grows to tens of thousands of entries.

## Constraints

- Production runs with `mem_limit: 128m`; PostgreSQL is shared (512 MB, `max_connections` 40, app role limit 10).
- Migrations are forward-only, run as the owner role. `pg_trgm` is a trusted extension: the database owner can
  `CREATE EXTENSION pg_trgm` without the superuser. (Verify on Postgres 18.7-alpine in the integration test.)
- DDD import contracts (`lint-imports`) stay kept; the catalog is its own bounded context
  (`homebrew.catalog`), reading authoring only through events and authoring's application service.
- GA4: catalog page views report the template `/catalog` and the title «Каталог»; the search text and filters
  never reach GA4 (no `?q=` in `page_location`; the brand's consent.js fix a6ec85c and the GA admin «Site
  search» switch matter here). Event `catalog_search` without the query text, at most `{kind}`.
- Ukrainian UI and problem+json errors as everywhere else.

## Approaches considered

1. **Catalog table fed by events + `pg_trgm` (chosen).** One compact row per public entry, updated when a
   version is published, visibility or author display changes, the entry is archived, or accounts merge.
   Search: trigram index on the names; cheap queries, no jsonb parsing per request.
2. Query authoring's tables directly (join the latest version, `->>` the names). Less code, but every search
   parses version JSON and no proper name index; slows as entries grow. Rejected.
3. Meilisearch (or another service) shared by the platform. Best typo handling but no Ukrainian stemming
   either, a new stateful service (~150–250 MB limit, backups, upgrades, sync) on a box near its memory budget.
   Rejected for now; the `CatalogSearch` port keeps it possible.

## Design

### Visibility «public»

- `Visibility.PUBLIC = "public"`; migration widens the `entries.visibility` CHECK to
  `('private', 'link', 'public')`. «Публічний» implies everything «За посиланням» allows (anyone can open the
  card and its PNG, anyone signed in can save it).
- Everything that today tests `visibility is LINK` for "shared" must treat PUBLIC the same (card access, PNG
  cache headers `public, max-age=3600`, library `saveable`/`available`, dnd library visibility, `is_link`). Find
  every such check; a test per place.
- The publish dialog shows three radio options; for an entry with `latest_version == 0` the default is
  «Публічний»; afterwards the entry's current visibility. The sharing settings on the card page get the same
  three options.

### Catalog context (`homebrew.catalog`)

- Table `catalog_entries`: `entry_id` PK, `category`, `name_uk`, `name_en`, `search_text` (lowercased
  `name_uk || ' ' || name_en`), `facets` jsonb (small: spell `level`, `school`; item `rarity`, `type`; others
  empty), `author_sub`, `show_author`, `latest_version`, `published_at`, `updated_at`. GIN trigram index on
  `search_text`; btree on `(category, published_at DESC)`.
- Filled from the latest **published** version only (never the draft): a row exists iff the entry is public,
  published (`latest_version ≥ 1`) and not archived.
- Updated by subscribers: `VersionPublished`, `VisibilityChanged` (and the show-author change — add it to the
  event or a new `SharingChanged`), `EntryArchived`, `AccountsMerged` (author_sub). Each handler re-reads the
  entry's summary through authoring's application service and upserts or deletes the row (idempotent), so an
  out-of-order or repeated event converges.
- Backfill in the same migration release: a one-off application command (`python -m homebrew.catalog
  rebuild`) run by the deploy after migrate, or done lazily at startup if the table is empty; there are no
  public entries yet at the time of the release, so the rebuild is a no-op in practice but must exist.
- Author names are not stored: joined at query time from identity's batched `names()`.

### Search (`CatalogSearch` port, Postgres adapter)

- Query `q` (trimmed, ≤ 100 chars), filters `kind`, `level` (spells), `rarity` (items), `page` (≥ 1).
- No `q`: newest first. With `q`: a row matches when the Ukrainian full-text query matches
  (`search_tsv @@ websearch_to_tsquery('homebrew_uk', q)`, word forms) OR the trigram match does
  (`search_text % q` OR `search_text ILIKE '%' || q || '%'`, typos and substrings). Order: `ts_rank` (word-form
  hits first) then `word_similarity(q, search_text)` then `published_at` desc. Tuned in tests with Ukrainian
  word forms («іскри», «вогняною» → «Вогняна іскра») and typos («іскар», «вогнянна»).
- `search_tsv` is a stored generated `tsvector` column over `name_uk` (weight A) and `name_en` (weight B, with
  the `english` config), GIN-indexed.

### Ukrainian dictionary (platform, vps-infra)

- The hunspell Ukrainian dictionary (brown-uk/dict_uk build of `uk_UA.dic`/`uk_UA.aff`, converted to UTF-8
  `uk_ua.dict`/`uk_ua.affix`, plus a Ukrainian stop-word list) is placed in the shared Postgres container's
  `$SHAREDIR/tsearch_data/` by vps-infra (mounted read-only or baked into a pinned image), the same files in
  homebrew's integration-test Postgres (fixtures mirror vps-infra as they do now). License of the dictionary
  checked and recorded by vps-infra.
- In homebrew's database a migration (owner role) creates `TEXT SEARCH DICTIONARY homebrew_uk_ispell
  (TEMPLATE = ispell, DictFile = uk_ua, AffFile = uk_ua, StopWords = ukrainian)` and `TEXT SEARCH CONFIGURATION
  homebrew_uk` (Cyrillic words → `homebrew_uk_ispell, simple`; the rest → `simple`), so unknown words still match
  as themselves. If creating them needs privileges the owner role lacks, vps-infra provides them in
  `create-project.sql` for every project.
- Memory: the ispell dictionary is loaded per backend on first use (a few MB per connection that searches);
  measure under the app role's 10 connections and Postgres's 512 MB limit and report to vps-infra.
- The catalog must still work (trigram only) if the dictionary is missing — the migration fails loudly instead,
  so this is a deploy-order dependency: vps-infra's dictionary first, then homebrew's release.
- One query per page (plus a cheap `count` capped, e.g. «понад 1000»); never loads version bodies.

### API

- `GET /api/v1/catalog?q=&kind=&level=&rarity=&page=` → `{items: [{id, kind, name_uk, name_en, line, author,
  version}], page, pages, total}`. Anonymous and `page > 1` → 401 problem `code: sign_in_required` with a
  Ukrainian detail. `Cache-Control: private, no-store` (personalised by session).
- Rate limit like the other public routes (if one exists; else a simple per-IP limit is a stage-2 note).

### SPA

- `/catalog` page (route template `/catalog`, title «Каталог»): search box (debounced, also on Enter), kind
  chips, level/rarity selects when relevant, result cards (brand UI kit), pagination; for anonymous visitors the
  pager after page 1 is «Увійдіть, щоб побачити всі N» linking to sign-in with return to the same URL.
- Card page: «Зберегти в бібліотеку» button for others' shared/public entries (exists in code for link entries —
  check), anonymous → sign-in.
- Landing: a search box and a «Каталог» link in the header nav.
- Empty states: no public entries yet («Тут ще нічого немає — опублікуйте перший запис»), no results for a query.

### SEO (owner decided 2026-11-30: the catalog may be indexed)

- `/catalog` and the card pages of «Публічний» entries are indexable (`robots: index`), listed in
  `/sitemap.xml` (the catalog page plus public cards, generated from `catalog_entries`, split into sitemap files
  of ≤ 50 000 URLs as the protocol requires). Link-only and private cards stay `noindex` as today; `/catalog`
  with `?q=` or filters is `noindex, follow` (canonical `/catalog`), page 2+ is sign-in-only anyway.
- Public card pages carry their Open Graph / JSON-LD as now; the server already writes per-route `<head>`.

## Tests

- Unit: visibility rules for PUBLIC everywhere LINK is used; catalog handlers (publish, visibility both ways,
  archive, merge, repeated/out-of-order events); search ordering and filters on a fake; anonymous page > 1 → 401.
- Integration (Postgres 18): migration on a live 0002 DB, `CREATE EXTENSION pg_trgm` as the owner role, trigram
  search with Ukrainian typos, query count constant, catalog row never holds draft content.
- Playwright (homebrew-e2e, main account): publish public by default → appears in catalog (anon and signed in);
  link-only never appears; switch to private → disappears; anonymous page 2 → sign-in prompt; search with a typo
  finds the entry; GA requests carry `/catalog` without the query.

## Settled after the builder check (controller's calls unless marked)

- **Anonymous search runs over the whole catalog** (q and every filter); only the page is limited. `total` and
  `pages` are returned to anonymous visitors too — the «Увійдіть, щоб побачити всі N» teaser needs N (owner's
  intent: shop window).
- **Default «Публічний» lives in the publish dialog only.** The stored visibility of a never-published entry
  stays `link` (column default); the dialog preselects «Публічний» when `latest_version == 0`, and the author
  confirms it by publishing. Any other first-publish path (API clients) keeps the stored value, so nothing
  becomes public without the author's explicit choice in the dialog.
- **Forks** keep copying the source's visibility (own entries only in this stage); a fork is unpublished, so it
  is not in the catalog until its author publishes it through the dialog.
- **Author names**: the API layer (router/composition in `homebrew.main` or the catalog's api module through an
  injected callable, like `AuthoringCatalog` does today) joins identity's batched `names()`; the catalog domain
  and store never import identity. Unknown or merged-away sub → `author: null`.
- **Show-author changes**: `set_sharing` publishes a `SharingChanged(entry_id, visibility, show_author)` (replacing
  or alongside `VisibilityChanged`); the catalog subscribes to it.
- **Rebuild**: authoring's application service gets a listing method for public, published, unarchived entry
  ids (summaries, no bodies); the catalog's `rebuild` command uses it.
- **dnd-sheet**: before release, confirm with the dnd owner that nothing on their side switches on the raw
  visibility string (their reader checks only id/category/source_id/edition/features per 2026-11-30); homebrew's
  own `is LINK` checks all accept PUBLIC.
- **Abuse guard** (no rate limiter exists): `SET LOCAL statement_timeout = '2s'` on catalog queries, `q` ≤ 100
  chars, page size fixed, `page` ≤ 1000; trigram + tsvector GIN indexes keep queries cheap. A real per-IP limiter
  is a later platform question.

## Left to the builder

- Exact facet fields per kind and the «key line» text (follow the card's header line).
- pg_trgm thresholds, page count cap, debounce timing.
- Whether `rebuild` runs from the deploy or at startup (both acceptable; must be idempotent).
