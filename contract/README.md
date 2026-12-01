`compendium-format.json`, `compendium-entry.schema.json`, `mechanics-format.json` and `fixtures/homebrew/` are byte copies of dnd-sheet `contract/` at commit `fa3b66b` (dnd main; its `contract/` differs from `a5f4f24` only in `wave2-library.json`).

# Format contract

homebrew.voronin.app builds records that dnd-sheet (dnd.voronin.app) reads exactly like its own book
entries, so the format is dnd-sheet's, not ours:

| File | What it says |
| --- | --- |
| `compendium-entry.schema.json` | the JSON schema of one compendium record |
| `compendium-format.json` | the `data` keys and their types per category, the text skeletons, the `homebrew` block (id, categories, `data.homebrew.features`, `version_key`) |
| `mechanics-format.json` | the required fields of the class, species and background mechanics records, and the `rules` bounds and `skills` |
| `fixtures/homebrew/records.json` | dnd-sheet's examples of homebrew records; every one passes our contract |
| `fixtures/homebrew/wave2-library.json` | library items of format 2 (species, subspecies on a homebrew and on a dnd parent, subclasses with prepared and expanded spells), compendium and mechanics; checked by our contract |

The copies are never edited here. `tests/authoring/test_contract.py` pins their SHA-256, so a
changed byte fails the tests. To take a newer contract, copy the files again from a dnd-sheet commit
(`git -C ../dnd-sheet show <sha>:contract/<file> > contract/<file>`), update the hashes and this line.

A new key appears in dnd-sheet first (its contract, its reader), then here. Homebrew-only data that
dnd-sheet has no key for goes under `data.homebrew` of the compendium record, never as a new key.

`JsonFormatContract` (`src/homebrew/authoring/infrastructure/json_contract.py`) loads this directory
and checks a built record: the schema, the `homebrew` block (id, constants, `data.homebrew` of format 1 and 2,
`data.subclass_spells`, the parents of a format-2 record), the category's `data` types, the mechanics required
fields, the skill names and the `rules` bounds. R19, the minimum an entry must say before it is published, is ours
and lives in the domain (`authoring/domain/completeness.py`).
