# Granted effects (homebrew side) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** authors attach structured `effects` (what an entry gives a character) to items, feats, optional features,
backgrounds and to class/subclass/species features; homebrew validates and builds them into records dnd applies
with a source mark; the catalog filters, tags and sorts by them. (Migration of the 1 063 items / 73 feats / wave-2
features is a separate plan, after this one.)

**Architecture:** dnd owns the effects contract (`contract/effects.schema.json`, JSON Schema 2020-12, closed key
lists); homebrew pins it, parses drafts into value objects in the authoring domain, adds the semantic rules the schema
can't express (unique ids across the record, `choose` only where allowed, `cost.charges` needs `charges`, spell refs
readable), builds `data.effects` / `data.homebrew.features[].effects` / `data.item_base` / `data.magic_bonus`, and
exposes facets to the catalog. The editor gets one «Що це дає на листі» block reused by every category and inside
features.

**Tech Stack:** Python 3.12, FastAPI, psycopg 3, PostgreSQL 18, jsonschema, React SPA (brand kit), vitest.

**Spec:** `docs/superpowers/specs/2026-12-02-granted-effects-analysis.md` (owner decisions 2026-12-02 at the top are
binding; sections 3–6 and 9 are the homebrew side; section 7 is dnd's).

## Global Constraints

- The 15 owner decisions in the spec's table are binding (notably: effects are dnd's general contract key
  `data.effects`; no spell buffs or temporary effects; conditional effects only as `note` (or `advantage` with
  `against`); partial records apply what's expressed and say «Частково автоматично»; attunement strict; dawn = after
  a long rest; tags only automatic; «Найчастіше додають» sort shows a count only when ≥ 5; description search toggle).
