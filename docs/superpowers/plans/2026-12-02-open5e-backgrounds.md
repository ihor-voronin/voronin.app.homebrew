# Open materials wave 3 (backgrounds by the book's rules) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 51 Open5e backgrounds in the catalog in Ukrainian, each with a complete mechanics record and exact effects
for narrowed choices and A5E's ability increase; dnd can list them (`kind=background`) and every credit carries a
short book label for dnd's chip.

**Architecture:** one pure reader (`tools/open5e/backgrounds.py`) turns Open5e's typed benefit prose into fields,
choice grants and «Choice by the book» lines; the mapper uses it for the draft, the effects parser for the overlay,
so the text, the fields and the effects never disagree. The backend gains `document_short` in every credit, a
`background` catalog kind and an optional background feature. Skills `culture`/`engineering` and the language
`thieves' cant` come from dnd's contract (dnd item 1); homebrew re-pins it, then the data is mapped, translated,
reviewed and imported.

**Tech Stack:** Python 3.12, FastAPI, psycopg 3, PostgreSQL 18, React SPA (brand kit), Open5e API v2.

**Spec:** `docs/superpowers/specs/2026-12-02-open5e-backgrounds-design.md` (approved by the owner 2026-12-02, in
Ukrainian). Waves 1–2 (`2026-11-30-open5e-import*`, `2026-12-01-open5e-wave2*`) hold the pipeline this extends.

## Global Constraints

- All earlier constraints hold: Ukrainian «ви», problem+json codes, DDD import-linter contracts (17), no
  Co-Authored-By / «Generated with Claude Code» / `claude/` branches / "Claude" in commits or PRs, `git diff
  --no-textconv` for review packages, never modify the dnd-sheet repo (read-only; contract files are copied with
  `git -C ../dnd-sheet show <commit>:contract/<file>`), never print secrets.
- Branch `backgrounds-wave`. Checks before every commit that touches code: `uv run pytest -q`, `uv run ruff check`,
  `uv run ruff format --check`, `uv run lint-imports`; frontend tasks also `npm --prefix frontend run test`,
  `npm --prefix frontend run typecheck`, `npm --prefix frontend run lint`.
- Exactness (owner): a choice the book narrows is a `choose` from exactly the book's list, never `*_any`; nothing is
  guessed from prose — an unread benefit makes the record `unmappable` (report) or gets a `BACKGROUND_FIXES` entry.
- Every record with a narrowed choice or an A5E increase has, in its English text, one line
  `**Choice by the book:** <what>` (translated as `**Вибір за книгою:** …`), written by the reader.
- A5E backgrounds whose English name dnd has (exactly these 13: Acolyte, Charlatan, Criminal, Entertainer, Folk
  Hero, Gambler, Hermit, Noble, Outlander, Sage, Sailor, Soldier, Urchin) are imported as `"<Name> (A5E)"`.
