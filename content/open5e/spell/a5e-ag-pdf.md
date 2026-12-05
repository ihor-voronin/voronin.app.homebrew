# A5E spells (Adventurer's Guide): what the A5E SRD's spell chapter gives Open5e's records

Written by `uv run python -m tools.a5esrd.spell_fill` from the A5E SRD's chapter 11 «Spellcasting»
(https://a5esrd.com/s/a5e_srd_11.pdf) and Open5e's `a5e-ag` spells. Do not edit: run it again. Open5e's records leave out
the Target, Area and Saving Throw lines and every material's text, cost and consumption; the PDF gives them
(`tools/open5e/a5e_spell_fill.json`): the lines open the spell's text, the material goes into its
components, and the PDF's classes go where Open5e gives none (A5E's Herald as the Paladin). Where the two
disagree on a rule, the book is the source of truth (controller's ruling, 2026-12-05): its casting time,
range and duration replace Open5e's; where Open5e's text lacks a rule the book has, the book's rules text
replaces it (each read by hand); the tables and conjured creatures' stat blocks Open5e's text lacks are
added after it. A text that only words the same rule otherwise stays Open5e's (read by hand, the reason
below). The book's rare versions («Rare: …» paragraphs) are left out, as Open5e leaves them out: a rare
version is a spell of its own, learned only from a scroll or by research.

Spells read from the PDF: 370; matched to Open5e's records: 370;
completed (a line or a material): 326; corrected from the book: 27; differing but kept
Open5e's: 19; not yet read by hand: 0.

## Matched on one side only (1)

- In Open5e, not in the PDF: Guardian of Faith (`a5e-ag_guardian-of-faith`)

## Read with a remark or not read (19)

- Arcane Sword (p. 16): its name set in the text's bold: read as a spell's name
- Antilife Shell (p. 13): level line «5h-level (abjuration; protection, technological, undead)»: «5h» read as level 5
- Arcane Eye (p. 14): «Duration:» set in regular type, read as a stat
- Arcane Eye (p. 14): level line «4h-level (divination; arcane, scrying)»: «4h» read as level 4
- Darkvision (p. 42): «Cast at Higher Levels» counts from 'above 3rd' for a level 2 spell (kept as is)
- Giant Insect (p. 67): components «V S» read as V, S
- Guiding Bolt (p. 71): «Classes:» set in regular type, read as a stat
- Haste (p. 74): school «transformation» read as «transmutation» (`tools.open5e.map.SCHOOL_FIXES`)
- Knock (p. 82): «Cast at Higher Levels» counts from 'above 3rd' for a level 2 spell (kept as is)
- Legend Lore (p. 82): «Cast at Higher Levels» counts from 'above 6th' for a level 5 spell (kept as is)
- Lightning Bolt (p. 83): «Classes:» set in regular type, read as a stat
- Protection from Poison (p. 102): «Duration:» set in regular type, read as a stat
- Storm Kick (p. 119): «Cast at Higher Levels» counts from 'above 6th' for a level 5 spell (kept as is)
- Time Stop (p. 125): «Classes:» set in regular type, read as a stat
- Unseen Servant (p. 128): level line «1st-level conjuration (arcane, summoning, utility)»: the school before the parenthesis
- Venomous Succor (p. 129): «Cast at Higher Levels» counts from 'above 2nd' for a level 3 spell (kept as is)
- Weird (p. 133): «Classes:» set in regular type, read as a stat
- Wind Walk (p. 134): «Components:» set in regular type, read as a stat
- Wish (p. 134): no Range line: the range left empty

## Taken from the book (27)

