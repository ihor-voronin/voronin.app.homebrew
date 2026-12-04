# A5E SRD magic items

Offline tool that turns Level Up: Advanced 5th Edition's magic items (the A5E System Reference Document's chapter
«Enchanted Gear», «Trials & Treasures») into English item batches, the way `tools/open5e` turns Open5e's records into
them. Open5e has none of A5E's magic items, so they come from the SRD's PDF. Design:
`docs/superpowers/specs/2026-12-04-a5e-items-design.md`.

```sh
uv run python -m tools.a5esrd.map [--pdf var/a5esrd/raw/a5e_srd_18_enchanted_items.pdf] [--dnd-sheet ../dnd-sheet]
```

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

`tests/tools/test_a5esrd.py`: inline text, type lines, the parser on hand-made lines and tables, drafts and records,
batches, the dedupe, the report, the license file; one test reads the cached PDF when it is there.
