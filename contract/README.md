`compendium-format.json`, `compendium-entry.schema.json`, `mechanics-format.json`, `effects.schema.json`, `dnd-reference.json` and `fixtures/homebrew/` are byte copies of dnd-sheet `contract/` at commit `f767edb` (dnd main; its `contract/` adds the effects contract to `fa3b66b`: `effects.schema.json`, `effects-library.json`, the `effects` section of `compendium-format.json`; `8f15413` allows a magic bonus on ammunition; `42ce73b` lists species under `data.effects`; `19aa517` adds the rule that an effect in a feature never repeats the feature's `uses` and `per`; `38c3b77` adds the skills `culture` and `engineering` and the language `thieves' cant`; `2a1ff49` adds `homebrew.background_mechanics`: the shape of a background's `starting_equipment`; `528a87b` adds `homebrew.languages`, a record's own languages (`languages_custom`, `languages_custom_any`), and `$defs.custom_language`, an own language in a language grant; `e78fb62` lets a `bonus` have `choose` instead of `target`: the player picks the target from a list of bonus targets; `30fd265` adds `dnd-reference.json`, the reference data homebrew pins: dnd's species, shown names, spells, class keys and screen labels, not encrypted; `f767edb` adds `optional_background` to `mechanics-format.json` (a book background's `skill_choices`, `languages_custom`, `languages_custom_any`) and drops an empty `languages_custom` from one species in `dnd-reference.json`).

# Format contract

homebrew.voronin.app builds records that dnd-sheet (dnd.voronin.app) reads exactly like its own book
entries, so the format is dnd-sheet's, not ours:

| File | What it says |
| --- | --- |
| `compendium-entry.schema.json` | the JSON schema of one compendium record |
| `compendium-format.json` | the `data` keys and their types per category, the text skeletons, the `homebrew` block (id, categories, `data.homebrew.features`, `version_key`, `background_mechanics.starting_equipment`, `languages`: a species' or background's own languages) |
| `mechanics-format.json` | the required fields of the class, species and background mechanics records, and the `rules` bounds and `skills` |
| `fixtures/homebrew/records.json` | dnd-sheet's examples of homebrew records; every one passes our contract |
| `fixtures/homebrew/wave2-library.json` | library items of format 2 (species, subspecies on a homebrew and on a dnd parent, subclasses with prepared and expanded spells), compendium and mechanics; checked by our contract |
| `effects.schema.json` | JSON Schema 2020-12 of what a record grants a character: `$defs.effects` (`data.effects`, `data.homebrew.features[].effects`), `$defs.item_base`, `$defs.magic_bonus`; the rules the schema can't say are in `compendium-format.json → effects.rules` |
| `dnd-reference.json` | dnd's own data homebrew checks against (dnd regenerates it on every main commit): `species` (origin mechanics; `languages` dnd's keys only, `languages_custom`), `names` {species, subclass, feat, item, background} `[name_uk, name_en]`, `spells`, `classes`, `labels`; `tools/dnd_pin.py` pins it as `src/homebrew/authoring/domain/dnd_reference.json`, `tools/open5e/dnd.py` takes the mapper's English names from it |
| `fixtures/homebrew/effects-library.json` | records with effects (item with charges and spells, armor with a base and a bonus, feat with a choice, subclass feature effects, a partial item); checked by our contract and built by our builder |

The copies are never edited here. `tests/authoring/test_contract.py` pins their SHA-256, so a
changed byte fails the tests. To take a newer contract, copy the files again from a dnd-sheet commit
(`git -C ../dnd-sheet show <sha>:contract/<file> > contract/<file>`), update the hashes and this line.

A new key appears in dnd-sheet first (its contract, its reader), then here. Homebrew-only data that
dnd-sheet has no key for goes under `data.homebrew` of the compendium record, never as a new key.

`JsonFormatContract` (`src/homebrew/authoring/infrastructure/json_contract.py`) loads this directory
and checks a built record: the schema, the `homebrew` block (id, constants, `data.homebrew` of format 1 and 2,
`data.subclass_spells`, the parents of a format-2 record), the category's `data` types, the mechanics required
fields, the skill names, the `rules` bounds, a background's `starting_equipment` (the rules of dnd-sheet's
`characters/domain/starting_equipment.py`, so a record dnd would drop is refused here) and a species' or background's
languages (`languages` dnd's keys only; `languages_custom` and `languages_custom_any` by the rules of dnd-sheet's
`shared/rules.py`). R19, the minimum an entry
must say before it is published, is ours and lives in the domain (`authoring/domain/completeness.py`).
