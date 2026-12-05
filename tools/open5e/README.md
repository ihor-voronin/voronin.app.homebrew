# Open5e import tools

Offline tools that take open-licensed spells, magic items, feats, backgrounds, species and subclasses from the [Open5e
API](https://api.open5e.com/v2/) and turn them into the English batch files the translation starts from. The translated
batches are applied on the server with `python -m homebrew.imports.open5e apply` (see the repo README). Design:
`docs/superpowers/specs/2026-11-30-open5e-import-design.md`.

Run everything from the repo root:

```sh
uv run python -m tools.open5e.fetch            # API → var/open5e/raw/ (git-ignored cache)
uv run python -m tools.open5e.map              # raw → content/open5e/<kind>/<document>-NNN.en.json + report.md
uv run python -m tools.a5esrd.spell_fill     # the A5E SRD's spell chapter → tools/open5e/a5e_spell_fill.json (then:)
uv run python -m tools.a5esrd.spell_dedupe --dnd-sheet ../dnd-sheet  # re-decide the A5E spells dnd-sheet has a name of (then map)
uv run python -m tools.open5e.dnd              # re-pin dnd-sheet's names (../dnd-sheet's contract/dnd-reference.json), then map again
uv run python -m tools.open5e.check FILE.uk.json   # a translated batch against its English one (translation/BRIEF.md)
uv run python -m tools.open5e.terms_report        # content/open5e/terms-report.md from translation/terms-homebrew.yml
```

## fetch

Writes `var/open5e/raw/documents.json` (each taken document's title, publisher, author, licenses, game system and
permalink) and `var/open5e/raw/<endpoint>/<document>.json` (`spells`, `magicitems`, `feats`, `backgrounds`,
`species`, `classes`; records sorted by key), and for `deepm`, `toh`, `a5e-ag`, `deepmx`, `wz` and `kp` Open5e v1's
spells of the same book (`V1_DOCUMENTS` in `common.py`: v1 `dmag`, `toh`, `a5e`, `dmag-e`, `warlock`, `kp`) as
`var/open5e/raw/v1/spells/<document>.json` (sorted by slug).
One request at a time with a 0.5 s pause (`--delay`), retries with a growing wait on 429/5xx/network errors
(honouring `Retry-After`), every page cached under `var/open5e/raw/.http/` so a re-run asks for nothing it has;
`--refresh` starts over. Every endpoint but `/magicitems/` is asked per document (`document__key`); `/magicitems/`
ignores that filter, so all of it is read and split by `document.key` here (every kind is checked by `document.key`
anyway).
A listing whose records do not add up to the API's `count` is an error.

## What is taken

`common.py`: `INCLUDED` lists the documents in order of preference (it decides which copy of a name is kept),
`EXCLUDED` the ones left out (the SRDs, creature-only books, `core`, the icons) and `NO_NOTICE` the open documents
left out because their license notice could not be verified or, with it verified, nothing of them fits dnd-sheet
(`open5e-2024` — none; `bfrd` — its license is ORC (v0.2), but Open5e has no spells, items or feats of it and its
lineages and classes are Black Flag's own system; checked again 2026-12-04). Their English batches would be in
`content/open5e/_excluded/`, never applied. `deepmx` (Deep Magic Extended), `wz` (Warlock Zine, Open5e v1's «Warlock
Archives») and `kp` (Kobold Press Compilation), left out in Task 4 because Open5e's only notice for them is «© Open
Design LLC» (no title or year), are taken since the owner's decision of 2026-12-04 («так, перший шлях, імпортуй»; «тільки
глянь щоб не було дуплікатів у нас») with that notice exactly as Open5e publishes it; they are listed after every
other taken book, `kp` (a compilation) last, so a name they share with a book taken before stays that book's. Every document in `INCLUDED` has its notice in
`translation/licenses/<document>.md` (OGL Section 15 verbatim, or the CC-BY attribution, with the URL it came from)
and the full OGL in `translation/licenses/OGL-1.0a.md`; a test holds the batches to them. The license on a card:
CC-BY-4.0 when the document has it (dual-licensed included), else OGL-1.0a (else ORC). `url`: the record's page on
open5e.com (`/spells/<key>`, `/magic-items/<key>`, `/feats/<key>`). `authors`: the document's author as Open5e gives
it, or `AUTHORS` (`common.py`) where the document's own notice says otherwise (Open5e's typos and placeholders), or
the owner decided (2026-12-04: `wz` «Wolfgang Baur and others» for Open5e's «Woflgang Baur, others.»; none for
`deepmx`'s «Not sure.» and `kp`'s «Various»: an empty `authors`, which the card leaves out).

