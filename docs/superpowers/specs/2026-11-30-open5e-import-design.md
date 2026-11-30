# Open materials from Open5e, in Ukrainian

Status: draft for the owner's approval (2026-11-30).

## Why

Players who cannot pay for books or subscriptions should still find a large, good homebrew catalog in Ukrainian.
Open5e publishes third-party 5e material under open licenses (OGL 1.0a, CC-BY-4.0); translating and republishing
it with attribution is allowed. Requests to Wizards (D&D Beyond homebrew) and to authors (the 5etools homebrew
repository) are the owner's separate track; nothing from those sources is imported until written permission exists.

## What the owner decided

- Source: Open5e, open-licensed documents only. A script pulls them; agents in this session translate; a script
  puts the translation straight into the live database (no waiting for a release per batch).
- Language: Ukrainian only, by dnd-sheet's translation rules and glossary (below). Each entry shows its source,
  original author and license, with a link to the original.
- Execution: the owner allowed running commands and server operations for this without asking.

## Goals

- Wave 1: spells, magic items, feats, backgrounds from the open documents below; wave 2 (separate design):
  species, classes, subclasses.
- Every imported entry is «Публічний» (in the catalog), published, owned by a system author «Відкриті матеріали»,
  and carries provenance: document title, publisher, original authors, game system, license, link to the original, the Open5e key.
- Licenses honored: a `/licenses` page with the full OGL 1.0a text and every imported document's Section 15
  notice; CC-BY entries credit author and source; each card links to it.
- Re-running an import updates entries in place (stable ids from the Open5e key); never duplicates.

## Non-goals / anti-goals

- No monsters (homebrew has no monster kind), no SRD 5.1/5.2 (official rules: already in dnd's compendium).
- No content from D&D Beyond, the 5etools homebrew repository, DMs Guild, GM Binder, or any non-open source.
- No Russian words, calques or surzhyk; no machine-literal terms that contradict the glossary.
- The import must not degrade the live site (memory, locks, catalog consistency).

## Sources (Open5e v2 `documents`, licenses as Open5e states them)

Included: `deepm` Deep Magic, `deepmx` Deep Magic Extended, `kp` Kobold Press Compilation, `toh` Tome of Heroes,
`vom` Vault of Magic, `wz` Warlock Zine (Kobold Press, OGL 1.0a); `bfrd` Black Flag SRD (CC-BY-4.0); `a5e-ag`,
`a5e-ddg`, `a5e-gpg` (EN Publishing, CC-BY-4.0 / OGL); `tdcs` Tal'dorei Campaign Setting (Green Ronin, OGL);
`spells-that-dont-suck` (CC-BY-4.0); `open5e`, `open5e-2024` Open5e Originals (OGL). Excluded: `srd-2014`,
`srd-2024`, creature-only books (`tob*`, `ccdx`, `a5e-mm`), `core`, icons.
Wave 1 rough size: ~1 000 spells, several hundred magic items, ~90 feats, ~60 backgrounds.

## Translation rules

- homebrew pins a byte copy of dnd-sheet's `docs/translation-rules.md`, `content/glossary.uk.yml` and
  `content/translations/spells/names.json` (and other name layers it needs) at a dnd-sheet commit, like
  `contract/`, under `translation/`.
- Rules (from dnd-sheet): everything Ukrainian; data holds Ukrainian names only (`name_uk`), the English name goes
  to `name_en`; address the reader as «ви»; translate 1:1, no «improvements»; numbers, dice and markdown unchanged;
  no «-уючий/-аючий» participles; sentence case; typographic apostrophe `’`; glossary terms are canonical
  («комірка закляття», «завада», «хіти»…), `avoid` spellings forbidden. homebrew adds: a spell or item that dnd
  already names uses dnd's name; no Russianisms (an extra `avoid` list kept in homebrew, e.g. «ячейка», «урон»,
  «заклинання» for spell, «уровень»).
