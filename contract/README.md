`compendium-format.json`, `compendium-entry.schema.json` and `mechanics-format.json` are byte copies of dnd-sheet `contract/` at commit `e78de08`.

# Format contract

homebrew.voronin.app builds records that dnd-sheet (dnd.voronin.app) reads exactly like its own book
entries, so the format is dnd-sheet's, not ours:

| File | What it says |
| --- | --- |
| `compendium-entry.schema.json` | the JSON schema of one compendium record |
| `compendium-format.json` | the `data` keys and their types per category, the text skeletons |
| `mechanics-format.json` | the required fields of the class, species and background mechanics records, and the `rules` bounds |
| `homebrew-overlay.json` | ours: adds only `license: homebrew` to the schema's licence values |

The three copies are never edited here. `tests/authoring/test_contract.py` pins their SHA-256, so a
changed byte fails the tests. To take a newer contract, copy the files again from a dnd-sheet commit
(`git -C ../dnd-sheet show <sha>:contract/<file> > contract/<file>`), update the hashes and this line.

A new key appears in dnd-sheet first (its contract, its reader), then here. Homebrew-only data that
dnd-sheet has no key for goes under `data.homebrew` of the compendium record, never as a new key.

`JsonFormatContract` (`src/homebrew/authoring/infrastructure/json_contract.py`) loads this directory
and checks a built record: the schema with the overlay, the category's `data` types, the mechanics
required fields and the `rules` bounds.
