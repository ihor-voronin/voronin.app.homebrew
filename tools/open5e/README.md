# Open5e import tools

Offline tools that take open-licensed spells, magic items and feats from the [Open5e API](https://api.open5e.com/v2/)
and turn them into the English batch files the translation starts from. The translated batches are applied on the
server with `python -m homebrew.imports.open5e apply` (see the repo README). Design:
`docs/superpowers/specs/2026-11-30-open5e-import-design.md`.

Run everything from the repo root:

```sh
uv run python -m tools.open5e.fetch            # API → var/open5e/raw/ (git-ignored cache)
uv run python -m tools.open5e.map              # raw → content/open5e/<kind>/<document>-NNN.en.json + report.md
uv run python -m tools.open5e.dnd              # re-pin dnd-sheet's names (needs ../dnd-sheet), then map again
```

## fetch

Writes `var/open5e/raw/documents.json` (each taken document's title, publisher, author, licenses, game system and
permalink) and `var/open5e/raw/<endpoint>/<document>.json` (`spells`, `magicitems`, `feats`; records sorted by key).
One request at a time with a 0.5 s pause (`--delay`), retries with a growing wait on 429/5xx/network errors
(honouring `Retry-After`), every page cached under `var/open5e/raw/.http/` so a re-run asks for nothing it has;
`--refresh` starts over. `/spells/` and `/feats/` are asked per document (`document__key`); `/magicitems/` ignores
that filter, so all of it is read and split by `document.key` here (every kind is checked by `document.key` anyway).
A listing whose records do not add up to the API's `count` is an error.

## What is taken

`common.py`: `INCLUDED` lists the documents in order of preference (it decides which copy of a name is kept),
`EXCLUDED` the ones left out (the SRDs, creature-only books, `core`, the icons). Task 4 removes a document from
`INCLUDED` when no verifiable OGL Section 15 is found for it. The license on a card: CC-BY-4.0 when the document has
it (dual-licensed included), else OGL-1.0a (else ORC). `url`: the record's page on open5e.com (`/spells/<key>`,
`/magic-items/<key>`, `/feats/<key>`). `authors`: the document's author as Open5e gives it, with `AUTHOR_FIXES`
(`map.py`) for its typos.

## map

Every fetched record gets exactly one outcome, counted per document and kind in `content/open5e/report.md`:

- **mapped** — in a batch. Before it is written, the record goes through the import command's own parser and the
  draft through homebrew's builder and dnd-sheet's contract (`contract/`), so a batch never holds a record the import
  would refuse for its shape. An English draft over half the import's size limit is refused too (Ukrainian takes two
  bytes a letter).
- **skipped (dnd-sheet)** — dnd-sheet's compendium has an entry of the same kind with the same normalised English
  name (accents, case, apostrophes and punctuation ignored). The names are pinned in `dnd_names/names.json` with the
  dnd-sheet commit (`python -m tools.open5e.dnd`), so the tools work without the sibling repo. A spell under its SRD
  name (`Arcane Hand`) counts as the handbook's (`Bigby's Hand`): `SRD_SPELL_NAMES` in `common.py`.
- **skipped (duplicate)** — another taken document has a mapped record with the same name; the document listed first
  in `INCLUDED` keeps it (`kp`, the Kobold Press compilation, is last). The reason says how alike the texts are and
  when level/school (type/rarity, prerequisite) differ — then it is likely a different entry, not a reprint.
- **unmappable** — the mapper cannot say it in homebrew's format (an unknown school, item category or rarity, no
  level, an unknown casting time, HTML it cannot convert, a draft the contract refuses): listed with the reason.

Batches: `content/open5e/<kind>/<document>-NNN.en.json` (`spell`, `item`, `feat`), 40 records each, sorted by
`source_key` (the Open5e key), UTF-8 with LF endings; the same input always gives the same bytes. The draft is the
editor's draft in English: `name_uk` and `text_uk` hold the English that the translation replaces, `name_en` stays.
A re-run deletes `*.en.json` files it no longer writes and never touches `*.uk.json`. Re-mapping after translation
has started can move records between batches (a new record shifts the rest of its document): compare by
`source_key`, not by file.

### Fields

Text is Open5e's Markdown (CRLF → LF, trailing spaces trimmed); the HTML some records carry (Spells That Don't Suck:
tables, headings, lists, bold/italic, quotes) becomes Markdown, any other tag makes the record unmappable.

Spells → `level`, `school` (the eight schools; anything else is unmappable), `ritual`, `concentration`,
`casting_time` (`1 action`, `1 bonus action`, `1 reaction, which you take when …` with the reaction's trigger,
`10 minutes`, …), `range` (`range_text`), `components` (`V, S, M (material)`; a material text is kept even where
Open5e's `material` flag is off), `duration` (`Concentration, up to 1 minute` for concentration spells), `classes`
(`srd_wizard` → `wizard`; other class keys dropped; none → null), `at_higher_levels` (`higher_level`; when a book
gives none, Open5e's per-level option texts as a list). Not copied: `target_type`, `target_count`, `range` (number),
`shape_*`, `saving_throw_ability`, `attack_roll`, `damage_roll`, `damage_types`, `material_cost`,
`material_consumed` and the options' numbers — Open5e's machine-readable restatement of the description, which is
kept whole.

Magic items → `item_type` (Open5e category), `rarity`, `magical: true`, `attunement`, and from the base weapon or
armor: `base_item`, `group` (`martial weapon`, `heavy armor`, …), `damage` (`1d8 piercing`), `properties`
(`Finesse, Thrown (range 20/60)`), `armor_class` (`ac_display`), `stealth` (`Disadvantage`), `strength` (`Str 13`);
`cost`/`weight` when not zero. An attunement condition (`by a wizard`) is appended to the text. Not copied: `size`
(Open5e gives every magic item `tiny`) and the weapon/armor property descriptions (the rules' glossary).

Feats → `prerequisite` (whole-italic `*…*` unwrapped, `N/A`/empty → null) and text = description + each benefit as a
list item. Open5e's `type` is `GENERAL` for all of them.

## Tests

`tests/tools/test_open5e_fetch.py` (a fake transport) and `tests/tools/test_open5e_map.py` (records recorded from the
API in `tests/tools/fixtures/open5e/`; edge cases are copies of them changed in the test). No test reaches the
network.
