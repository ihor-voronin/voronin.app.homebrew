# Effects migration of open materials Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the 1 063 magic items, 73 feats and the wave-2 subclass/species features imported from Open5e carry
structured effects (what they give on the sheet), proposed by a rule-based parser and agents, checked against the
English text, reviewed per record by a separate reviewer agent, and published as new versions.

**Architecture:** effects live in overlay files next to the batches (`content/open5e/<kind>/<doc>-NNN.effects.json`)
keyed by `source_key`, so translations and effects are reviewed and re-applied independently; the import command
merges the overlay into the Ukrainian draft before `import_entry`. Offline tools in `tools/effects/` parse English
text into proposals and check every proposal (contract schema + homebrew's `effects_problems` via the builder, every
number present in the English text, spells known). Agents (proposer, then reviewer) work per batch from
`translation/BRIEF-effects.md`; the reviewer is a different agent from the proposer (owner decision 4).

**Tech Stack:** Python 3.12, uv, jsonschema (Draft 2020-12), homebrew's authoring domain (builder, effects).

**Spec:** `docs/superpowers/specs/2026-12-02-granted-effects-analysis.md` §8 (migration), §3 (model), owner decisions
(binding: 3 partial records apply what's expressed; 4 reviewer agent per batch, no human sample; 9 conditional →
note; 2 no spell buffs/temporary effects; 8 strict attunement).

## Global Constraints

- The pinned contract `contract/effects.schema.json` and homebrew's `effects_problems` are the gate: an overlay record
  that doesn't build is never imported.
- Every number in an effect (value, range, dice, dc, charges, levels) must appear in the record's English text
  (Open5e `.en.json`) — no invented numbers; `coverage: partial` when anything numeric stays text.
- Dice canonical (`1d6+1`, no spaces); spells by dnd `name_en` or `{homebrew: <id of a wave-1 spell>}` resolved from
  its `source_key`; conditional effects → `note` / `advantage.against`; potions, scrolls and other temporary effects
  → text (or `action` with text), never a numeric effect.
- Grant ids stable across re-runs: derived from the source text position/type (`<type>-<n>` deterministic per record),
  so re-running the parser doesn't change ids of unchanged proposals.
- New versions only for records whose overlay changed; re-apply with unchanged files → all `unchanged`.
- No D&D Beyond content; no attribution in commits.

## Review Focus

1. A number in an effect not present in the English text → checker refuses (e.g. darkvision 60 when the text says
   120). → T2.
2. A charges block whose recharge is «at dawn» with «1d6 + 1» spacing → normalised `1d6+1`; «regains all» → `all`;
   no recharge stated → `never`. → T1.
3. An overlay for a source_key not in the batch, or a feature name that doesn't match a feature → import rejects the
   record with the key. → T3.
4. Re-running the parser on unchanged text gives byte-identical overlay files. → T1.
5. An item whose name carries «+1» but whose text gives the bonus only to attacks (not damage) is reported for review,
   not silently given `magic_bonus`. → T1.

---

### Task 1: Rule-based parser

**Files:** create `tools/effects/{__init__,common,parse}.py`, `tests/tools/test_effects_parse.py` with recorded
English fixtures.

**Interfaces — produces:** `python -m tools.effects.parse content/open5e/<kind>/<doc>-NNN.en.json` → writes
`<doc>-NNN.effects.json` = `{records: [{source_key, item_base?, magic_bonus?, effects?, features?: [{name, level,
effects}], coverage, notes: [str]}]}`; `notes` = what the parser saw but couldn't express (for the agents).
Patterns (spec §8.2): `+N bonus to AC` / `attack and damage rolls` / `saving throws`; base item from `data.base_item`
/ `group` (+N in the name cross-checked); `has N charges` + `regains <dice|all|N> expended charges daily at
<dawn|dusk|midnight→dawn>`; `expend N charges to cast <spell>` (+ save DC); `resistance/immunity to <type> damage`;
`darkvision out to a range of N feet` (+ other senses); `<walking|flying|swimming|climbing> speed`; feats: `Increase
your <ability> score by 1, to a maximum of 20` (+ choice «one of …»), `You gain proficiency in …`; species/subclass
features: proficiencies, resistances, senses. Attunement from `data.attunement` → `active: attuned`.

- [ ] Tests per pattern on fixtures; determinism (Review Focus 4); Review Focus 2 and 5.
- [ ] Commit «Effects migration: rule-based parser».

### Task 2: Checker

**Files:** create `tools/effects/check.py`, `tests/tools/test_effects_check.py`.

**Interfaces — produces:** `python -m tools.effects.check <...>.effects.json` → exit 0 or `key: reason` lines:
contract schema (`effects.schema.json`), homebrew `effects_problems` by building the merged draft with the real
builder, every number in the effect present in the English text (Review Focus 1), spells known (dnd or a wave-1
source_key), feature names/levels match the batch, coverage honest (`full` with a number left in the English text
that no effect covers → warning).

- [ ] Tests; commit «Effects migration: checker».

### Task 3: Import merges the overlay

**Files:** modify `src/homebrew/imports/open5e.py` (+ tests, README runbook).

- [ ] For each `*.uk.json` batch, if `<same name>.effects.json` exists, merge per source_key into the draft:
  `data.effects`, `data.item_base`, `data.magic_bonus`, `features[i].effects` by feature name+level; unknown key or
  feature → `rejected` with the key (Review Focus 3); dry run exact; re-run unchanged.
- [ ] Commit «Import: effects overlay».

### Task 4: Agent briefs

**Files:** create `translation/BRIEF-effects.md` (proposer: start from the parser's file + notes, complete what the
rules missed, mark coverage; reviewer: re-read each record's English text against the overlay, accept/reject per
record with a reason, never edit numbers without the text), with worked examples from three real batches.

- [ ] Commit «Effects migration: agent briefs».

### Task 5 (controller): data

- [ ] Run the parser on all item, feat, subclass, species batches; commit the parser output.
- [ ] Per batch: proposer agent completes the overlay → checker clean → a separate reviewer agent reviews every
  record (accept / fix list / downgrade to partial or remove); fixes go back to the proposer; ≤ 8 agents in parallel.
- [ ] Data PRs by kind (items in 2–3 PRs, feats + wave-2 in one); dry-run on the server, apply, verify counts of
  entries with effects, a few cards, catalog facets.
- [ ] Send the dnd owner the tooling paths (`tools/effects/`, `translation/BRIEF-effects.md`).