## map

Every fetched record gets exactly one outcome, counted per document and kind in `content/open5e/report.md`:

- **mapped** — in a batch. Before it is written, the record goes through the import command's own parser and the
  draft through homebrew's builder and dnd-sheet's contract (`contract/`), so a batch never holds a record the import
  would refuse for its shape. An English draft over half the import's size limit is refused too (Ukrainian takes two
  bytes a letter).
- **skipped (dnd-sheet)** — dnd-sheet's compendium has an entry of the same kind with the same normalised English
  name (accents, case, apostrophes and punctuation ignored; also with the spaces removed, so `Eye bite` is
  `Eyebite`). The names are pinned in `dnd_names/names.json` with the dnd-sheet commit (`python -m tools.open5e.dnd`:
  spells, items, feats and backgrounds from dnd's `contract/dnd-reference.json`, not encrypted), so the
  tools work without the sibling repo. A spell under its SRD name (`Arcane Hand`) counts as the handbook's
  (`Bigby's Hand`): `SRD_SPELL_NAMES` in `common.py`. Exceptions: `SAME_NAME_AS_DND` in `common.py` lists records that
  share a dnd-sheet name but are other things (vom's Feather Token and Spider Staff); they are imported and the
  report lists them, so the translation keeps their own name instead of dnd-sheet's.
  A5E's Adventurer's Guide spells (`a5e-ag`, owner's rule 2026-12-05 «дуплікати з незначними правками — не
  додаємо») follow `tools/open5e/a5e_spells.json` (`A5E_SPELL_DECISIONS`: Open5e key → `name`, `take`, `reason`;
  written by `python -m tools.a5esrd.spell_dedupe`, which compares each with dnd-sheet's English text by mechanics,
  every one ruled by hand; see `tools/a5esrd/README.md`): one whose rules differ is **mapped** as «<Name> (A5E)»
  (`A5E_RENAMED_SUFFIX`, like the A5E backgrounds; the source key stays Open5e's) with a note in the report's
  «Imported although the name is shared»; one the list skips stays here with the list's reason after dnd-sheet's
  name; one the list does not name stays here as before, with a warning. The list is committed, so the mapper needs
  no dnd-sheet checkout. Taken on 2026-12-05: 145 of the 316; re-decided the same day with the records completed
  from the A5E SRD (below), the book's corrections, and a range-only or material-price-only difference ruled
  minor (`RANGE_IS_MINOR`, `MATERIAL_PRICE_IS_MINOR`): 125 (`spell/a5e-ag-003` … `-006`; the 55 of wave 1 keep
  `a5e-ag-001`, `-002`).
  The `a5e-ag` spells are **completed from the A5E SRD's spell chapter** (`tools/open5e/a5e_spell_fill.json`,
  `A5E_SPELL_FILL`, written by `python -m tools.a5esrd.spell_fill` from the cached `a5e_srd_11.pdf`; owner-side ruling
  2026-12-05): Open5e's records leave out the Target, Area and Saving Throw lines and every material's text, cost and
  consumption. `with_pdf_fill` puts the lines at the head of the text as bold run-ins, one a line
  (`header_paragraph`: «**Target:** …», «**Area:** …», «**Saving Throw:** …»), and, where Open5e has a material
  component, the PDF's text, cost and consumption into the record's material fields (the components as for any
  document). A spell neither v2 nor v1 gives classes takes the PDF's (`classes_from` «a5e srd», the report's column).
  Where the book and Open5e disagree on a rule, the book wins (controller's ruling 2026-12-05): its casting time
  (in its words where Open5e has no key for it: `BOOK_CASTING`), range, duration and component letters; its rules
  text where Open5e's lacks a rule (read by hand); its tables and the conjured creatures' stat blocks Open5e's text
  lacks, after the text. A text worded otherwise stays Open5e's; the book's rare versions are left out, as Open5e
  leaves them out. `content/open5e/spell/a5e-ag-pdf.md` lists what was taken and what was kept, with why.
- **skipped (duplicate)** — a reprint: another taken document has a mapped record with the same name (same keys as
  above), a text at least 80% alike (`REPRINT_RATIO`, `difflib`) and the same key facts (level and school, type and
  rarity, or prerequisite). The document listed first in `INCLUDED` keeps it (the original books before the reference
  documents). Same-name records that differ are all imported and listed in the report as «same name, different content».
- **held out** — it maps, but `HELD_OUT` (`common.py`) keeps it out of the batches until the owner decides (e.g. the
  same name as another taken record with other content). Listed with the reason; a test fails when a `HELD_OUT` key
  is not held out. None now: Tome of Heroes' Circle of Bees, Mercy Domain and Portal Domain, which name Warlock Zine's
  spells, were held for a day and are taken (owner's decision 2026-12-04) into `subclass/toh-008`.
- **unmappable** — the mapper cannot say it in homebrew's format (an unknown school, item category or rarity, no
  level, an unknown casting time, HTML it cannot convert, a draft the contract refuses): listed with the reason.

Batches: `content/open5e/<kind>/<document>-NNN.en.json` (`spell`, `item`, `feat`), 40 records each, sorted by
`source_key` (the Open5e key), UTF-8 with LF endings; the same input always gives the same bytes. The draft is the
editor's draft in English: `name_uk` and `text_uk` hold the English that the translation replaces, `name_en` stays.
A re-run never moves a record between batches (since 2026-12-04, `write_batches`), because a batch may be translated:
a record already in a `<document>-NNN.en.json` is written to that file again, one no longer mapped leaves it (a file
left empty is deleted), and a new record goes to new files after the document's last one (Tome of Heroes' three
subclasses taken on 2026-12-04 are `subclass/toh-008`, though they sort between `toh-001`'s records). So a fresh run
(no batches yet) gives the plain sorted split, and a re-run over its own output the same bytes. It deletes `*.en.json`
files it no longer writes and never touches `*.uk.json`, nor the batches of `PARSED_BATCHES` (`common.py`: per kind and
document, the batches `tools/a5esrd` writes from the A5E SRD's PDFs: `item/a5e-tt-*`, `spell/a5e-ddg-*`,
`item/a5e-gpg-*`; the DDG's and the Gazette's backgrounds stay this mapper's; `write_batches`' `owned`, and a run
refuses a record of a batch it does not own).

### Fields

Text is Open5e's Markdown (CRLF → LF, trailing spaces trimmed); the HTML some records carry (9 Spells That Don't Suck
spells: 3 in the description, 6 in the higher-levels text; tables, headings, lists, bold/italic, quotes) becomes
Markdown, any other tag makes the record unmappable.

Spells → `level`, `school` (the eight schools; Open5e's «transformation» of A5E's Haste is transmutation, `SCHOOL_FIXES`;
anything else is unmappable), `ritual`, `concentration`, `casting_time`
(`1 action`, `1 bonus action`, `1 reaction, which you take when …` with the reaction's trigger, `10 minutes`, …),
`range` (`range_text`), `components` (`V, S, M (material)`; a material text is kept even where Open5e's `material` flag
is off; Open5e's `material_cost` and `material_consumed` are added in the book's words, `worth at least 50 gp`, `which
the spell consumes`, where the material text does not say them already), `duration` (`Concentration, up to 1 minute` for
concentration spells), `classes` (`srd_wizard` → `wizard`; other class keys dropped; where v2 lists none, Open5e
v1's `dnd_class` of the spell with the same name, level and school in the same book (a v1 list holding under 90%
of a v2 book's spells by name and level stops the run; a spell v1 does not match gets a remark), `Sorceror` read as sorcerer, A5E's Herald
as the Paladin (`CLASS_COUNTERPARTS`, owner-side ruling 2026-12-05: the Herald is A5E's paladin; Adept, Berserker and
Marshal cast no spells), a word naming no dnd-sheet class (Anti-Paladin) reported, not taken; none → null; where v2 lists classes without Paladin and v1's `dnd_class` names it, Paladin is added, no other v1 class: v2's lists come from a v1 field with no paladin list), `at_higher_levels`
(`higher_level`; when a book gives none, Open5e's per-level option texts as a list). Not copied: `target_type`,
`target_count`, `range` (number), `shape_*`, `saving_throw_ability`, `attack_roll`, `damage_roll`, `damage_types` and
the options' numbers — Open5e's machine-readable restatement of the description, which is kept whole.

Magic items → `item_type` (Open5e category), `rarity`, `magical: true`, `attunement`, and from the base weapon or
armor: `base_item`, `group` (`martial weapon`, `heavy armor`, …), `damage` (`1d8 piercing`), `properties`
(`Finesse, Thrown (range 20/60)`), `armor_class` (`ac_display`), `stealth` (`Disadvantage`), `strength` (`Str 13`);
`cost`/`weight` when not zero. An attunement condition (`by a wizard`) is appended to the text. Not copied: `size`
(Open5e gives every magic item `tiny`) and the weapon/armor property descriptions (the rules' glossary).

Feats → `prerequisite` (whole-italic `*…*` unwrapped, `N/A`/empty → null) and text = description + the benefits as one
list (an item per benefit). Open5e's `type` is `GENERAL` for all of them.

### Wave 3: backgrounds

`/backgrounds/` → `background`, 20 records a batch, `url` `https://open5e.com/backgrounds/<key>`. Open5e types each
benefit; `tools/open5e/backgrounds.py` (`read_benefits`, shared with the effects parser) reads the
`skill_proficiency`, `tool_proficiency`, `language`, `ability_score` and `equipment` ones whole or not at all.

- `mechanics` has exactly dnd-sheet's `required_background` fields: `name_en`, `source_id` (the document key; the
  builder writes `homebrew`), `edition` `classic`, the named skills, tools and languages (dnd's keys), `skill_any`,
  `tools_any`, `languages_any_standard`, `feature` (the `feature` benefit's name; none → null, A5E's Acolyte) and
  `starting_equipment` in dnd's shape (dnd 2a1ff49: `{"_": […]}`, `{"a": …, "b": …}` picks; `item`,
  `equipment_type`, `special`, `money`). A `special` and an `equipment_type` with `except` carry `text_uk` (dnd
  translates no homebrew line): the mapper writes the English there, as in `name_uk` / `text_uk`; the translation
  writes the Ukrainian. `data` is `{"feature": …}`.
- A language pick the book hints at is dnd's hinted pick (dnd 528a87b `languages_custom_any`, written right after
  `languages_any_standard` only when there is one): `{count, text_uk, text_en}`, the book's words the hint (the
  English in `text_uk` too, the translation writes the Ukrainian; a hint over 60 characters is not cut: the benefit
  is unread). «Any six (three of them no longer spoken)» → six «any six languages, three of them no longer spoken»;
  «Two of your choice, one of which is the spirit's native language» → `languages_any_standard` 1 and one «the
  spirit's native language»; «One language of your choice, typically your adopted parents' language (if any)» → one
  with that hint. A plain «N of your choice» stays `languages_any_standard` (a standard language or the player's own
  text on dnd's sheet).
- A choice the book narrows (`either Insight or Persuasion`, `one type of artisan's tools`, A5E's «any skill» from
  its 20) and A5E's ability increase are no fields: they are effects, which `tools.effects.parse` reads back from the
  text (`proficiency` grants `choose` from exactly the book's list, never a language; `ability` bonuses,
  A5E's «one other ability score» a `choose` from the other five). `tools.effects.check` refuses a proficiency choice
  its benefit lines don't say. A background with nothing narrowed has no overlay record.
- Text: Open5e's `desc`, then every benefit (the read ones and the rest: feature, suggested characteristics,
  connections, adventures and advancement) as `**<Open5e's benefit name>:** <desc>` in Open5e's order, then, when
  something is narrowed or increased, one line `**Choice by the book:** <what>` (the reader's words). The effects
  parser maps the headings back to benefit types, so they stay Open5e's.
- Unmappable: no benefit of the read types (`no benefits`: Tal'dorei's Fate-Touched has only its feature), or a
  benefit text the reader cannot read whole (`benefit not read: «…»`) that no `BACKGROUND_FIXES` entry covers.
- `BACKGROUND_FIXES` (`backgrounds.py`, applied by `apply_fixes`, which the mapper and the effects tools both call):
  hand readings by source key that replace named fields of the reading, each checked against the benefit text and
  naming only dnd's items (A5E Acolyte's holy symbol: an amulet or a reliquary; Trophy Hunter's donkey or mule and bit
  and bridle; Elemental Warden's hunting gear: a shortbow and 20 arrows, or a hunting trap; Farmer's mule with
  saddlebags: a mule and dnd's saddlebags).
- A dnd-sheet background name skips the record, except in an A5E document (`a5e-*`): A5E's Acolyte, Charlatan,
  Criminal, … are other backgrounds, mapped as «<Name> (A5E)» (`A5E_RENAMED_SUFFIX`; `name_en`, `name_uk` and the
  mechanics' `name_en`) and listed in the report with a note. Reprints are settled as for the other kinds (facts: the
  feature): Open5e's Scoundrel is Tome of Heroes'.
- The contract check holds every mapped background to dnd's 2a1ff49 contract: Culture, Engineering and Thieves'
  Cant are dnd's keys (A5E's Noble: `culture`), and `starting_equipment` is checked as dnd reads it.

### Wave 2: species, subclasses, classes

`/classes/` holds both: a record with `subclass_of` is a `subclass`, one without a `class`. Batches: species 20
records a file, subclasses 10, classes 1. A record whose parent is another Open5e record of this run (a subspecies of
a book species, a subclass of A5E's Marshal) carries `parent_key` (that record's Open5e key); the import resolves it
to `homebrew/<category>/<id>` (a subspecies' `subrace_of`, a subclass' `data.class`). A parent not imported takes its
children along (`unmappable`, «its parent … is not imported»). Before a batch is written the record is checked as the
import will take it (`as_imported`: parent and spell refs resolved), a subspecies built merged with its parent as the
builder merges it (its parent of this run as that one builds, version 1; dnd's own species from the pinned copy).

Skipped as dnd-sheet's (`skipped-dnd`): Open5e Originals (a description opening with «*… Compare to the core book's
…*»: open re-creations of core subclasses), `DND_HAS` (Stoor Halfling = Stout Halfling), `DND_PEOPLE` (Tome of
Heroes' Minotaur and Drow with their subspecies), and an English name dnd-sheet shows for a species or subclass (the
pinned dnd reference, `homebrew.authoring.domain.dnd_reference`).

Species → the species' own numbers, each from one anchored phrase of a trait: `Your Dexterity score increases by 2` (and
choices: `Your Strength or Dexterity score…`, `you can choose to increase either your Wisdom or Charisma score by 1`,
`Two different ability scores of your choice increase by 1`, `…, other than Constitution, …`; a number of the «Ability
Score Increase» trait left unread makes the species unmappable), `walking speed of|is N feet`, `Your size is Medium`,
darkvision `within N feet` in one sentence (in a «… Darkvision» trait: `see in dim light within N feet`), `proficiency
in the X (and Y) skill(s)` (a fragment that is no skill: unmappable), the «Languages» trait's `You can speak(, read, and
write) Common and Elvish` (single-word languages: dnd's keys, and a name dnd has no key for — Erina, Mushroomfolk — the
species' own language, `languages_custom` `{name_en, name_uk}` with the English in `name_uk` (dnd 528a87b, right after
`languages_any_standard`, only when there is one); `one other language of your choice` / `one extra language` →
`languages_any_standard`; `your choice of …`, `either …`, `one of the following …` stay text, an effect's `choose` in
the overlay; any other fragment, or no such phrase, unmappable), unconditional `You have resistance to|against X damage
(and Y damage)` (a sentence with `while`, `when`, `if`, … stays text; any other resistance wording unmappable).
Typographic apostrophes count as `'`. Anything else stays text.
`mechanics` has exactly dnd-sheet's `required_species` fields (without what the builder writes), with dnd-sheet's
conventions (`dex`, `size: ["medium"]`, lowercase languages); `data` the compendium's `ability_increases`, `size`,
`speed`, `subrace_of` (null: a subspecies' parent is `parent_key`). A subspecies holds only its own numbers (`size: []`,
`speed: null` when its traits state none). A base species with no size or no walking speed is unmappable (Open5e lost
them for Mushroomfolk: «determined by its subrace», which its subraces never state); `SPECIES_DEFAULTS` gives Darakhul,
Gearforged and Mushroomfolk Open5e's own size and speed (owner decision 2026-12-01), Gearforged its own language Machine
Speech, and Darakhul and Gearforged the language left to the subrace as a hinted pick (`languages_custom_any`) with the
book's words, which must be in the species' text. A child whose parent ends up not imported (also after the last reprint
check) is not imported either.
Every trait is in the text as `**Name.** text`, except one with an anchored limited use, which is a feature at level
1.

