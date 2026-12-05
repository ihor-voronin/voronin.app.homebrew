# A5E SRD magic items

Offline tool that turns Level Up: Advanced 5th Edition's magic items (the A5E System Reference Document's chapter
«Enchanted Gear», «Trials & Treasures») into English item batches, the way `tools/open5e` turns Open5e's records into
them. Open5e has none of A5E's magic items, so they come from the SRD's PDF. Design:
`docs/superpowers/specs/2026-12-04-a5e-items-design.md`.

```sh
uv run python -m tools.a5esrd.map [--pdf var/a5esrd/raw/a5e_srd_18_enchanted_items.pdf] [--dnd-sheet ../dnd-sheet]
```

It also reads the A5E SRD's spells and the Gate Pass Gazette's magic items (design:
`docs/superpowers/specs/2026-12-05-a5e-spells-design.md`). Everything it writes, regenerated from the cached PDFs
(`var/a5esrd/raw/`), Open5e's fetched records (`var/open5e/raw/`) and a dnd-sheet checkout (read-only), in this order;
the same inputs give the same bytes:

```sh
uv run python -m tools.a5esrd.spell_fill                              # chapter 11 → tools/open5e/a5e_spell_fill.json, spell/a5e-ag-pdf.md
uv run python -m tools.a5esrd.spell_dedupe --dnd-sheet ../dnd-sheet   # tools/open5e/a5e_spells.json, spell/a5e-ag-dedupe.md, spell/a5e-ddg-NNN.en.json
uv run python -m tools.open5e.map                                     # the a5e-ag spells (completed) and every Open5e batch
uv run python -m tools.a5esrd.map --dnd-sheet ../dnd-sheet            # item/a5e-tt-NNN, item/a5e-gpg-NNN and their dedupe reports
```

Batch ownership is per kind and document (`PARSED_BATCHES`, `tools/open5e/common.py`): this tool writes
`item/a5e-tt-*`, `spell/a5e-ddg-*` and `item/a5e-gpg-*` and removes none but its own stale ones; the Open5e mapper
writes everything else (the DDG's and the Gazette's backgrounds included) and never touches these
(`write_batches(…, owned=…)`; a run refuses a record of a batch it does not own).

Input: the cached PDF (`var/a5esrd/raw/`, git-ignored; download
https://a5esrd.com/s/a5e_srd_18_enchanted_items.pdf there when it is missing) and a dnd-sheet checkout (read-only: its
English item texts, for the same-name comparison). Output: `content/open5e/item/a5e-tt-NNN.en.json` and
`content/open5e/item/a5e-tt-dedupe.md`. The same inputs give the same bytes. `pdfplumber` is a dev dependency only.

## Parsing (`pdf.py`, `parse.py`)

`pdf.py` reads each page as two columns (split at x 306; text from x 72 and x 324), top to bottom in bands cut by
tables spanning both columns, and gives lines (words with their font: bold, italic, regular; the column, the indent
from the column's edge, the size) and tables (pdfplumber's `find_tables`: the book draws every cell as a filled
rectangle; cell words joined back where a narrow cell cut them: `LEVE` / `R`, `98–10` / `0`, `52,50` / `0 gp`,
`Defendin` / `g Drum`, `Legend` / `-ary`; a unit after a number stays a word: `150,000` / `gp`). The running footer is
dropped. A style that changes inside a word (`th` / `*e Veil of Fate*`) keeps the word's first one.

`parse.py` (pure, tested on hand-made lines):

- **Chapters** are the 20/26-point headings. An **item** is a 16-point name (wrapped lines and a wrap into the next
  column joined; one 14-point name, «Orb of Dragonkind», too) followed by an italic **type line**, then an optional
  «Crafting Component(s)/Materials:» line, then the rules text up to the next name or chapter. A name-size heading
  without a type line is a chapter introduction's section before the chapter's first item (not an item: listed in the
  report) and a sub-heading (`### `) inside an item, as are the 14-point headings («Legends and Lore»).
- **Type line** → `item_type` (Open5e's categories; «Armor (shield)» is a `shield`; the book's slips «Wondrous»,
  «Wondrous items», «Wondrous iItem» read), the parenthesis → `base_item` («any sword», «full plate», «patron token»,
  «charm»), `rarity` (several rarities → `varies`, the type line's words then open the text in italics), `attunement`
  and its condition (appended to the text as `*Requires attunement by …*`, as the Open5e mapper does), `cost` in the
  book's words without «cost» («1,000 gp», «300 gp each», «varies»). A type line naming no known type is refused (one
  item: «Humour Realignment Transfiguration», «Varies, common»).