- Shape agreed with the dnd owner (binding until dnd's schema lands, then the schema wins): `effects.format = 1`;
  envelope `{format, active?, charges?, grants[], coverage}`; grant `id` `^[a-z0-9][a-z0-9_-]{0,31}$` unique across
  the whole record (features included); `level` 1..20; value int | "proficiency_bonus" | "<str|dex|con|int|wis|cha>_mod"
  | "level"; dice `^\d*d(4|6|8|10|12|20)([+-]\d+)?$`; `recharge.on` short|long|dawn|dusk|never, `amount` "all" | int
  | dice; `charges.max` 1..99; senses 0..300, speeds 0..120; `choose {count ≥ 1, from: [keys] | "any"}` only on
  ability/proficiency/defense/spell; spell refs `{name_en}` | `{homebrew: hb-…}`; `coverage` full|partial; items get
  `data.item_base {kind: armor|shield|weapon|other, key}` (closed lists from the schema) and `data.magic_bonus` 0..3;
  `effects` lives in `data.effects` for item/feat/optionalfeature/background and in format-2
  `data.homebrew.features[].effects` for class/subclass/species; never in `categories.*.data`.
- Spells and temporary effects carry no `effects`; an entry without `effects` stays «лише текст».
- Stage-1/wave-2 constraints hold: Ukrainian «ви», snake_case problem codes, DDD import-linter, no attribution,
  160 MB app memory, `git diff --no-textconv`.

## Review Focus

1. A record whose effects pass the schema but break a semantic rule (duplicate grant id between the record and a
   feature; `cost.charges` with no `charges`; `choose` on `sense`) → publish refused with the path, never built. → T2.
2. An `attuned` effect on an item whose `data.attunement` is false → completeness problem. → T2.
3. A `spell` grant naming a private/archived homebrew spell → `subclass_spell_unavailable`-style refusal
   (`effect_spell_unavailable`). → T2.
4. An existing entry without effects builds byte-identically (no new version, no hash change) for every category. → T2.
5. Catalog filters with an unknown facet value or a facet not allowed for the kind → 422, never 500; the library
   count never shows below 5. → T6.

---

### Task 1 (controller): pin dnd's effects contract

- [ ] When the dnd owner's PR lands: copy `contract/effects.schema.json`, the changed `compendium-format.json` /
  `mechanics-format.json`, and `contract/fixtures/homebrew/effects-library.json` (written by homebrew in phase 0) from
  that dnd commit; update SHA-256 pins and README; commit «Contract: dnd <sha> (effects)».

### Task 2: Effects in the authoring domain and builder

**Files:** Create `src/homebrew/authoring/domain/effects.py`; modify `draft.py` (feature `effects`), `build.py`,
`completeness.py`, `authoring/infrastructure/json_contract.py` (validate `data.effects` and features' effects against
`effects.schema.json`, Draft 2020-12 validator), `authoring/application/service.py` (spell-ref availability, like
`subclass_spell_unavailable`); tests `tests/authoring/test_effects.py`, `test_build.py`, `test_contract.py`.

**Interfaces — produces:**
- `parse_effects(value: object) -> Effects` (value objects, frozen dataclasses, `to_json()` round-trips exactly);
  `effects_problems(effects, *, category, data, feature_ids) -> list[Problem]` for the semantic rules.
- Draft: `data.effects` for item/feat/optionalfeature/background; `features[].effects` (draft) for
  class/subclass/species; item `data.item_base`, `data.magic_bonus`.
- Builder: copies them into the record (`data.effects`, `data.homebrew.features[].effects`), key order per contract;
  an entry without effects builds exactly as before.
- `record_effects(compendium) -> list[dict]` (all grants of a record incl. features) for the catalog.
- Problem codes: `effect_invalid` (path to the field), `effect_spell_unavailable`.

- [ ] Tests: every fixture record in `effects-library.json` is produced by the builder from an equivalent draft and
  passes the contract; Review Focus 1–4; old drafts unchanged (hash test per category).
- [ ] Commit «Effects: domain, builder and contract».

### Task 3: Reference lists for the editor

**Files:** authoring api `GET /api/v1/reference/keys` → `{skills, abilities, damage_types, conditions, armor,
weapons, tools, languages, senses, movements, note_places}` with Ukrainian labels (from the pinned schema's enums +
`translation/glossary.uk.yml` / dnd names); `Cache-Control: public, max-age=86400`; tests.

- [ ] Commit «Reference keys for effects».

### Task 4: Editor — «Що це дає на листі»

**Files:** Create `frontend/src/features/editor/effects/` (`EffectsBlock.tsx`, one card component per grant group,
`ChargesField.tsx`, `ItemBaseField.tsx`, `effectsPreview.ts`, tests); modify `forms/item.tsx`, `forms/feat.tsx`,
`forms/optionalfeature.tsx`, `forms/background.tsx`, `FeatureList.tsx` (per-feature effects), `PublishDialog.tsx`
(problem paths).

- [ ] «+ Додати ефект» menu: Характеристики · Клас захисту · Швидкість і чуття · Володіння · Опори й імунітети ·
  Бонуси · Перевага · Закляття · Дія · Уміння · Примітка; each card picks from reference lists (no free text for keys).
- [ ] Item header: «Базовий тип: предмет / обладунок / щит / зброя» + base from the list, magic bonus +0…+3,
  «Діє, коли: при собі / споряджено / налаштовано» (default attuned when attunement, else equipped), «Заряди»
  (max, recharge on, amount all/number/dice, on_empty text).
- [ ] `spell` card reuses the subclass spell picker (dnd + public homebrew) + cost in charges or uses/per, cast level,
  DC own/number; `action` card: activation, uses/per or charge cost, attack or save, damage.
- [ ] `choose` toggle in ability/proficiency/defense/spell; conditional wording → the editor offers a `note`.
- [ ] Preview «Як це буде на листі»: chips/rows from `effectsPreview(effects)` with «від предмета «X»».
- [ ] Coverage switch «усе з тексту виражено / частково».
- [ ] Tests per card, preview, problem display; commit «Editor: effects».

### Task 5: Entry page and card show what an entry gives

**Files:** `frontend/src/features/card/CardPage.tsx`, `Card.tsx`, `facts.ts` (+ tests); `cards` context PNG facts
(`src/homebrew/cards/domain/facts.py`) if the card image lists facts.

- [ ] «Що дає на листі» list from the record's effects (same wording as the editor preview), badge «Автоматично на
  листі» / «Частково»; commit «Card: what an entry gives».

### Task 6a: Catalog — description search, popularity, category icons (independent of effects)

**Files:** migration `0007_catalog_search_popular.sql` (catalog `text_lemmas tsvector` + GIN; `library_count int not
null default 0` + index), catalog store/application/api (`in_text` toggle, `sort=new|name|popular`), a library→catalog
event subscriber (`EntrySaved`/`EntryUnsaved`, author's own save excluded) and a backfill at startup reconcile;
frontend `CatalogPage.tsx` (category icons row, «шукати й в описі» toggle, sort select, «додали N» when N ≥ 5); tests.

- [ ] Description search: `text_uk` lemmas in their own tsvector, used only with `in_text=1`; a name match ranks above
  a description match.
- [ ] «Найчастіше додають»: current count of players' libraries holding the entry (the author's own excluded);
  `library_count` shown only when ≥ 5; ties by newest.
- [ ] Commit «Catalog: description search, popularity, category icons».

### Task 6b: Catalog — effects facets and tags

**Files:** `postgres_entries.py` PUBLIC_SQL facets (`effects` set, `coverage`, `attunement`, `magic_bonus`, `charges`,
`base`, `spells`, `tags`) via Task 2's `record_effects`; catalog filters whitelist per kind (unknown value or facet not
allowed for the kind → 422); result rows with effect chips and «Автоматично на листі» / «Частково»; facet filters per
kind in the UI (spec 5.1 table); tests.

- [ ] Automatic tags from effects and data (рух, чуття, заряди, закляття, захист, витратний…), no author tags.
- [ ] Filter pages stay `noindex`. Commit «Catalog: effects facets and tags».

### Task 7 (controller): data and deploy

- [ ] After Tasks 1–6 merged and deployed: tell the dnd owner; the migration of open materials is the next plan
  (parser + proposer agent + reviewer agent per record, spec section 8).