- A checker (port of dnd-sheet's `scripts/rules_uk_check.py`) runs on every translated batch: all fields present,
  dice/numbers identical to the English, no Latin-letter words left except allowed names, no glossary-forbidden
  words, apostrophes, length sanity. A batch that fails goes back to its agent.

## Pipeline

1. `tools/open5e/fetch.py`: pulls the included documents' wave-1 kinds from `https://api.open5e.com/v2/` into a
   local cache (`var/open5e/raw/`, git-ignored), with document metadata (title, publisher, author, licenses,
   permalink).
2. `tools/open5e/map.py`: raw → homebrew drafts in English, one record per entry: `{source_key, kind, draft,
   provenance}`, written as batches of ~40 to `content/open5e/<kind>/<doc>-NNN.en.json` (committed). Fields the
   draft format can't hold are kept in the text (never silently dropped); unmappable entries are listed in a
   report, not imported.
3. Translation: agents here, one batch each, several in parallel, from a `BRIEF.md` (rules, glossary excerpt,
   examples, output format) → `content/open5e/<kind>/<doc>-NNN.uk.json`. The checker gates each batch; the
   controller reviews a sample per batch.
4. `python -m homebrew.imports.open5e apply <files>`: an application command that, per record, creates or updates
   the entry by its stable id (derived from `source_key`), saves the Ukrainian draft, publishes if it changed, sets
   visibility public, and stores provenance — through the authoring service (hashes, versions, events, catalog
   refresh, card render). It runs on the server in a one-off container of the current image on the `pg` network
   with the app's database settings (not inside the running app container: its 160 MB is for the app), using
   homebrew's deploy key over SSH. Idempotent; reports created/updated/unchanged counts.
5. Translated batches are committed to the repo (PR per wave or per few batches), so the text is reviewable and
   re-applicable.

## Model changes

- System author: sub `system:open-materials`, display name «Відкриті матеріали» (identity row or a name fallback);
  quotas (200 entries, 50/day creations and publishes) do not apply to the import command; users can't edit these
  entries (they're not the author) but can save them and add them to characters.
- Provenance: a table `entry_sources (entry_id PK, source_key UNIQUE, document_key, document_title, publisher,
  authors, game_system, license, url, imported_at)`; the entry and card APIs return a `source` object; the card shows «Джерело:
  <книга>, <видавець> · Автори: … · Ліцензія: <назва> · Оригінал ↗» and links `/licenses#<document>`.
- `/licenses`: OGL 1.0a full text and per-document Section 15 (from Open5e document metadata/permalinks);
  indexable; linked from the footer.
- Catalog: imported entries are ordinary public entries; the catalog may show «Відкриті матеріали» as author.

## Settled after the builder check

- **Other rule systems (owner's choice «B. Everything», 2026-11-30)**: A5E (`a5e-*`, «Advanced 5th Edition») and
  2024-rules documents are imported too. Provenance stores the document's game system; the card and the catalog
  result show a marker «Інша система: Advanced 5th Edition» / «Правила 2024» for anything not 5e-2014, so players
  know some mechanics may not exist on the dnd sheet. Mechanics the homebrew format can't hold stay in the text.

- **Backgrounds** need structured mechanics (skills, tools, languages, equipment) that Open5e gives only as prose.
  They move to wave 2 unless the mapper can read them from structured `benefits` types reliably; never guessed
  from prose. Wave 1 = spells, magic items, feats.
- **Spell classes**: Open5e class keys map to dnd's class keys (`srd_wizard` → `wizard` etc.); unknown keys are
  dropped; an empty list is allowed if the contract allows it (otherwise the spell is reported, not imported).
- **Duplicates**: an entry whose English name matches dnd's compendium (an SRD reprint) is skipped; across
  documents the same normalised name is imported once, preferring the original book over a compilation (`kp`
  last). The skip list is part of the mapper's report.
- **Licenses**: the card states the document's license; for documents under both CC-BY-4.0 and OGL 1.0a the card
  states CC-BY-4.0 (simpler attribution) and `/licenses` lists both. Every entry says «Переклад українською:
  homebrew.voronin.app (перекладено й адаптовано)». Authors are document-level (as Open5e gives them, typos fixed
  by hand). Section 15 notices come from each book's own OGL section (Open5e's repository or the publisher's
  page), copied verbatim into `translation/licenses/<document>.md`; a document without a verifiable Section 15 is
  not imported.
- **Magic items** only (`/v2/magicitems/`), filtered by `document.key` client-side (the API filter is ignored);
  mundane gear, weapons and armor out of scope; armor/weapon stats mapped onto the item's flat fields.
- **Ids**: deterministic from `source_key` (hash → `hb-` + 10 base32), collision-checked; a create-with-id path for
  the import command only, without quotas.
- **The import command** wires the same event subscribers as the app (catalog, cards), so rows and cards appear.

## Open questions left to the builder

- Exact field mapping per kind (Open5e spell/magic item/feat/background → homebrew drafts), and how A5E's own
  spell schools/components map.
- Whether the system author is an identity row or a name override.
- Batch size and parallelism for agents (dnd used 10 in parallel).