Uses (species traits and subclass features), only from anchored phrases: `a number of times equal to your proficiency
bonus` → `proficiency_bonus`, `… equal to your Wisdom modifier (minimum of once)` → `wis_mod`, each with its `regain
… expended uses when you finish a long|short or long rest`; `Once you use this feature|trait, you can't use it again
until you finish a short or long|long rest` → 1. None, or two of them, → no uses (the text says it).

Subclasses → `data.class` (`srd_cleric`, `srd-2024_wizard` → `cleric`, `wizard`, a class dnd-sheet has; a book class:
null and `parent_key`), `data.level` (the lowest feature level), a feature per level a feature is gained at (in level
order), a feature with no level (tenets, «Oath Spells», restrictions) as `### Name` in the text. `data.subclass_spells`
from the table of a feature named «… Domain Spells», «Oath Spells», «Circle Spells», «… Spells (table)» (`prepared`)
or «Expanded Spell List» (`expanded`): one level column (a warlock patron's by spell level 1st–5th is given at warlock
level 2n − 1) and one column of comma-separated spells (notes in parentheses stay text). A spell is `{"name_en"}`
when dnd-sheet has it (its SRD name too), else `{"open5e": <source_key>}` of this run's mapped wave-1 spell of that
English name (a name with its spaces removed that two spells share is no ref); neither (or wave 1 has the name
twice), a table of more columns or a row not read → unmappable. Any other feature whose table is a readable `… Level |
… Spells` list is a spell list too (`prepared`: a ranger's «Grove Warden Magic», «Tenets of Justice» carrying the
oath's table; its prose stays text); one headed so but not readable stays text and the report lists it under
«Imported with a remark».

Classes → never guessed: Open5e has no multiclass requirements and gives starting equipment as prose, so a class
(A5E's Marshal, whose saves also differ between its data and its text) is unmappable, and its subclasses with it.

## Tests

`tests/tools/test_open5e_fetch.py` (a fake transport) and `tests/tools/test_open5e_map.py` (records recorded from the
API in `tests/tools/fixtures/open5e/` and `tests/tools/fixtures/open5e_backgrounds.json`; edge cases are copies of
them changed in the test); `tests/tools/test_open5e_backgrounds.py` for the benefit reader. No test reaches the
network.

## Translation and check

The translation kit is `translation/`: byte copies of dnd-sheet's translation rules, glossary and name layers
(`SOURCE` names the dnd-sheet commit; a test compares them with `../dnd-sheet` when it is there), homebrew's
corrections to those names `names-override.yml` (dnd-sheet's «Палочка …» → «Паличка …»; a test fails when a re-pin
changes the name an override corrects), homebrew's Russianism list `avoid-homebrew.yml`, the translators' brief
`BRIEF.md` and the license notices `licenses/`. A translator writes `content/open5e/<kind>/<document>-NNN.uk.json`
next to the English batch and runs

```sh
uv run python -m tools.open5e.check content/open5e/<kind>/<document>-NNN.uk.json [--en ENGLISH.en.json]
```

which prints `<source_key>: <reason>` per problem and exits 1, or `<file>: записів N, зауважень немає` and 0 (every path
is checked for its English batch first: a usage error exits 2 before anything is printed). The reviewed exceptions in
`content/open5e/check-waivers.yml` (`--waivers` for another file; a usage error when it is missing or an entry lacks
`source_key` or `problem`) apply as in the gate test: a waived problem is printed with «(виняток з check-waivers.yml)»
and counted as `винятків N`, not as a problem; a waiver of a record the run checked that matches nothing is printed as
stale (`виняток нічого не знаходить`) and exits 1, so `uv run python -m tools.open5e.check content/open5e/*/*.uk.json`
exits 0 on the committed batches. It checks: records matched by
`source_key` (missing, extra, repeated); fields (missing, extra, a non-text field or `name_en` changed); and per text:
empty; dice and numbers counted both ways (none lost, none added; thousands separators dropped, ordinals compared by
their number, `3rd` = `3-го`); Markdown link targets (counted) and shape (paragraphs, list items, table rows and their
`|` counts, headings, `**`, single `*`); Latin-letter words (dice and links aside; a Roman numeral only where the
English field has it, none in `components`); the glossary's `avoid` patterns and homebrew's (any case), a match inside a
multi-word dnd-sheet name in any case form allowed; the apostrophe `’`; each paragraph of 80+ characters at 60–180% of
the English; the sentence count within ±15% (at least one) of the English; `name_uk` without parentheses (an A5E
background renamed «<Name> (A5E)» keeps that suffix, and only it) and equal to dnd-sheet's (overridden) name for a name
dnd-sheet has (`SAME_NAME_AS_DND` aside); for a species, subclass, spell, item, feat or background, no `name-clash`: its
Ukrainian name (case, apostrophes, spaces ignored) is not one dnd-sheet shows, nor another record's of the batch or of
the other `*.uk.json` next to it; a feature's name and text translated, its level and uses unchanged; every species
mechanics number in the English text; for a background, its equipment unchanged but the entries' `text_uk` (English in
the `.en.json`: `не перекладено` while it still is, or has no Ukrainian letter; the number rules apply), its feature
name (`data.feature` = `mechanics.feature`) translated and heading its paragraph (`**<name>:**`); for a species or
background, its own languages (dnd 528a87b) unchanged but `languages_custom[].name_uk` and
`languages_custom_any[].text_uk`, translated like the equipment's `text_uk` (`name_en`, `text_en`, `count` byte for
byte); `**Choice by the book:**` written `**Вибір за книгою:**`, never dropped nor added. Tests:
`tests/tools/test_check.py` (a test per rule, correct Ukrainian that must pass, the pinned files and overrides, the
licenses, the brief's examples).

Apply only the `*.uk.json` files: `content/open5e` as a whole also holds the English batches and `_excluded/`.

## Terms report

```sh
uv run python -m tools.open5e.terms_report               # writes content/open5e/terms-report.md
uv run python -m tools.open5e.terms_report --referenced  # refreshes dnd_spells[*].referenced in the table
```

`content/open5e/terms-report.md` says, per entry of `translation/terms-homebrew.yml` (`terms`, `spells`,
`dnd_spells`), how many records count, how often the canon already stands in them and how often each variant still
does, in which word forms and batches; a table of the largest differences on top, the terms without one after, and
the hand-written notes `translation/terms-report-notes.md` appended verbatim (edit them there, never in the report).
The same files give the same bytes; regenerate after a batch, the table or the notes change
(`test_the_committed_report_is_current` in `tests/tools/test_terms_report.py`, run in CI, fails on a stale report). The
rules:

- A record counts for a term only if its English text (the fields `check.py` reads as text, `record_texts`) has the
  term's `en`: split at `;` and ` / `, a parenthesis dropped (one holding `;` gives more alternatives), whole words,
  an English plural or possessive allowed. A capitalised word only capitalised (`Small` the size, `Insight` the
  skill), a lower-case one in any case; `weapons_armor`, `srd_items` and the spells in any case (the texts write them
  in lower case).
- A Ukrainian lemma (canon or variant) is matched by `check.name_pattern` word by word: the word's stem (the lemma
  without its nominative ending, `-ий`, `-а`, `-я`, `-і`, …) and any Ukrainian inflection ending (`ENDINGS`), whole
  words, any case. A lemma in an oblique form (`закляттів`) keeps its letters; a noun in `-ість` matches only its own
  forms (`невразливості`, not `невразлива`); a doubled consonant before `-я` also the genitive plural (`заклять`).
  Where two lemmas match the same text, the longer match wins, and of the same span the lemma closer to what is
  written (`Плану Тіней` is the canon «План Тіней», `Плану Тіні` the variant).
