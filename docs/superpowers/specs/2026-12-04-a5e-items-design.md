# A5E magic items (Trials & Treasures, chapter 18 «Enchanted Gear») — design

Owner decisions, 2026-12-04: «Yes, start it» (next wave after Kobold); for items whose English name dnd-sheet
already has: «Take them as «(A5E)»», then refined: «дуплікати з незначними правками — не додаємо» — a same-name
item that only reworks the price or wording is NOT imported; only one whose rules really differ comes in as «(A5E)».

## What and why
Level Up: Advanced 5th Edition's magic items, from the A5E System Reference Document (A5ESRD) by EN Publishing.
Open5e has none of them (its A5E documents carry 0 magic items). About 430 items; about 208 share an English name
with items dnd-sheet has (SRD/DMG items EN Publishing reworked: costs, details). Each is compared with dnd's English
text of that item: same mechanics (same numbers — bonuses, dice, charges, DCs, ranges, durations, uses — and the same
effects; price, rarity wording and flavour don't count) → skipped as a near-duplicate; mechanics that differ → its own
record «<Name> (A5E)» / «<Назва> (A5E)», like the 13 A5E backgrounds. Every decision is listed in the wave report. No creatures, nothing 5.5e.

## Source and license
- Source: `https://a5esrd.com/s/a5e_srd_18_enchanted_items.pdf` (166 pages, cached in `var/a5esrd/raw/`, git-ignored),
  legal page `https://a5esrd.com/s/Legal-Information.pdf`. robots.txt allows these paths; fetch politely.
- License: CC BY 4.0 (no ShareAlike). Attribution exactly as a5esrd.com asks: «This work includes material taken
  from the A5E System Reference Document (A5ESRD) by EN Publishing and available at A5ESRD.com, based on Level Up:
  Advanced 5th Edition, available at www.levelup5e.com. The A5ESRD is licensed under the Creative Commons Attribution
  4.0 International License…» (copy the full sentence from the site/Legal PDF), plus «translated into Ukrainian and
  adapted» (CC BY requires noting modifications).
- Document key `a5e-tt` (Open5e's naming style for A5E books: `a5e-ag`, `a5e-ddg`, `a5e-gpg`), system `a5e`,
  batches in `content/open5e/item/a5e-tt-NNN.{en,uk,effects}.json` so the existing import command, checkers, terms
  report and licenses page work unchanged. `translation/licenses/a5e-tt.md` with the attribution above.

## How
1. A parser (`tools/a5esrd/`): PDF → items (layout-aware two-column extraction; an item = name, type line «Wondrous
   item, rare (requires attunement; cost 1,000 gp)», text, tables), mapped into the same draft shape as Open5e items
   (`item_type`, `rarity`, `attunement`, `cost`, `magical`, `base_item`…), deterministic, with a report of anything it
   could not read. A name that equals a dnd-sheet item (contract/dnd-reference.json names.item) or an existing open
   item is compared as above: near-duplicate → not taken (listed); really different → « (A5E)». Duplicates inside A5E (variants like «+1, +2, or +3») follow the existing item rules.
2. Translation into Ukrainian by translators in parallel (translation/BRIEF.md), names of the «(A5E)» twins = dnd's
   Ukrainian name + « (A5E)».
3. Effects overlays as in the wave-1 items (translation/BRIEF-effects.md), checker clean.
4. Review against the English, terms report clean, import (items only; no spell refs to new spells).

## Left to the builder
Batch size (40 like the others), exact parser library (pypdf/pdfplumber as a dev-only tool dependency), how tables
inside items are rendered (markdown pipe tables, as cards already render them).
