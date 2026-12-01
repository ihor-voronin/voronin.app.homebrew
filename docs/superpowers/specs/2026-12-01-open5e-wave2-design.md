# Open materials, wave 2: subclasses and species players can pick on dnd

Status: for the owner's approval (2026-12-01); builder check done, owner's questions answered.

## Why

Wave 1 put 1 973 open-licensed spells, magic items and feats into the catalog in Ukrainian. Wave 2 adds the
subclasses and species of the same open books. The owner wants them to be real choices on dnd.voronin.app, not
only text: a player picks a Tome of Heroes species in the creation wizard and a homebrew subclass on level-up, and
the sheet applies their mechanics (speed, size, ability increases, darkvision, features at their levels, domain
spells). Today dnd adds homebrew class, subclass and species only as text features (dnd `docs/homebrew.md:68`
TODO).

## What the owner decided (2026-12-01)

- «Одразу з вибором на dnd»: wave 2 ships together with picking on dnd, not text first.
- «весь каталог, але хобрю нижче за офіційні і з позначкою хомбрю»: the wizard and level-up offer every public
  homebrew entry of that kind (not only the player's library), listed after dnd's own options, each marked
  «homebrew» (plus wave 1's «Інша система…» / «Правила 2024» where it applies).
- «і глянь щоб без дуплікатів»: nothing that duplicates what dnd already offers (see Duplicates).
- Earlier, still binding: Open5e open-licensed books only (the wave-1 include list), Ukrainian by dnd's rules and
  the wave-1 term table, «B. Everything» (A5E and 2024 with a system marker), the owner allowed running commands
  and server operations without asking.

## Goals

- ~79 subclasses and 32 species/subspecies in the catalog in Ukrainian with source and license, like wave 1.
- Every homebrew subclass and species (imported or written by a user) builds records dnd can apply: structured
  features, subclass spells, a species mechanics record (subspecies merged with the parent's numbers).
- dnd gets a server-to-server catalog of public subclasses/species in the library entry shape.
- dnd's side (by the dnd owner session, its repo): pick and apply them, snapshot the chosen record on the
  character.

## Non-goals / anti-goals

- No homebrew class as a character class on dnd. The one open class (A5E Marshal) is imported as reading only;
  dnd needs full class mechanics and has no model for A5E maneuvers. Its 3 subclasses come with it as reading.
- No backgrounds (still prose-only mechanics in Open5e; a later wave).
- No duplicates of what dnd already offers, no half-filled mechanics: a species whose numbers can't be read with
  certainty from its text is reported, not imported.
- A later edit or withdrawal on homebrew must not change an existing character (dnd snapshots the record).

## What Open5e has, and what is taken

Counts from Open5e v2 on 2026-12-01, included documents only (`deepm`, `toh`, `vom`, `tdcs`, `a5e-*`, `open5e`):

| Source | Subclasses | Species | Taken |
| --- | --- | --- | --- |
| Tome of Heroes (Kobold Press) | 76 | 11 base + 29 sub | all except duplicates and empty records |
| Tal'dorei Campaign Setting (Green Ronin) | 4 | – | all |
| Open5e Originals | 17 | 1 sub (Stoor Halfling) | none: duplicates (below) |
| A5E Adventurer's Guide | 3 (+ class Marshal) | – | reading only |

Empty in Open5e, reported not imported: Path of Hellfire (no features), Shade (no traits). Text ≈ 70 000 English
words (wave 1: ≈ 420 000).

## Duplicates

Rule: an entry is not imported when dnd already offers the same thing for the same choice. Checked against dnd's
full compendium (≈ 70 books, `content/compendium/*/{subclass,species}.jsonl`, main 389987f).

- **Open5e Originals' 17 subclasses** are open re-creations of core subclasses, each says so («Compare to the core
  book's Tempest Domain»): Storm = Tempest, Mischief = Trickery, Demise = Death, Arcane Warrior = Eldritch Knight,
  Eldritch Trickster = Arcane Trickster, the four «School of …» = Abjuration/Divination/Illusion/Necromancy,
  Abjurationist = Abjurer (2024), Wyrd Magic = Wild Magic, Ancient Fey Court = Archfey, Great Elder Thing = Great
  Old One, Way of Shadowdancing = Way of Shadow, College of Skalds = Valor, Circle of the Many = Moon, Oathless
  Betrayer = Oathbreaker. dnd has all the originals → skipped.
- **Stoor Halfling** = the PHB's Stout Halfling → skipped.
- **Same people as a dnd species** (Tome of Heroes' Midgard versions): **Minotaur** (dnd: GGtR, MOoT, MotM) with
  its subspecies Bhain Kwai and Boghaid, and **Drow** (dnd: «Dark Elf (Drow)») with Delver, Fever-Bit and
  Purified → skipped (7 entries), so the wizard never shows two minotaurs or two drow. *My call, the owner may
  reverse it: they are different mechanics under the same name.*
- Not duplicates, kept: Darakhul «… Heritage» and Gearforged «… Chassis» subspecies (variants of a Tome of Heroes
  species, not of dnd's dwarf/gnome/…), Tome of Heroes subclasses whose names merely resemble dnd's (Mercy Domain
  vs Way of Mercy, Way of the Dragon vs Way of the Ascendant Dragon, Shadow Domain vs Way of Shadow: different
  classes or different features).
- Guard for the future: the checker rejects a Ukrainian name equal (normalised) to the name dnd shows or another
  homebrew entry's of the same category, and the mapper skips an exact English-name match, as in wave 1.

After duplicates: ≈ 79 subclasses (Tome of Heroes 75, Tal'dorei 4) + 3 A5E for reading; species 8 base +
24 subspecies of Tome of Heroes (Catfolk, Darakhul, Derro, Erina, Gearforged, Mushroomfolk, Satarre, Alseid …).

## Record shapes (agreed with the dnd owner, 2026-12-01)

dnd's contract owns these; the dnd owner lands them in dnd `contract/` with the fixtures, then homebrew re-pins
`contract/` (the rule «a new key appears in dnd-sheet first» holds). Homebrew writes the fixtures and sends them.

- **Subclass** compendium `data`: `class` = dnd's lowercase class key; `level` informational (dnd uses its own
  class's subclass level); `homebrew.features` = every feature, not only those with uses:
  `[{name, level, text, uses?, per?}]` — `text` the feature's own markdown; `uses` an int ≥ 1 or
  `"proficiency_bonus"` / `"<str|dex|con|int|wis|cha>_mod"` (min 1); `per` `"short"` | `"long"`. The prose `text_uk` keeps the
  whole text (with the features and the spell table) for PDF/MCP readers.
- **Subclass spells**: `data.subclass_spells = {mode: "prepared" | "expanded", by_level: {"1": [ref, …], …}}`;
  `prepared` = always prepared (domain, oath), `expanded` = added to the class list (patron). `ref` =
  `{"name_en": "Bless"}` for a spell dnd has, else `{"homebrew": "hb-…"}` (a published homebrew spell, e.g. wave
  1's). A spell neither has → the subclass is reported, not imported.
- **Species**: the origin-mechanics species record in the entry's `mechanics` (size, speed, ability_fixed,
  own_ability_fixed, ability_choice, skills/skill_any, weapons, tools/tools_any, languages/languages_any_standard,
  darkvision, resistances, shared_cantrips, cantrip_choice {from_class, count}, granted_spells; spell names = dnd
  `name_en`). A subspecies is **merged** as dnd's index does: `ability_fixed` includes the parent's,
  `own_ability_fixed` the subspecies' own; size, speed, languages, darkvision inherited. `subrace_of`: `"hb-<id>"`
  for a homebrew parent, else dnd's species key (lowercase `name_en`). Traits without numbers stay text; dnd makes
  them features with the credit.
- **Fixtures** (`contract/fixtures/homebrew`): one species, one subspecies of a dnd parent, one subspecies of a
  homebrew parent, one subclass with prepared spells, one with expanded spells.

## Homebrew changes

1. **Builder and draft**: every feature goes to `data.homebrew.features` with its text; `Uses` accepts the scaling
   enum; `subclass_spells` in the subclass draft; species subspecies merged at build time from the parent's
   published mechanics (homebrew parent) or from a pinned copy of dnd's `origin-mechanics.json` species (dnd
   parent). A subspecies whose parent is withdrawn keeps its last build (dnd snapshots anyway). *My call.*
2. **Editor**: the subclass form gets subclass spells (mode + spells per level, picked from dnd's spell names and
   published homebrew spells) and the uses scaling choice; the species form shows the merged numbers of a
   subspecies read-only. *My call: user-written entries must build the same records as imported ones.*
3. **Catalog for dnd** (asked by the dnd owner, 2026-12-01), two server-to-server endpoints, signed bearer as
   `/library`:
   - **List** `GET /api/v1/catalog?kind=species|subclass[&class=<dnd class key>]` (`class` required for
     subclass; species returns species and subspecies together): public published entries only, `{entries:
     [{id, category, version, name_uk, name_en, class?, subrace_of?, game_system, source|based_on}]}`, no text or
     mechanics; ETag, `private, no-cache`, 304 on If-None-Match.
   - **Record** `GET /api/v1/entries/{id}?version=<n>`: exactly the library item shape `{id, category, version,
     compendium, mechanics, source|based_on}`; immutable per version (`Cache-Control: public, max-age=31536000,
     immutable`); 404 when the entry or that version isn't served (withdrawn, no longer public), and dnd asks the
     player to pick again. Also how dnd fetches homebrew spells named by subclass spell refs.
   - Auth: a token with the service subject `sub = "dnd-catalog"` (no player) reads both, public entries only; a
     player's token reads the same. Private entries by a player token: later, when dnd moves the library to
     this path. *My call on the subject name and scope.*
   - Contract: homebrew owns these two endpoints' description (path, params, response JSON schema, auth subject)
     in a new `api/` folder of the repo with a list-response fixture; dnd pins it. The record shapes stay in dnd's
     `contract/`, pinned here. *My call: each side owns what it serves.*
4. **Import, wave 2**: `map.py` gains `species` and `classes` (subclass_of → subclass; the class → reading-only
   class entry). Subclass features from Open5e's structured `features[].gained_at`; features with no level
   (tenets, «Oath Spells», restrictions) go to the prose. Subclass spells parsed from the «… Spells» table
   features, names matched to dnd's spells, then to wave 1's homebrew spells by English name. Species numbers
   extracted from the trait prose by the mapper (Tome of Heroes' phrasing is regular: «Your Dexterity score
   increases by 2», «base walking speed of 30 feet», «Your size is Medium»); the checker re-reads every number
   from the English trait text, and a species with an unread or ambiguous number is reported, not guessed.
5. **Translation**: the wave-1 pipeline (translator agents with `BRIEF.md`, `terms-homebrew.yml`, `check.py`),
   plus subclass name patterns from dnd's glossary («Шлях …», «Коло …», «Колегія …», «Домен …», «Клятва …»,
   «Школа …», «Шлях …» for monk) and the duplicate-name check.
6. **Order**: shapes + fixtures → dnd lands the contract → homebrew builder, editor, catalog list + record endpoints (one PR) →
   deploy → import batches (data PRs, apply on the server as in wave 1) → dnd (a) snapshot + (b) wizard species,
   (c) level-up subclass + spells, (d) PDF/MCP/sheet names with the credit — dnd's PRs run in parallel with the
   import once the endpoint is live.

## Existing entries (owner, 2026-12-01: «в наявних перевір дуплікати, якщо є - виправ назви»)

Checked 2026-12-01: wave 1's 1 973 entries have no Ukrainian name twice within a category and none equal to a dnd
name; two share an English title with a different dnd item (Feather Token, Spider Staff, both on wave 1's waiver
list). Spider Staff is renamed «Павучий посох» → «Посох павука», so it never meets dnd's item when dnd translates
it; «Додаткові різновиди пір’яного жетона» already differs. No user entry is public (users' published entries are
private or archived test entries).

## Settled after the builder check (my calls unless marked)

- **Entries already published** keep their versions; nothing is republished without its author. dnd reads both
  shapes (the old one gives text-only features, as today). The catalog lists only species/subclass entries whose
  latest version was built with the new shape; an author's next publish moves an entry over.
- **A homebrew parent** is written as today, as a compendium id: `subrace_of: "homebrew/species/hb-…"`, a
  subclass of a homebrew class `class: "homebrew/class/hb-…"` (the editor already saves these); dnd's own parents
  stay lowercase keys. Replaces the «"hb-<id>"» form above.
- **Parent edits**: a subspecies built on a homebrew parent records the parent version it merged
  (`data.homebrew.parent_version`); dnd validates the subspecies against that version (record endpoint), so a later
  parent version never invalidates it and nothing cascades. The author republishes to pick up the new parent.
- **Spells named by subclass spell refs** are fetched with the record endpoint, which serves any public entry,
  spells included; the list endpoint stays species/subclass.
- **Subclasses of a non-dnd class** (homebrew class, A5E Marshal's three) never appear on dnd: the list filters by
  a dnd class key. The Marshal is imported as a class with mechanics read from Open5e's structured fields (hit die
  D10, Constitution and Wisdom saves, no spellcasting) and its proficiency prose; if the class contract can't be
  met without guessing, the Marshal and its subclasses are reported, not imported.
- **`uses` scaling**: `"proficiency_bonus"` | `"<str|dex|con|int|wis|cha>_mod"` (dnd applies min 1); confirmed by
  the dnd owner 2026-12-01. dnd also stores the parent's snapshot next to a picked subspecies.
- **The record endpoint serves every published version of an entry that is public now** (not only the latest), so
  `parent_version` and pinned picks stay readable; 404 only when the entry is withdrawn or no longer public.
- **User entries with a duplicate name** (owner, 2026-12-01: «Заборонити збіг назв»): a species or subclass can't
  be published as public when its Ukrainian name equals (normalised: case, apostrophes, spaces) the name dnd shows
  for an official entry of the same category (dnd's `name_uk`, or `name_en` where dnd has no Ukrainian name) or
  another public homebrew entry's Ukrainian name — the names a player sees side by side. English names are compared
  by the import mapper as in wave 1 (with its waiver list for different things under one title); the author gets a problem with the
  clashing name and renames. Drafts and «За посиланням» entries are not checked. dnd's names come from a pinned
  list of dnd's species and subclass names (`name_uk`, `name_en`), refreshed with the contract. Entries already
  public keep their name until their next publish.

## dnd's side (dnd owner session, its own design)

About 3–4 PRs: (a) the character stores the chosen homebrew record (`hb:<id>@<n>` + mechanics + credit), a rules
overlay resolves it from the snapshot; (b) wizard species step with homebrew species and subspecies after dnd's,
marked «homebrew»; (c) level-up subclass picker, features at their levels, subclass spells (`name_en` refs
applied; `homebrew` refs added as a copy of that spell); (d) names and credit on the sheet, PDF and MCP. dnd checks
that a subspecies' parent exists and its numbers contain the parent's; a mismatch drops the entry with a warning.

## Left to the builder

- Exact Open5e → mechanics field mapping per trait (weapon/tool/language names to dnd keys), the spell-table
  parser, batch size.
- Whether the A5E Marshal and its subclasses get a «лише для читання» note on the card.