- Animate Objects (p. 12): 1 table(s) added, Open5e's text has none
- Arcane Lock (p. 15): duration: Open5e until dispelled → the book's Until dispelled or the target is broken
- Arcanist’s Magic Aura (p. 16): duration: Open5e 24 hours → the book's 24 hours (or until dispelled; see below)
- Astral Projection (p. 17): duration: Open5e special → the book's Varies
- Banishment (p. 19): duration: Open5e 1d4+2 rounds → the book's 1d4+2 rounds; the Narrator rolls in secret
- Call Lightning (p. 24): range: Open5e 100 feet → the book's Special
- Color Spray (p. 29): the rules text the book's: Open5e's text lacks the 6d10 hit points the spell affects
- Conjure Celestial (p. 31): the stat block added, Open5e's text has none
- Conjure Elemental (p. 32): the stat block added, Open5e's text has none
- Conjure Fey (p. 33): the stat block added, Open5e's text has none
- Conjure Minor Elementals (p. 34): the stat block added, Open5e's text has none
- Conjure Woodland Beings (p. 35): the stat block added, Open5e's text has none
- Control Weather (p. 38): 3 table(s) added, Open5e's text has none
- Creation (p. 40): 1 table(s) added, Open5e's text has none
- Detect Thoughts (p. 45): the rules text and higher levels the book's: other barriers (wood or dirt, a foot of stone, an inch of metal) and the scan finds only Intelligence 4 or higher; Open5e's higher-levels number is garbled
- Feeblemind (p. 57): the rules text the book's: Open5e's text lacks the Intelligence saving throw
- Find the Path (p. 58): range: Open5e special → the book's Same plane
- Forest Army (p. 65): the stat block added, Open5e's text has none
- Magic Jar (p. 86): the rules text the book's: the caster's body is unconscious; the host's death save is against the spell's DC
- Plane Shift (p. 97): duration: Open5e special → the book's Instantaneous or Concentration (1 minute)
- Plant Growth (p. 97): casting time: Open5e 1 action → the book's 1 action (rapid) or 8 hours (enlarged)
- Prestidigitation (p. 99): casting time: Open5e 1 action → the book's 1 bonus action
- Project Image (p. 101): range: Open5e self → the book's 500 miles
- Reincarnate (p. 105): 1 table(s) added, Open5e's text has none
- Scrying (p. 108): 1 table(s) added, Open5e's text has none
- Teleport (p. 123): range: Open5e special → the book's Same plane; 1 table(s) added, Open5e's text has none
- True Polymorph (p. 126): the rules text the book's: Open5e's text lacks the Charisma save against a new alignment trait

## Open5e's kept though they differ (19)

- Antipathy/Sympathy (p. 14): text: the same saves and effects, worded otherwise
- Circular Breathing (p. 27): text: the same durations by level, worded otherwise
- Clairvoyance (p. 27): text: Open5e names truesight as an example; the same sensor
- Control Water (p. 37): text: a 25% chance is the book's 1 on a d4
- Darkness (p. 42): text: the same dispelling of light of 2nd level or lower, worded otherwise
- Daylight (p. 42): text: the same dispelling of darkness of 3rd level or lower, worded otherwise
- Dimension Door (p. 46): text: Open5e keeps two examples of distance and direction; the same teleport
- Dominate Monster (p. 49): text: the book refers to dominate beast; Open5e spells the same rules out
- Dominate Person (p. 49): text: the book refers to dominate beast; Open5e spells the same rules out
- Enthrall (p. 54): text: the same ending, worded otherwise
- Etherealness (p. 54): text: 10 force damage per 5 feet is twice the feet moved
- Faerie Fire (p. 55): text: the same outline and dim light; the book's area is its Area line
- Freedom of Movement (p. 65): text: the same immunities, worded otherwise
- Inflict Wounds (p. 80): text: the same attack and damage; Open5e adds flavour
- Power Word Kill (p. 98): text: the same 50 damage over 100 hit points
- Teleport (p. 123): text: the same text, a number written otherwise; the table is added
- Time Stop (p. 125): text: the same text, a number written otherwise
- Wall of Force (p. 130): text: the same 25 force damage at once
- Wish (p. 134): range: Open5e self, the book (no Range line)

## Not yet read by hand (0)

None.
