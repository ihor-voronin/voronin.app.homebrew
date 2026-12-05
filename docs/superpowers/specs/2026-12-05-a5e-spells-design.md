# A5E spells (Adventurer's Guide, Dungeon Delver's Guide) and Gate Pass Gazette items — design

Owner decisions, 2026-12-04/05: after a survey of the A5E SRD chapters not yet taken, «Так, заклинання й предмети».
Taken: the A5E spells, the Dungeon Delver's Guide's new spells and the Gate Pass Gazette's magic items. Not taken
(built on A5E-only rules a 5e 2014 sheet lacks, or not a catalog kind): classes and archetypes (exertion, combat
traditions; Adept/Berserker/Herald/Marshal), the 11 combat traditions and their maneuvers, heritages/cultures/gifts
(A5E splits a 5e race in two; paragon gifts), destinies, the Gazette #0 lycanthrope feats (they rest on the bestiary's
lycanthropy rules; no creatures), the Extras' two wizard archetypes, mundane equipment, reward tables. Backgrounds in
these chapters are the ones already imported.

The same rule as the A5E items wave (2026-12-04): «дуплікати з незначними правками — не додаємо». A record whose English
name dnd-sheet (or an open record already taken) has is compared by mechanics with that record's English text;
the same mechanics → not taken; really different rules → its own record «<Name> (A5E)» / «<Назва dnd> (A5E)».

## What

1. **A5E Adventurer's Guide spells (Open5e `a5e-ag`).** 371 fetched; 55 imported in wave 1; 316 skipped by name only
   («dnd-sheet has a spell named …»), never compared. Now each of the 316 is compared with dnd-sheet's English text of
   that spell (`../dnd-sheet/content/compendium/*/spell.jsonl`, read-only, in memory only, nothing written):
   - spell mechanics: level, school, casting time, range/area, components (material cost/consumed), duration,
     concentration, ritual, saving throw / attack, damage and healing dice, targets, conditions, effects named, and the
     higher-levels scaling. Wording, flavour, A5E's «rare spell» flag and A5E's own class lists do not count;
   - a difference only in A5E's names for exhaustion (fatigue, strife) or A5E-only riders a 5e sheet cannot carry
     (expertise die stated as such where 5e has the same bonus) is minor → near-duplicate;
   - borderline decisions are read by hand (`REVIEWED`, as in `tools/a5esrd/dedupe.py`), with the reason recorded.
   Taken ones go through the Open5e mapper as «<Name> (A5E)» (like A5E backgrounds, `A5E_RENAMED_SUFFIX`), classes as
   the 55 got them (v1 `a5e` class line → dnd classes), in new batches `spell/a5e-ag-003…` (batch membership stable).
   Every decision listed in `content/open5e/spell/a5e-ag-dedupe.md` (names and reasons only).
2. **Dungeon Delver's Guide spells (13, A5E SRD «Exploring the Dungeon» PDF).** Not in Open5e. Parsed from the PDF
   (`https://a5esrd.com/s/A5E-SRD-DDG-1-Player-Options.pdf`, cached in `var/a5esrd/raw/`), classes from the book's
   own spell lists (5e class names), same-name check as above. Document `a5e-ddg` (license page exists).
3. **Gate Pass Gazette magic items (~15, issues 1–3).** Parsed from `GPG-Issue-1..3-SRD.pdf` with the items parser
   (`tools/a5esrd`), same-name check as above, effects overlays like the other items. Document `a5e-gpg` (license page
   exists). Monsters, traps, adventures, archetypes, equipment in those issues are not taken.

## Source and license

CC BY 4.0, EN Publishing, attribution as in `translation/licenses/a5e-ag.md` / `a5e-ddg.md` / `a5e-gpg.md`; the
license pages gain a line that some records come from the A5E SRD PDFs at a5esrd.com, translated and adapted.
Raw PDFs stay git-ignored in `var/a5esrd/raw/`.

## How

- Batch ownership: the Open5e mapper owns `a5e-ddg`/`a5e-gpg` backgrounds; the parsed spells/items of the same
  documents are written by `tools.a5esrd`. Ownership becomes per (kind, document) so neither tool removes the other's
  batches (today `PARSED_DOCUMENTS` is per document).
- The dedupe module generalises from items to spells (shared mechanics reader; spell fields compared as fields, not
  only through the text).
- Translation (translation/BRIEF.md), full editor review against the English, terms report clean; «(A5E)» names =
  dnd's Ukrainian name + « (A5E)». Spells carry no effects overlays (as before); items get overlays (BRIEF-effects,
  proposer + independent reviewer).
- Import order: spells before items.

## Left to the builder
Batch sizes (40), parser details for the DDG spell blocks and the Gazette items, how hand rulings are stored.