- **Paragraphs** follow the indents: a first line indented ~7 points opens one; a line ending mid-sentence goes on;
  a bold run-in heading («**Cursed.**», a stat line «**Armor Class** 20») opens one, except a bold word going on a
  sentence in lower case («… as a» / «**zombie** after …»); an indented block's next lines hang at its own indent
  (and a paragraph starting at that indent goes on there); a big vertical gap opens one; «●» opens a list item.
  Italic and bold are Markdown.
- **Tables** are pipe tables, the bold first row the header (title case for words in capitals; `D100` → `d100`), a
  «TABLE: …» caption a bold line; a table continued in the next column or page (no header, or the same header again)
  is one table, a first row with an empty first cell going on the previous row. A table whose caption names another
  item (the layout pushed «Table: Bag of Beans» past «Bag of Devouring») moves back to that item.

Everything read with a remark (a table without a header, a table moved) and every section that is no item are
listed in the report.

The sizes and indents are a `Layout` (`parse(blocks, layout)`): `CHAPTER_18` (the defaults above) and `GAZETTE`.

## The Gate Pass Gazette's magic items (`parse.gazette_issue`, `pdf.read_gazette`)

Issues 1–3 (`var/a5esrd/raw/GPG-Issue-{1,2,3}-SRD.pdf`, git-ignored; https://a5esrd.com/s/<name>) are set on the
chapter's two columns, in their own sizes (`GAZETTE`): articles 18–20 points and their parts 14.5 close an item (a
title wrapped in two lines is one), item names and every other section 13. A 13-point heading is an item only when
the line after it opens with a known item type («Wondrous item, …», «Weapon (dagger), …»): italic, or upright (issue
1's «Ring, rare (cost 3,000 gp)»); archetype features, monsters, challenges and the rest are sections (listed), and
mundane gear has no headings at all. Type lines hang at 13.5; «cost»/«costs»/a bare «(400 gp)» are read; a crafting
line cut mid-sentence goes on in a lower-case line at any indent; a paragraph opens at the 9-point first-line indent
even after a line missing its period («… taste in your mouth» / «Each piece …»); an upright line at the type line's
indent («Unique (uncraftable)») is a paragraph of its own. `read_gazette()` gives each issue's `GazetteIssue`:
its items (`RawItem`, as the chapter's), the item-like entries whose type line was refused (`not_read`), the
parser's remarks and the sections. 15 items: issue 1 Ring of Inspiration Storing, Bloodiron Band, Gloam Bread,
Mindblade; issue 2 Defensive Umbrella, Bicycle Bell of Flight, Murderous Straight Razor, Spectral Camera,
Spirit-Trapping Camera, Useful Top Hat; issue 3 Cipher Sword, Circlet of the Apprentice, Crown of the Crystal
Sovereign, Glory’s Glaive, Ring of Battered Courage. The chapter parses to the same items as before (checked against
a dump of `parse(read_blocks(chapter 18))` and by `git status content/open5e/item` after a run of the mapper).

`map.run_gazette` (run by `tools.a5esrd.map` after the chapter) maps them as the chapter's items, document `a5e-gpg`
«Gate Pass Gazette» (`gazette_source`: the url is the item's issue's PDF), with the same same-name rule against
dnd-sheet's items and the open items — A5E's magic items (`a5e-tt`) included, as they were taken first (the chapter's
own comparison leaves both A5E documents out, so its decisions do not change). The type stays the book's (Ring of
Battered Courage is a «Wondrous item»). Writes `content/open5e/item/a5e-gpg-NNN.en.json` and `a5e-gpg-dedupe.md`
(decisions, then each issue's sections that are no items). 2026-12-05: all 15 new, none shares a name.

## The Dungeon Delver's Guide's spells (`spells.py`)

`var/a5esrd/raw/A5E-SRD-DDG-1-Player-Options.pdf` (https://a5esrd.com/s/A5E-SRD-DDG-1-Player-Options.pdf), its part
«Dungeon Spells» (`chapter_blocks`: from the 26-point title to the next one), read by `pdf.read_blocks` as it is.
`parse_spells` (pure) reads the class lists («<Class> Spells» 16 points, level headings 14, entries «**Name** (abj):
summary») and the spell entries (a 16-point name, «Shocking Grasp rare spell: Amber Prince’s Shocking Grasp» a rare
spell of Shocking Grasp; an italic level line «4th-level (divination; tags)»; bold-labelled stat lines Classes,
Casting Time, Range, Target, Area, Components, Duration, Saving Throw, running on in a lower-case line or inside an
open parenthesis; the rules text in paragraphs by the 36-point first-line indent, bold run-in headings, numbered
items and gaps) into `RawSpell`s: level, school, A5E tags, rare flag, classes **from the lists** (the entry's own
«Classes:» line kept as `stated_classes`; any difference listed), casting time and ritual, range as printed, target,
area, saving throw, V/S/M with the material's text, gp cost and «consumed», duration and concentration, the text, the
«Cast at Higher Levels» text (a cantrip's «This spell’s damage increases …» too, as Open5e has A5E's cantrips) and
the «Rare: …» variants named (kept in the text). `RawSpell.open5e_record()` is the Open5e v2 record
`tools.open5e.map.map_spell` maps (A5E's «Medium (60 feet)» as Open5e's «60 feet»). Remarks: list names, levels,
schools or the rare flag the entry gives otherwise, a list entry with no spell, a spell in no list, a higher-levels
text counting from another level, the level line's «:» for «;», tables and anything not read (such a spell is not
given). All 13 read; the remarks are the book's: «Thunder Bolt» in the lists, «:» in Conjure Aberration's level line,
and Conjure Aberration (6th) and Thunderbolt (4th) counting their higher levels «above 5th» / «above 3rd».

```sh
uv run python -m tools.a5esrd.spells [--json var/a5esrd/survey/parsed.json]  # what both parse to
```

`RawSpell.open5e_record()` opens the text with the Target, Area and Saving Throw lines as bold run-ins
(`tools.open5e.map.header_paragraph`, owner-side ruling 2026-12-05), as the `a5e-ag` spells get them; the parse itself
keeps them as fields. `spell_dedupe.run_ddg` decides and writes the DDG's spells (below).

## The Adventurer's Guide's spells: the A5E SRD's chapter 11 (`spells.py`, `spell_fill.py`)

`var/a5esrd/raw/a5e_srd_11.pdf` (https://a5esrd.com/s/a5e_srd_11.pdf, 137 pages), its part «Spells» to the PDF's end,
read by `spells.read_chapter_11` with the layout `CHAPTER_11` (the DDG's is `DDG`, unchanged): names 20 points (one
26, one 16; any heading an italic level line follows; «Arcane Sword» set in the text's bold, `bold_names`), no class
lists (each entry's «Classes:» line, A5E's Herald as the Paladin: `tools.open5e.map.CLASS_COUNTERPARTS`), first lines
at 7 points (4 on pp. 107–122), the rest of a paragraph at the edge (a bold word there goes on), a hanging indent of
14 for wrapped stat lines and «Rare: …» paragraphs, list items at 17. Until Components and Duration are read, a line
that is no stat goes on the last one (a few wraps sit at the stats' indent), and a stat set in regular type is read
(remarked). Slips read with a remark: «5h-level», «1st-level conjuration (…)» (the school out of its brackets),
Haste's «transformation» (`SCHOOL_FIXES`), «V S», no Range line (Wish). Its tables are read (a «TABLE: …» caption
line, or a first row, is a bold caption; a table without a header goes on the one before), and a conjured creature's
stat block (from a line in bold capitals at the edge, `_stat_block`) reads as Conjure Aberration's does in the DDG:
the name in bold capitals, its type in italics, bold-labelled lines, the abilities as a table, «**ACTIONS**», bold
run-in actions. 370 spells read; Open5e's Guardian of Faith is
not in the chapter.

`spell_fill.py` (`uv run python -m tools.a5esrd.spell_fill`) matches each to Open5e's `a5e-ag` record by name and
writes `tools/open5e/a5e_spell_fill.json` (`A5E_SPELL_FILL`: the PDF's target, area, saving throw, material text,
cost, consumed, classes) and `content/open5e/spell/a5e-ag-pdf.md`: what was read with a remark, the names on one side
only, and every field where the PDF says otherwise than Open5e (level, school, casting time, ritual, range,
duration, concentration, V/S/M, the mechanics tokens of the text with its higher-levels text; the PDF's rare
versions left out, Open5e has none). Where the two disagree on a rule the book wins (controller's ruling
2026-12-05): its casting time, range, duration and component letters (set in the fill only where they disagree);
its rules text where Open5e's lacks a rule (`PDF_TEXT`, each read by hand with the reason; `KEPT_TEXT`: the texts
that only word the same rule otherwise, Open5e's kept); its tables and stat blocks Open5e's text lacks
(`extras`). The rare versions are left out, as Open5e leaves them out (a rare version is a spell of its own, learned
from a scroll or by research). A difference no ruling covers is listed as «not yet read by hand» (none now).

## Mapping and same-name items (`map.py`, `dedupe.py`)

Drafts have the Open5e item shape (`tools/open5e/map.py` `map_item`; a weapon's or armor's `group` from its base
item, «simple weapon» … «heavy armor», as Open5e's items have it, none for «any sword» or «axe»); the text is the type line's note (several
rarities), the rules text, the attunement note, then the «Crafting Components» line (crafting meta after the rules,
though the PDF prints it first; nothing checks the order). Records: `source_key` `a5e-tt_<slug>`, `kind`
`item`, `source` document `a5e-tt` «Trials & Treasures», EN Publishing, authors EN Publishing, `game_system` `a5e`,
`CC-BY-4.0`, url the PDF's (`translation/licenses/a5e-tt.md`). Each record is checked by the Open5e mapper's
`check_record` (the import's parser, the builder, dnd-sheet's contract). Batches of 40 by `source_key`, written by
`tools.open5e.map.write_batches(…, documents=("a5e-tt",))`: a record stays in its batch on a re-run; the Open5e
mapper never removes these batches (`PARSED_DOCUMENTS` in `tools/open5e/common.py`).

The owner's rule (2026-12-04): an item whose English name (`name_keys`: normalised, joined, plural `s` dropped, «or»
dropped) is a dnd-sheet item's (`tools/open5e/dnd_names/names.json`) or an open item's in the batches is compared
with that item's English text — dnd-sheet's compendium texts, read in memory only and never written anywhere:

- `mechanics` reads the numbers that matter — bonuses, dice, DCs, AC, distances (feet, miles; not an object's own
  size of 1 foot or inches), durations («the next hour» is 1 hour, «a century» 100 years), charges, uses a day
  («once per dawn», «once between long rests» and «can't be used again until the next dawn» are the same use a day;
  a short rest is another), hit points, percentages, ability scores, spell levels, plain numbers in table cells —
  and the effects named: damage types (in a sentence about damage, resistance, a weapon or ammunition), conditions
  (5e's and A5E's own; not «slowed by difficult terrain», not the creature «invisible stalker»), advantage,
  resistance, immunity, temporary hit points, expertise die, senses, speeds and a few more. Prices and any other
  wording do not count. Attunement (required or not, by whom; A5E's herald is the paladin) and A5E's names for
  exhaustion (fatigue, strife) are minor edits (coordinator's ruling 2026-12-04 on the owner's rule): they do not
  make another item (`MINOR_RENAMES`, `_core`); a near-duplicate's reason names them.
- The same set as any same-name text → **near-duplicate**, not taken. Else → taken as **«<Name> (A5E)»** (`name_en`,
  `name_uk`; `source_key` the plain slug), the reason listing the tokens only in A5E's text and only in the other's.
  No same-name item → taken as **new**.
- `REVIEWED`: 35 decisions checked by hand, reading both texts, where the tokens mislead (an example, a treasure
  note, a range the spell already has, once per 24 hours against once per dawn …), each with its one-line reason.

## Tests

`tests/tools/test_a5esrd.py`: inline text, type lines, the parser on hand-made lines and tables (the chapter's and
the Gazette's layout), drafts and records, batches, the dedupe, the report, the license file; tests read the cached
PDFs when they are there; the Gazette's records and report, the batch ownership per kind and document.
`tests/tools/test_a5esrd_spells.py`: class lists, spell blocks, remarks and refusals, the Open5e record through
`map_spell`, chapter 11's layout and slips; tests read the cached DDG and chapter 11 PDFs. `test_a5esrd_spell_fill.py`:
the matching, the fill, the disagreements and the report on made-up records; the committed fill against the cached
PDF. `test_a5esrd_spell_dedupe.py`: the comparison, the completed records, range minor, the DDG's decisions.

## A5E spells dnd-sheet has a name of (`spell_dedupe.py`)

```sh
uv run python -m tools.a5esrd.spell_dedupe --dnd-sheet ../dnd-sheet   # then: uv run python -m tools.open5e.map
```

Open5e's `a5e-ag` (the Adventurer's Guide, 371 spells, `var/open5e/raw/spells/a5e-ag.json`) has 316 spells whose
English name dnd-sheet has (as the Open5e mapper finds names: the pinned `tools/open5e/dnd_names/`, the SRD's renamed
spells too). Each is compared with dnd-sheet's spell (`../dnd-sheet/content/compendium/*/spell.jsonl`, read-only and
in memory only): the fields as fields (level, school, casting time, range, V/S/M, duration, concentration, ritual,
a material's price and consumption;
dnd-sheet's first text line «3rd-level evocation» and its «At Higher Levels. When you cast this spell using a spell
slot of …» are no mechanics) and the text with the higher-levels text through the items' reader (`dedupe.mechanics`
with `extra=SPELL_EFFECTS`: saving throw abilities, spell attacks, half damage, healing; items are read without them,
so their decisions are unchanged; the A5E SRD's «Saving Throw: Dexterity halves» reads as a Dexterity save and half
damage). The A5E records are first completed from the A5E SRD (`spell_fill`, as the mapper completes them), so the
save, the area and the material count.

The token comparison is triage only: all 316 were read by hand, both texts side by side (`REVIEWED`: kind and a
one-line reason in our own words). `NEAR` — the same rules (wording, A5E's Supply bookkeeping, fatigue/strife for
exhaustion, an expertise die for the same d4 are minor); `RANGE` — the same rules cast from another range (A5E puts
ranges on 30/60/120-foot bands): taken unless `RANGE_IS_MINOR` (off: the brief counts range); `A5E` — other rules
(other numbers, effects, scaling, casting time, duration, concentration, ritual, components, save). A range-only
difference is minor (`RANGE_IS_MINOR = True`, owner-side ruling 2026-12-05: A5E's range bands re-describe the same
spell). A difference only in a material's price is minor too (`MATERIAL_PRICE_IS_MINOR = True`, controller's
ruling 2026-12-05, as the items' prices do not count; a `PRICE` ruling): a material consumed or not, or one only
one side needs, still counts. Writes
`tools/open5e/a5e_spells.json` (Open5e key → `name`, `take`, `reason`; committed, read by the Open5e mapper) and
`content/open5e/spell/a5e-ag-dedupe.md` (names and reasons only, counts at the top). 2026-12-05: 145 taken (122 other
rules, 23 another range only), 171 skipped; re-decided the same day with the completed records and range minor: 128
taken, 188 skipped; then with the book's corrections (fields, texts, tables, stat blocks) and price minor: 125
taken, 191 skipped (vs the first run: the 23 range-only ones and Plant Growth, range-only once its casting time is
the book's, skipped; Hypnotic Pattern (another area), Magic Mouth and Rope Trick (a material consumed on one side
only) taken; Prestidigitation stays taken, now as a bonus action; Magnificent Mansion, Resurrection and Scrying,
taken in the second run on a price alone, stay skipped).

The Dungeon Delver's Guide's spells are decided here too (`run_ddg`, the DDG PDF by default): each name (a rare
spell's own spell's name too) is looked up in dnd-sheet's spells, the Adventurer's Guide's (taken or not) and the open
batches; one that shares a name is ruled by hand (`DDG_REVIEWED`: Amber Prince’s Shocking Grasp is Shocking Grasp's
rules, a near-duplicate, owner-side ruling), the rest are new. The taken ones (12) go to
`content/open5e/spell/a5e-ddg-NNN.en.json` (document `a5e-ddg`, the PDF's url; classes from the book's lists), the
decisions to the report's last section. Tests: `tests/tools/test_a5esrd_spell_dedupe.py` (made-up texts) and the
mapper's in `tests/tools/test_open5e_map.py`.