- Not taken: `srd-2014`, `srd-2024` (already in `EXCLUDED`); `tdcs` Fate-Touched (no benefits → `unmappable`
  «no benefits»); `open5e_scoundrel` (same text as `toh`'s → `skipped-dup`, `toh` keeps it).
- `document_short` labels (verbatim): `toh` «Tome of Heroes», `tdcs` «Tal'dorei», `vom` «Vault of Magic», `deepm`
  «Deep Magic», `a5e-ag` «A5E · Adventurer's Guide», `a5e-ddg` «A5E · Dungeon Delver's Guide», `a5e-gpg`
  «A5E · Gate Pass Gazette», `spells-that-dont-suck` «Spells That Don't Suck», `open5e` «Open5e»; any other
  document: its `document_title`.
- New terms: Culture «Культура», Engineering «Інженерія», Thieves' Cant «Злодійський жаргон».

## Review Focus

1. A benefit whose prose matches no reader rule («Your choice of one from Thieves' Tools, Forgery Kit, or …») must
   make the record `unmappable` with the unread text in the reason, never silently drop the benefit. → Task 4.
2. «No additional languages» / «No additional tool proficiencies» → nothing granted and no note (not an unread
   benefit). → Task 4.
3. A three-way or longer «either A, B, or C» list, with an Oxford comma or without, and «plus your choice of one
   between A or B» (tdcs wording) → one `choose` with all options. → Task 4.
4. A re-run of the mapper and the parser on unchanged input → byte-identical batches and overlays (ids
   `<type>-<n>` stable). → Tasks 5, 6.
5. dnd asking `kind=background&class=…` → 422, never 500; an archived or private background is not listed. → Task 2.

---

### Task 0 (controller): dnd's contract

dnd's items are with the «🐉 dnd · власник» session (sent 2026-12-02). Tasks 1–6 do not need its contract. Before
Task 7: wait for dnd's commit with item 1 (skills `culture`/`engineering`, language `thieves' cant`) and the
`starting_equipment` shape (option letters beyond `b`, an exclusion on `equipment_type`). Record the commit and the
exact field names in the ledger; Task 7's brief carries them. If dnd's shape differs from the spec's wording, dnd's
committed contract wins (it is the contract) — note the difference in the ledger.

### Task 1: `document_short` in every credit

**Files:**
- Modify: `src/homebrew/authoring/domain/entry.py` (`source_json`, new `DOCUMENT_SHORT`)
- Test: a new `tests/authoring/test_source_json.py`; `tests/publishing/test_catalog_endpoints.py` for the API

**Interfaces:**
- Produces: `DOCUMENT_SHORT: dict[str, str]`; `source_json(source) -> dict[str, str]` now with `"document_short"`
  right after `"document_title"`.

- [ ] **Step 1: Failing tests** — `test_source_json_has_the_short_label`: a `toh` source gives
  `document_short == "Tome of Heroes"`, `a5e-ag` gives `"A5E · Adventurer's Guide"`, an unknown key `"xyz"` gives
  its `document_title`; key order of the dict is `document_key, document_title, document_short, publisher, authors,
  game_system, license, url`. API: `GET /api/v1/dnd/entries/{id}?version=1` of an imported entry has
  `source.document_short`.
- [ ] **Step 2: Run, see them fail.** `uv run pytest tests/authoring tests/publishing -q -k short`
- [ ] **Step 3: Implement** with the labels from Global Constraints. It is computed at output time, so published
  versions and their ETags' bodies change only by the new field (check the publishing ETag test still passes or
  update its expected body).
- [ ] **Step 4: Run the full checks; commit** «Credits carry a short book label for dnd's chip».

### Task 2: dnd catalog `kind=background`

**Files:**
- Modify: `src/homebrew/publishing/application/service.py` (`CATALOG_KINDS`, `_listed`, `InvalidDndQuery` text),
  `src/homebrew/publishing/api/router.py` (docstring), `src/homebrew/authoring/application/service.py`
  (`PARENT_FIELDS` if `_listed` needs an entry for background)
- Test: `tests/publishing/test_catalog_endpoints.py`

**Interfaces:**
- Produces: `GET /api/v1/dnd/catalog?kind=background` → `{"entries": [{id, category: "background", version,
  name_uk, name_en, game_system, source?}]}`.

- [ ] **Step 1: Failing tests** — a public published background is listed; a private, archived or unpublished one
  is not; `kind=background&class=wizard` → 422 with problem on `class`; an unknown kind's message is
  «kind має бути species, subclass або background». A background has no features, so its format is 1: the
  format check of `_listed` must not apply to it (test with a background built by the current builder).
- [ ] **Step 2: Run, see them fail.**
- [ ] **Step 3: Implement**: `CATALOG_KINDS["background"] = ("background",)`; a background has no parent.
- [ ] **Step 4: Full checks; commit** «dnd catalog lists public backgrounds».

### Task 3: a background may have no feature

Ruling (design, «A5E Acolyte без особливості»): dnd allows `feature: null` (its own Baldur's Gate Noble), and the
open A5E Acolyte has none. The required-field rule goes; the editor keeps the field.

**Files:**
- Modify: `src/homebrew/authoring/domain/completeness.py` (`REQUIRED_FIELDS["background"] = ()`),
  `frontend/src/features/editor/forms/background.tsx` (drop `required` on «Особливість», hint stays)
- Test: `tests/authoring/test_completeness.py`, `frontend/src/features/editor/forms/forms.test.tsx`

- [ ] **Step 1: Failing tests** — a background draft with `data.feature: null` and `mechanics.feature: null` has no
  completeness problem and builds; the form no longer marks «Особливість» required.
- [ ] **Step 2–4:** run → implement → full checks (backend and frontend); commit «A background may have no
  feature, as dnd allows».

### Task 4: background benefit reader

**Files:**
- Create: `tools/open5e/backgrounds.py`
- Test: `tests/tools/test_open5e_backgrounds.py`

**Interfaces:**
- Produces:
  ```python
  @dataclass(frozen=True)
  class Choice:            # one narrowed pick
      category: str        # "skill" | "tool" | "language"
      count: int
      options: tuple[str, ...] | None   # dnd keys; None = any (language, exotic included)
  @dataclass(frozen=True)
  class BackgroundReading:
      skills: tuple[str, ...]; skill_any: int
      tools: tuple[str, ...]; tools_any: int
      languages: tuple[str, ...]; languages_any_standard: int
      choices: tuple[Choice, ...]
      ability_fixed: dict[str, int]        # A5E «+1 to Wisdom» → {"wis": 1}
      ability_choice: int                  # A5E «and one other ability score» → 1 (from the other five)
      equipment: list[dict]                # dnd's starting_equipment shape
      feature: str | None                  # the feature benefit's name
      by_the_book: str | None              # the line's <what>, English; None when nothing is narrowed
      unread: tuple[str, ...]              # benefit texts no rule read
  def read_benefits(benefits: list[dict]) -> BackgroundReading
  ```
  Keys: skills as dnd's (`sleight_of_hand`, `animal_handling`, …, plus `culture`, `engineering`); tools and
  languages lowercase as dnd's `rules.py` lists them (`thieves' tools`, `vehicles (water)`, `thieves' cant`).

Rules (each a test with the real Open5e string, from the cached data in the controller's scratchpad
`bg.json`, copied into `tests/tools/fixtures/open5e_backgrounds.json` — all 58 records):

| Input | Expected |
| --- | --- |
| skills «History, Insight» | `skills=("history","insight")` |
| skills «Religion, and either Insight or Persuasion.» | `skills=("religion",)`, `Choice("skill",1,("insight","persuasion"))` |
| skills «Deception, and either Culture, Insight, or Sleight of Hand.» | choice options `("culture","insight","sleight_of_hand")` |
| skills «Your choice of two from among Arcana, History, and Persuasion.» | `Choice("skill",2,("arcana","history","persuasion"))` |
| skills «Two of your choice.» | `skill_any=2` |
| skills «Religion, and any one skill of your choice that the spirit has imparted…» | `skills=("religion",)`, `skill_any=1`, note in `by_the_book` |
| tools «No additional tool proficiencies» | nothing, not unread |
| tools «One artisan's tools set of your choice» / «One type of artisan's tools» | `Choice("tool",1,<dnd's artisan's tools>)` |
| tools «Either one type of artisan's tools, musical instrument, …» | one `Choice` over the union of the named groups |
| tools «Navigator's tools, vehicles (water)» | `tools=("navigator's tools","vehicles (water)")` |
| tools «Two of your choice» | `tools_any=2` |
| languages «One of your choice» | `languages_any_standard=1` |
| languages «Any six (three of them no longer spoken)» | `Choice("language",6,None)`, `by_the_book` names the dead languages |
| languages «Two of your choice, one of which is the spirit's native language» (Haunted) | `Choice("language",2,None)`, note |
| languages «Thieves' Cant» | `languages=("thieves' cant",)` |
| languages «One language of your choice, typically your adoptive parents'» | `languages_any_standard=1`, note |
| ability «+1 to Wisdom and one other ability score» | `ability_fixed={"wis":1}`, `ability_choice=1` |
| equipment «Holy symbol (amulet or reliquary), common clothes, robe, and a prayer book, prayer wheel, or prayer beads.» | one `_` group + one choice group with three options |
| equipment «… a belt pouch containing 20 gp» | coins as dnd's own backgrounds record them (read one in `../dnd-sheet/content/index/origin-mechanics.json`) |
| equipment «shortsword (if proficient)», «1d4 perfume bottles», «tools to match your choice of tool proficiency», «a mule» | `{"special": "<verbatim>", "quantity": 1}` |
| any benefit text no rule reads | listed in `unread` |

Equipment items are matched to dnd's item names (pinned names in `tools/open5e/dnd_names/names.json`, kind `item`)
case-insensitively; unmatched → `special` verbatim. Option letters `a`, `b`, `c`, … — Task 7 adjusts to dnd's
pinned shape if it differs.

- [ ] **Step 1:** fixture + failing tests for every row above, and
  `test_every_open5e_background_is_read_or_reported`: over all 58 fixture records, each benefit of type
  skill/tool/language/ability_score/equipment is either read or in `unread`; print the unread list on failure.
- [ ] **Step 2:** run, see them fail.
- [ ] **Step 3:** implement `read_benefits` (pure; regexes in the module, no network, no files).
- [ ] **Step 4:** tests pass; full checks; commit «Reader for Open5e background benefits».

### Task 5: mapper for backgrounds

**Files:**
- Modify: `tools/open5e/common.py` (`KINDS` + `Kind("backgrounds", "background", "backgrounds",
  server_filter=True)`, `CATEGORIES`, `PINNED_NAME_KINDS` + `"background"`, `BATCH_SIZES["background"] = 20`),
  `tools/open5e/dnd.py` (pin dnd's background names from `content/index/origin-mechanics.json`),
  `tools/open5e/map.py` (`map_background`, `BACKGROUND_FIXES`, A5E rename, `_facts`), `tools/open5e/README.md`
- Test: `tests/tools/test_open5e_map.py`

**Interfaces:**
- Consumes: `read_benefits` (Task 4).
- Produces: `map_background(record: dict, document: str) -> dict` (the draft); `BACKGROUND_FIXES: dict[str, dict]`
  (source key → reading fields to override, applied after the reader); `A5E_RENAMED_SUFFIX = " (A5E)"`.

Draft: `name_en`/`name_uk` = name (+ « (A5E)» per the rename rule), `data.feature` = `mechanics.feature` = the
reading's feature, `mechanics` = dnd's background record (`name_en`, `source_id` = document key, `edition`
`"classic"`, and the reading's fields), text = Open5e `desc`, then each benefit as `**<benefit name>:** <desc>` in
Open5e's order, then `**Choice by the book:** <by_the_book>` when set. A record with any `unread` → `Unmappable`
listing them, unless `BACKGROUND_FIXES` covers it. No benefits at all → `Unmappable("no benefits")`.

Rename rule: in `_map_one`, a `background` whose `_dnd_has` hit is in an `a5e-*` document is mapped with the suffix
and an `outcome.note` (not `skipped-dnd`); every other dnd hit is skipped as before.

- [ ] **Step 1: Failing tests** — `toh_court-servant` maps to skills `history, insight`, `tools` choice as an
  unread-free reading, `languages_any_standard 1`, its feature's name; `a5e-ag_acolyte` maps as «Acolyte (A5E)»
  with `feature None` and the «Choice by the book» line; `tdcs_fate-touched` is `unmappable` «no benefits»;
  `open5e_scoundrel` is `skipped-dup`; a `srd-2024` record is not read (excluded document); re-running
  `run_map` twice on the fixture gives byte-identical batch files.
- [ ] **Step 2:** run, see them fail.
- [ ] **Step 3:** implement. Until Task 7's pin, records whose reading names `culture`, `engineering` or
  `thieves' cant` fail the contract check — that is expected; tests for them assert the reading, not the build.
- [ ] **Step 4:** tests pass; full checks; commit «Mapper: Open5e backgrounds».

### Task 6: effects parser and checker for backgrounds

**Files:**
- Modify: `tools/effects/parse.py` (background records), `tools/effects/check.py` (accept them), `tools/effects/
  common.py` if shared constants belong there
- Test: `tests/tools/test_effects_parse.py`, `tests/tools/test_effects_check.py`

**Interfaces:**
- Consumes: `read_benefits` — the parser re-reads the benefit lines from the batch's English text
  (`**Skill Proficiencies:** …` etc., as Task 5 writes them) so the overlay comes from the batch, like other kinds.
- Produces: overlay records `{source_key, effects: {format: 1, grants: [...], coverage: "full"}, coverage: "full",
  notes: []}` with grants in benefit order: `proficiency` `{category, choose: {count, from: [keys] | "any"}}` per
  `Choice`, `ability` `{ability, mode: "bonus", value}` per `ability_fixed`, and `ability` `{mode: "bonus", value:
  1, choose: {count: 1, from: <the other five>}}` per `ability_choice`. Ids `<type>-<n>`.

- [ ] **Step 1: Failing tests** — Acolyte (A5E): `proficiency-1` skill choose 1 from `[insight, persuasion]`,
  `ability-1` wis +1, `ability-2` choose 1 from `[str, dex, con, int, cha]`; Dungeon Robber: language choose 6 from
  `"any"`; a toh background with no narrowed choice gets no overlay record; `tools.effects.check` passes all three
  (the `+1` is in the text) and refuses a skill choice whose options are not in the benefit line.
- [ ] **Step 2–4:** run → implement → full checks; commit «Effects parser: background choices and A5E increases».

### Task 7: pin dnd's contract; editor

Needs Task 0's dnd commit.

**Files:**
- Modify: `contract/*` (byte copies at dnd's commit), `contract/README.md` («at commit `<sha>`»),
  `tests/authoring/test_contract.py` (new SHA dict `DND_SHEET_<sha7>`),
  `src/homebrew/authoring/domain/dnd_reference.json` (`uv run python -m tools.dnd_pin --dnd-sheet ../dnd-sheet` on a
  clean dnd checkout at that commit; now with `names.background`), `src/homebrew/authoring/domain/dnd_reference.py`
  and `tools/open5e/check.py` (`CLASH_CATEGORIES` + `"background"`), `tools/dnd_pin.py` (background names),
  `tools/open5e/backgrounds.py` (equipment emission to dnd's pinned shape if Task 0 recorded a difference),
  `frontend/src/features/editor/skills.ts` (+ `{key: "culture", label: "Культура"}`, `{key: "engineering",
  label: "Інженерія"}` after dnd's order), effect editors' skill/language lists if they hold their own copies,
  `frontend/src/features/editor/forms/EquipmentList.tsx` (keeps every group other than the first `_` untouched and
  lists choice groups read-only: «Вибір: а) … б) … в) …»)
- Test: `tests/authoring/test_contract.py`, `tests/tools/test_open5e_backgrounds.py`, editor tests

- [ ] **Step 1: Failing tests** — a background with skill `culture` and a language `thieves' cant` builds; an effect
  `proficiency` skill choose from `[culture, insight]` passes the schema; the name check refuses a background named
  «Послушник» with English name «Monk's Aide» (clash) and accepts «Послушник (A5E)»; EquipmentList editing the plain
  list keeps a choice group as it was; the skill select offers «Культура».
- [ ] **Step 2:** run, see them fail (old contract).
- [ ] **Step 3:** pin and implement.
- [ ] **Step 4:** full checks (backend and frontend); commit «Pin dnd <sha7>: Culture, Engineering, Thieves' Cant,
  equipment choices».

### Task 8 (controller + agents): the data

- [ ] `uv run python -m tools.open5e.fetch` (backgrounds), `uv run python -m tools.open5e.map`; the report must show
  exactly 51 mapped backgrounds (`toh` 19, `tdcs` 4, `open5e` 1, `a5e-ag` 21, `a5e-ddg` 4, `a5e-gpg` 2), Fate-Touched
  unmappable, `open5e_scoundrel` skipped-dup, 13 with the «(A5E)» note. Any other `unmappable` → a
  `BACKGROUND_FIXES` entry (reviewed) or back to Task 4.
- [ ] `uv run python -m tools.effects.parse content/open5e/background`; check 0 errors.
- [ ] Translation by `translation/BRIEF-wave2.md`'s process (agents in parallel per batch, each its own scratch
  folder): `**Choice by the book:**` → `**Вибір за книгою:**`, skill and language names as dnd's labels, new terms
  in `translation/terms-homebrew.yml` (Culture, Engineering, Thieves' Cant, A5E's own words); the 13 renamed keep
  dnd's Ukrainian name + « (A5E)».
- [ ] Effects review by a separate agent (not the translator, not the parser's author): every grant and every
  «Вибір за книгою» line against the English benefit; findings fixed, re-checked.
- [ ] `uv run python -m tools.open5e.check content/open5e/background/*.uk.json` clean (waivers only with a reason),
  `uv run python -m tools.effects.check content/open5e/background` 0 errors; full checks; commit «Wave 3 data: 51
  backgrounds».

### Task 9 (controller): ship

- [ ] Whole-branch review; PR via Chrome compare URL (no attribution lines), merge with bypass, wait for deploy.
- [ ] Import on the server (`… python -m homebrew.imports.open5e apply --dry-run /import`, then `apply`): 51
  created; re-run → 51 unchanged.
- [ ] Verify live: catalog shows the backgrounds with «Інша система» on A5E; `GET /api/v1/dnd/catalog?kind=
  background` lists 51 (as dnd's subject); an entry's `source.document_short` is set. Tell the dnd session the
  catalog is live.
- [ ] Update the `homebrew-pending-work` memory.