- `context` is honoured the way the checker honours dnd-sheet's names: a variant inside a phrase the context quotes
  as right («Прозріння свічки»), in any case form, is not counted for replacement but as «лишено за context». A
  quote that is only the variant, or one followed by `→` (a wrong example and its fix), allows nothing.

`--referenced` rewrites only the `referenced:` lines of `dnd_spells` (every other byte of the table stays), prints
the counts that changed and the dnd spells (`translation/names/spells.json`) the batches mention that the table does
not list. A mention is the spell's English name, or its SRD name (`SRD_SPELL_NAMES`: «floating disk» is Tenser's), in
an English text, only where it reads as the spell: in italics or starred (`*magic weapon*`, `_mass heal_`), as a link,
before «spell», «cantrip», «(N charges)» (`frostbite* (5 charges)` too) or «(DC …», after «cast» or «successful», as a
name of «A or B spell» («a true resurrection or wish spell»; a school, «a divination or transmutation spell», is none)
or of «A, B, or similar magic», or as a whole item of a list of spells up to its clause's end — after «cast» («cast
cure wounds, lesser restoration, or protection from poison»), «spells …:» («the following spells: daylight, bless, …»)
and «spells like»; a name of two words or more also after «such as» and «enchanted with», in title case as dnd writes it (`Magic Weapon`; not inside a longer
capitalised name, «Mass Faerie Fire», «Conjure Fey Hound») and in sentence case at a sentence's start before a verb
(«Remove curse functions …»). A plain phrase is no mention: «this magic weapon», «the plant growth» are not the
spells. Tests: `tests/tools/test_terms_report.py` on the fixture `tests/tools/fixtures/terms_report/`.
