"""The checker: an effects overlay is held to the contract, homebrew's rules and the record's English text.

    uv run python -m tools.effects.check content/open5e/item/vom-001.effects.json [... or directories]

prints a `<source_key>: <reason>` line for every problem (a problem of the file itself, or of a batch next to it that
is no batch: `<path>: <reason>`) and a
`<source_key>: warning: <reason>` line for what a person should look at; exits 1 when there is a problem, else 0.
Each overlay is read next to its English batch (`<doc>-NNN.en.json`, which must be there) and, when there is one,
its Ukrainian batch (`<doc>-NNN.uk.json`). For every record:

- the overlay is shaped as the import takes it, and merges into the English draft and into the Ukrainian one the
  way the import merges it (`homebrew.imports.effects.merge`): its `source_key` is in the batches, every feature
  is the English batch's feature at `index` (the same name and level), and the Ukrainian batch has the same features
  in the same order (their levels);
- `effects`, `item_base` and `magic_bonus` (spells resolved as the import resolves them) are valid by the pinned
  contract (`contract/effects.schema.json`), and the merged draft (the Ukrainian one when there is one) builds with
  the real builder and homebrew's `effects_problems` with no problem the draft did not have already;
- every spell is known: dnd's by its `name_en`, or a wave-1 homebrew spell by its Open5e key `{"open5e": key}`,
  which must have a Ukrainian record too (`*.uk.json`: an English-only spell is never imported, so the import would
  refuse the ref);
- every number in an effect is in the English text of its own block (M3): the record's own block (`effects`,
  `item_base`, `magic_bonus`) in the record's text, a feature's effects in that feature's text: values, ranges, DCs,
  charges, costs, levels (a level may also be one of the record's feature levels), and every number written in a
  text the sheet shows (`note`, `action`, ... in Ukrainian: their words are never compared, only their numbers). The
  Review Focus 1 rule: darkvision 60 where the text says 120 is refused. In detail:
  - a number of the text is a whole number: «1,000» and «1 000» are 1000 (never 1 or 0), «11d6» has no 1d6;
  - dice are whole dice of the text, with their modifier: `1d6+1` for «1d6 + 1», but not `1d6` (nor `1d1` for
    «1d10»);
  - a count (`uses`, `count`), charges (`charges.max`, `cost.charges`) and a recharge (`recharge.amount`) may be a
    word of the text («three charges», «regains one charge», «twice»); a count of 1 needs no word at all («once a
    day», «can't … again»);
  - a negative value needs its minus in the text («-2», «−2») or a number near «penalty» («a penalty of 2»);
  - a bonus whose target the player picks (`choose` of bonus targets, dnd e78fb62) is held to the text like any bonus:
    its `value` and `choose.count` (the targets are keys, no numbers);
  - per block, the whole numbers, the number words, the dice and the negatives (minus, «penalty», «reduced by») are the
    block's text's: a 60, a «three», a 1d8 or a -2 of another feature (or of the record's text, for a feature) states
    nothing. Only a `full` coverage's warning reads the whole record's text (all its numbers);
  - numbers are checked per block, not per sentence: a 2 of another sentence of the same text passes. Whether the
    number belongs where the effect puts it is the reviewer agents' check (`translation/BRIEF-effects.md`);
- an own language (`{"custom": {"name_en", "name_uk"}}` in a language grant's `keys` or `choose.from`, dnd 528a87b)
  has its `name_uk` in Ukrainian: the sheet shows it as it is, so one still the English (`name_en`) or with no
  Ukrainian letter is not translated;
- a background's proficiency choice (`choose` of a skill or a tool) is one its benefit lines say, read as the parser
  reads them (`tools.effects.common.background_reading`): the same category, count and options, so a pick the book
  narrows is never widened, narrowed otherwise or made up (a language pick is never one: the book's «of your choice»
  and its hinted picks are dnd's fields, `languages_any_standard` and `languages_custom_any`); its ability increases
  are the lines' (A5E's «+1 to X and one other ability score»: the ability, the pick's count and options, the value);
  and every choice and increase the lines say is granted, once;
- a record marked `full` whose English text has a number that no effect states (but a feature's level) is a
  warning: the coverage may be dishonest. A background's text is only its benefit lines of skills, tools, languages
  and ability scores here: its equipment, tables and story are dnd's fields or text, never an effect;
- the record's `coverage` is what the catalog will show for it (`shipped_coverage`: `effect_facets` of the merged
  draft, the overlay's record-level `coverage` itself never merging): a record marked `partial` that would show
  `full` («автоматично на листі»: every block it ships is `full`, or it ships no block at all, only `item_base` /
  `magic_bonus`) is refused, and so is a record marked `full` with a block it ships marked `partial`; one marked
  `full` that the catalog shows `partial` only because a feature with text has no block (its conservative rule) is a
  warning. A record that would show `none` («лише текст») claims nothing."""

import argparse
import copy
import functools
import re
import sys
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from jsonschema import Draft202012Validator

from homebrew.authoring.domain.build import build_records
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.effects import effects_problems, effects_slice, record_effects
from homebrew.authoring.domain.entry import source_entry_id
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.catalog.domain.effect_facets import FEATURE_KINDS, effect_facets
from homebrew.imports.effects import (
    DATA_FIELDS,
    OVERLAY_SUFFIX,
    Overlay,
    is_open5e_ref,
    merge,
    read_overlay,
    resolve_spells,
)
from tools.effects.common import (
    ABILITIES,
    EN_SUFFIX,
    GRANTING_BENEFITS,
    NUMBER_WORDS,
    background_benefits,
    background_reading,
    dice,
    dnd_spell_names,
    schema,
    translated_spell_keys,
    wave1_spell_keys,
)
from tools.open5e.common import read_json

UK_SUFFIX = ".uk.json"
#: The id the checker builds a record under (any valid id: the builder only checks its shape).
ENTRY_ID = "hb-checker23"
#: The keys whose numbers are no claim of the text: the format's version, a grant's id, a spell's name or key, a base
#: item's key (`item_base` is named by dnd's keys, `arrows-20`).
NOT_NUMBERS = frozenset({"format", "id", "name_en", "open5e", "homebrew", "kind", "key"})
#: Counts and a cost in charges: 1 needs no word in the text («once a day», «a creature», «can't … again», «expend a
#: charge»).
COUNTS = frozenset({"uses", "count", "charges"})
#: What may be a word of the text («three charges», «expend two charges», «regains one charge»): counts, charges
#: (`charges.max`, `cost.charges`) and a recharge (`recharge.amount`).
WORDED = COUNTS | {"max", "charges", "amount"}
#: Levels: one of the record's feature levels needs no number in the text («At 6th level» is the feature's level).
LEVELS = frozenset({"level", "level_max"})
#: Words for numbers beyond `NUMBER_WORDS` («a»/«an» are not: they are in every text).
MORE_WORDS = {"once": 1, "twice": 2, "thrice": 3, "eleven": 11, "twelve": 12}
_DIGITS = re.compile(r"\d+")
#: A whole number: with thousands separators («1,000», «1 000») or without. A plain space joins groups only when the
#: last is not followed by a hyphen or a digit (M5: «2 100-foot» is 2 and 100, never 2100).
_NUMBER = re.compile(r"(?<![\d,])\d{1,3}(?:(?:[,\u00a0\u202f]\d{3})+(?!\d)|(?: \d{3})+(?![\d\-\u2011]))|\d+")
#: Whole dice: not inside a longer number, the sides not cut short, the modifier a whole term (not the next dice).
_TEXT_DICE = re.compile(r"(?<![\d.])(\d+)\s*d\s*(\d+)(?!\d)(?:\s*([+\-\u2212])\s*(\d+)(?![\dd]))?", re.IGNORECASE)
#: A number with its minus («-2», «−2», «–2»), not a range's or a compound's dash (M2: «1–5», «11-20» stay
#: positive); a «penalty» with the numbers near it; «reduced/decreased/lowered by N».
_MINUS = re.compile(r"(?<![\w\d])[-\u2212\u2013]\s?(\d+)(?!\d)")
_REDUCED = re.compile(r"\b(?:reduc|decreas|lower)\w*\s+by\s+(\d+)(?!\d)", re.IGNORECASE)
_PENALTY = re.compile(r"penalt(?:y|ies)", re.IGNORECASE)
_NEAR = 40
#: A Ukrainian letter: an own language's `name_uk` has one.
CYRILLIC = re.compile("[а-яіїєґ]", re.IGNORECASE)
_WORD = re.compile(r"[a-z]+")
_COVERAGE = ("full", "partial")


@dataclass(frozen=True)
class Finding:
    """A problem (or a warning) of one record (`key`: its source key) or of the file (`key`: its path)."""

    key: str
    reason: str
    warning: bool = False

    def line(self) -> str:
        return f"{self.key}: {'warning: ' if self.warning else ''}{self.reason}"


@dataclass(frozen=True)
class Batches:
    """The record of a `source_key` in the English batch and, when there is a Ukrainian batch, in it."""

    english: dict[str, dict]
    ukrainian: dict[str, dict] | None


def english_path(overlay: Path) -> Path:
    return _sibling(overlay, EN_SUFFIX)


def ukrainian_path(overlay: Path) -> Path:
    return _sibling(overlay, UK_SUFFIX)


def check_file(path: Path) -> list[Finding]:
    """Everything wrong with the overlay at `path` (warnings too)."""
    if not path.name.endswith(OVERLAY_SUFFIX):
        return [Finding(str(path), f"not an effects overlay (*{OVERLAY_SUFFIX})")]
    english = english_path(path)
    if not english.exists():
        return [Finding(str(path), f"no English batch {english.name} next to it")]
    try:
        overlay = read_overlay(path)
    except ValueError as error:
        return [Finding(str(path), f"not an effects overlay: {error}")]
    if overlay is None:
        return [Finding(str(path), "no such file")]
    ukrainian = ukrainian_path(path)
    try:
        batches = Batches(_records(english), _records(ukrainian) if ukrainian.exists() else None)
    except BatchError as error:
        return [Finding(str(error.path), f"not a batch: {error.reason}")]
    return check_overlay(overlay, batches)


def check_overlay(overlay: Overlay, batches: Batches) -> list[Finding]:
    findings = [Finding(key, reason) for key, reason in overlay.broken.items()]
    for key, record in overlay.records.items():
        if key not in batches.english:
            findings.append(Finding(key, "not a record of the English batch"))
            continue
        ukrainian = None
        if batches.ukrainian is not None:
            ukrainian = batches.ukrainian.get(key)
            if ukrainian is None:
                findings.append(Finding(key, "not a record of the Ukrainian batch"))
                continue
        findings += [
            Finding(key, reason, warning) for reason, warning in check_record(record, batches.english[key], ukrainian)
        ]
    return findings


def check_record(overlay: dict, english: dict, ukrainian: dict | None = None) -> list[tuple[str, bool]]:
    """What is wrong with one overlay record (`(reason, is_warning)`), given its English batch record and, when there
    is a Ukrainian batch, its Ukrainian one."""
    try:
        target = merge(english, overlay)
    except ValueError as error:
        return [(str(error), False)]
    if ukrainian is not None:
        try:
            target = merge(ukrainian, overlay)
        except ValueError as error:
            return [(f"the Ukrainian batch: {error}", False)]
    problems = _shape_problems(overlay, english, ukrainian)
    if problems:
        return [(problem, False) for problem in problems]
    problems = _spell_problems(overlay)
    problems += _schema_problems(overlay)
    problems += _own_language_problems(overlay)
    if english["kind"] == "background":
        problems += _choice_problems(overlay, english)
    if not problems and _effect_values(overlay):
        base = ukrainian if ukrainian is not None else english
        problems += _build_problems(english["kind"], base["draft"], target["draft"])  # type: ignore[index]
    texts = _texts(english["draft"])
    problems += _number_problems(overlay, texts)
    findings = [(problem, False) for problem in problems]
    findings += _shipped_findings(english["kind"], overlay, target["draft"])  # type: ignore[index]
    findings += [(warning, True) for warning in _coverage_warnings(overlay, _coverage_texts(english, texts))]
    return findings


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.effects.check", description=__doc__.split("\n\n")[0])
    parser.add_argument("paths", nargs="+", help=f"effects overlays (*{OVERLAY_SUFFIX}) or directories of them")
    args = parser.parse_args(argv)
    failed = False
    for path in overlays(args.paths):
        for finding in check_file(path):
            failed |= not finding.warning
            sys.stdout.write(finding.line() + "\n")
    return 1 if failed else 0


def overlays(paths: Sequence[str]) -> Iterator[Path]:
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            yield from sorted(file for file in path.rglob(f"*{OVERLAY_SUFFIX}") if "_excluded" not in file.parts)
        else:
            yield path


# --------------------------------------------------------------------------------------------------- the shape


def _shape_problems(overlay: dict, english: dict, ukrainian: dict | None) -> list[str]:
    """What `merge` does not hold the record to: the coverage and notes, the English feature names, the Ukrainian
    batch's features being the English ones."""
    problems = []
    if overlay.get("coverage") not in _COVERAGE:
        problems.append(f"coverage: one of {', '.join(_COVERAGE)}, not {overlay.get('coverage')!r}")
    notes = overlay.get("notes", [])
    if not isinstance(notes, list) or not all(isinstance(note, str) for note in notes):
        problems.append("notes: a list of strings")
    features = english["draft"].get("features") or []
    for n, feature in enumerate(overlay.get("features", [])):
        found = features[feature["index"]]
        if found.get("name") != feature["name"]:
            named = f"the English feature #{feature['index']} is {found.get('name')!r}"
            problems.append(f"features.{n}: {named}, not {feature['name']!r}")
    if ukrainian is not None:
        levels = [feature.get("level") for feature in features]
        theirs = [feature.get("level") for feature in ukrainian["draft"].get("features") or []]
        if theirs != levels:
            problems.append(f"the Ukrainian features (levels {theirs}) are not the English ones (levels {levels})")
    return problems


# --------------------------------------------------------------------------------------------------- spells


def _spell_problems(overlay: dict) -> list[str]:
    problems = []
    for where, ref in _spell_refs(_effect_values(overlay)):
        if is_open5e_ref(ref):
            if ref["open5e"] not in wave1_spell_keys():
                problems.append(f"{where}: {ref['open5e']} is no wave-1 spell (content/open5e/spell)")
            elif ref["open5e"] not in translated_spell_keys():
                untranslated = "has no Ukrainian record (content/open5e/spell/*.uk.json): never imported"
                problems.append(f"{where}: {ref['open5e']} {untranslated}, so the import would refuse it")
        elif "name_en" in ref:
            if ref["name_en"] not in dnd_spell_names():
                problems.append(f"{where}: {ref['name_en']!r} is no dnd spell (its English name, as dnd spells it)")
        elif ref.get("homebrew") not in _wave1_ids():
            problems.append(f'{where}: a homebrew spell is named by its Open5e key, {{"open5e": <source_key>}}')
    return problems


def _spell_refs(values: dict) -> Iterator[tuple[str, dict]]:
    """Every spell an effect names, with its place: a `spell`, the items of a `choose.from`, of a `by_level` list."""
    for where, value in _walk(values):
        if isinstance(value, dict) and len(value) == 1 and set(value) & {"name_en", "open5e", "homebrew"}:
            yield where, value


@functools.cache
def _wave1_ids() -> frozenset[str]:
    return frozenset(source_entry_id(key) for key in wave1_spell_keys())


# --------------------------------------------------------------------------------------------------- backgrounds


def _choice_problems(overlay: dict, english: dict) -> list[str]:
    """A background's proficiency choices and ability increases held to its benefit lines: every one the overlay
    grants is one the lines say (a choice: category, count and options; an increase: the ability, or the count and
    options of its pick, and the value), and every one the lines say is granted, once."""
    reading = background_reading(english)
    said = [(choice.category, choice.count, tuple(sorted(choice.options))) for choice in reading.choices]
    left = list(said)
    increases = _book_increases(reading.ability_fixed, reading.ability_choice)
    increases_left = list(increases)
    effects = overlay.get("effects")
    grants = effects.get("grants") if isinstance(effects, dict) else None
    problems = []
    for index, grant in enumerate(grants if isinstance(grants, list) else []):
        if isinstance(grant, dict) and grant.get("type") == "ability":
            increase = _increase(grant)
            if increase in increases_left:
                increases_left.remove(increase)
                continue
            book = "ability: " + "; ".join(map(_increase_label, increases)) if increases else "none"
            problems.append(
                f"data.effects.grants.{index}: an ability bonus {_increase_label(increase)} is not one the benefit "
                f"lines say ({book})"
            )
            continue
        choose = grant.get("choose") if isinstance(grant, dict) else None
        if not isinstance(choose, dict) or grant.get("type") != "proficiency":
            continue
        category, count, chosen = grant.get("category"), choose.get("count"), choose.get("from")
        options = _options(chosen if isinstance(chosen, list) else None)
        if (category, count, options) in left:
            left.remove((category, count, options))
            continue
        listed = "any" if chosen == "any" else ", ".join(map(str, chosen)) if isinstance(chosen, list) else chosen
        book = [f"{what}: {n} from {_listed(given)}" for what, n, given in said if what == category]
        problems.append(
            f"data.effects.grants.{index}.choose: a {category} choice of {count} from {listed} is not one the benefit "
            f"lines say ({'; '.join(book) or 'none'})"
        )
    problems += [
        f"data.effects.grants: the benefit lines' {category} choice of {count} from {_listed(given)} is not granted"
        for category, count, given in left
    ]
    problems += [
        f"data.effects.grants: the benefit lines' ability bonus {_increase_label(increase)} is not granted"
        for increase in increases_left
    ]
    return problems


#: An ability increase as compared: (mode, value, the ability or None, its pick's count and options or None).
_Increase = tuple[object, object, object, object, tuple[str, ...] | None]


def _book_increases(fixed: dict[str, int], choice: int) -> list[_Increase]:
    """The increases the benefit lines say, as the parser grants them: a bonus to each fixed ability, and a pick of
    `choice` abilities (+1 each) from the other ones."""
    increases: list[_Increase] = [("bonus", value, ability, None, None) for ability, value in fixed.items()]
    if choice:
        others = tuple(sorted(key for key in ABILITIES.values() if key not in fixed))
        increases.append(("bonus", 1, None, choice, others))
    return increases


def _increase(grant: dict) -> _Increase:
    choose = grant.get("choose")
    if not isinstance(choose, dict):
        return grant.get("mode"), grant.get("value"), grant.get("ability"), None, None
    chosen = choose.get("from")
    options = _options(chosen if isinstance(chosen, list) else None)
    return grant.get("mode"), grant.get("value"), None, choose.get("count"), options


def _increase_label(increase: _Increase) -> str:
    """`+1 to wis`, `+1 to 1 of cha, con, dex, int, str` (a mode other than a bonus is named: `set 19 to str`)."""
    mode, value, ability, count, options = increase
    if mode != "bonus":
        shown = f"{mode} {value}"
    else:
        shown = f"+{value}" if isinstance(value, int) and value >= 0 else str(value)
    if count is None:
        return f"{shown} to {ability}"
    return f"{shown} to {count} of {_listed(options) if options is not None else 'any'}"


def _own_language_problems(overlay: dict) -> list[str]:
    """Every own language (`{"custom": {name_en, name_uk}}`) whose `name_uk` is still the English or has no Ukrainian
    letter."""
    problems = []
    for where, values in _effect_values(overlay).items():
        for path, value in _walk(values, where):
            if not path.endswith(".custom") or not isinstance(value, dict):
                continue
            name, english = value.get("name_uk"), value.get("name_en")
            if isinstance(name, str) and (name.strip() == str(english).strip() or not CYRILLIC.search(name)):
                problems.append(f"{path}.name_uk: «{name}» is not translated (the sheet shows it as it is)")
    return problems


def _options(options: Sequence[object] | None) -> tuple[str, ...] | None:
    """Options as compared: sorted (the book's list in any order is the book's list); None is any."""
    return None if options is None else tuple(sorted(map(str, options)))


def _listed(options: tuple[str, ...]) -> str:
    return ", ".join(options)


# --------------------------------------------------------------------------------------------------- the gate


def _effect_values(overlay: dict) -> dict:
    """What the record merges, by the draft's path: `data.effects`, `data.item_base`, `data.magic_bonus`,
    `features.<index>.effects`."""
    values = {f"data.{name}": overlay[name] for name in DATA_FIELDS if name in overlay}
    for feature in overlay.get("features", []):
        values[f"features.{feature['index']}.effects"] = feature["effects"]
    return values


def _schema_problems(overlay: dict) -> list[str]:
    """The pinned contract's word on each merged value, every wave-1 spell as the id its entry has."""
    draft = {"data": {name: overlay[name] for name in DATA_FIELDS if name in overlay}, "features": []}
    for feature in overlay.get("features", []):
        draft["features"].append({"effects": feature["effects"]})
    resolve_spells(draft, source_entry_id)
    problems = []
    values = {f"data.{name}": value for name, value in draft["data"].items()}
    for feature, original in zip(draft["features"], overlay.get("features", []), strict=True):
        values[f"features.{original['index']}.effects"] = feature["effects"]
    for where, value in values.items():
        definition = "effects" if where.endswith("effects") else where.removeprefix("data.")
        for error in sorted(_validator(definition).iter_errors(value), key=lambda error: list(error.absolute_path)):
            path = ".".join([where, *map(str, error.absolute_path)])
            problems.append(f"{path}: {error.message} (contract/effects.schema.json)")
    return problems


@functools.cache
def _validator(definition: str) -> Draft202012Validator:
    return Draft202012Validator({"$defs": schema()["$defs"], "$ref": f"#/$defs/{definition}"})


@functools.cache
def _contract() -> JsonFormatContract:
    return JsonFormatContract.load(repo_contract_dir())


def _build_problems(kind: str, before: dict, after: dict) -> list[str]:
    """The problems the merged draft has and the draft did not: the builder's (the contract and the rules) and,
    since the builder stops at a subspecies without its parent, homebrew's `effects_problems` on their own."""
    resolved = _with_spells(after)
    try:
        merged = Draft.from_json(resolved)
    except ValueError as error:
        return [f"the merged draft: {error}"]
    found = _problems(kind, merged) - _problems(kind, Draft.from_json(_with_spells(before)))
    return [f"{path}: {message}" for path, message in sorted(found)]


def _with_spells(draft: dict) -> dict:
    resolved = copy.deepcopy(draft)
    resolve_spells(resolved, source_entry_id)
    return resolved


def _problems(kind: str, draft: Draft) -> set[tuple[str, str]]:
    built = build_records(ENTRY_ID, kind, draft, _contract())
    found = {(problem.path, problem.message_uk) for problem in built} if isinstance(built, list) else set()
    data = draft.data if isinstance(draft.data, dict) else {}
    return found | {(problem.path, problem.message_uk) for problem in effects_problems(kind, data, draft.features)}


# --------------------------------------------------------------------------------------------------- numbers


@dataclass(frozen=True)
class Block:
    """What one block's text states (M3): its whole numbers, its words for numbers, its dice (canonical) and the
    numbers it says are negative."""

    digits: frozenset[int] = frozenset()
    words: frozenset[int] = frozenset()
    dice: frozenset[str] = frozenset()
    negatives: frozenset[int] = frozenset()


@dataclass(frozen=True)
class Texts:
    """The record's English text, as the numbers check reads it: its whole numbers (all of it: what a `full` coverage
    is held to), its feature levels, and per block (M3) the numbers, number words, dice and negatives of the record's
    own text (`record`) and of each feature's (`features`)."""

    digits: frozenset[int]
    levels: frozenset[int]
    record: Block = Block()
    features: tuple[Block, ...] = ()

    def block_at(self, where: str) -> Block:
        """The text that may state a number at `where` (M3): a feature's block (`features.<index>.…`) is held to that
        feature's text, the record's own block (`data.…`) to the record's text; a number or word elsewhere in the
        record states nothing there."""
        head, _, rest = where.partition(".")
        if head != "features":
            return self.record
        index = rest.split(".", 1)[0]
        if not index.isdecimal() or int(index) >= len(self.features):
            return Block()
        return self.features[int(index)]


def _texts(draft: dict) -> Texts:
    features = draft.get("features") or []
    text = " ".join([draft.get("text_uk") or "", *(feature.get("text_uk") or "" for feature in features)])
    words = {**NUMBER_WORDS, **MORE_WORDS}
    words.pop("a"), words.pop("an")

    def digits_of(part: str) -> frozenset[int]:
        # A die's count and sides are no number of the text (M1): `1d6` states no 6.
        return frozenset(numbers_of(_TEXT_DICE.sub(" ", part)))

    def negatives_of(part: str) -> frozenset[int]:
        negatives = {int(digits) for digits in (*_MINUS.findall(part), *_REDUCED.findall(part))}
        for penalty in _PENALTY.finditer(part):
            negatives |= set(numbers_of(part[max(0, penalty.start() - _NEAR) : penalty.end() + _NEAR]))
        return frozenset(negatives)

    def block_of(part: str) -> Block:
        return Block(
            digits_of(part),
            frozenset(words[word] for word in _WORD.findall(part.lower()) if word in words),
            frozenset(dice_of(part)),
            negatives_of(part),
        )

    return Texts(
        digits=digits_of(text),
        levels=frozenset(feature["level"] for feature in features if isinstance(feature.get("level"), int)),
        record=block_of(draft.get("text_uk") or ""),
        features=tuple(block_of(feature.get("text_uk") or "") for feature in features),
    )


def numbers_of(text: str) -> list[int]:
    """The whole numbers of a text, a thousands separator taken out («1,000» is 1000)."""
    return [number for _, number in _numbers_at(text)]


def _numbers_at(text: str) -> list[tuple[re.Match[str], int]]:
    return [(found, int(re.sub(r"\D", "", found[0]))) for found in _NUMBER.finditer(text)]


def dice_of(text: str) -> list[str]:
    """The whole dice of a text, as the contract writes them (`1d6 + 1` → `1d6+1`, `2d4 − 1` → `2d4-1`)."""
    found = []
    for count, sides, sign, add in _TEXT_DICE.findall(text):
        modifier = f"{'+' if sign == '+' else '-'}{int(add)}" if sign else ""
        found.append(f"{int(count)}d{int(sides)}{modifier}")
    return found


def _number_problems(overlay: dict, texts: Texts) -> list[str]:
    problems = []
    for where, value in _walk(_effect_values(overlay)):
        key = where.rsplit(".", 1)[-1]
        for number in _stated(value, key):
            if not _in_text(number, key, texts, texts.block_at(where)):
                problems.append(f"{where}: {number} is not in the English text")
    return problems


def _stated(value: object, key: str) -> list[int | str]:
    """The numbers a leaf of an effect states: an integer, dice (as written), every number in a text."""
    if key in NOT_NUMBERS or isinstance(value, bool):
        return []
    if isinstance(value, int):
        return [value]
    if isinstance(value, str):
        if dice(value) is not None:
            return [value]
        # A sheet text's dice are whole dice of the text, its other numbers keep their signs (M4): «−2 до КЗ» states
        # −2, which needs its minus in the English text.
        rest = _TEXT_DICE.sub(" ", value)
        minus = {match.start(1) for match in _MINUS.finditer(rest)}
        signed = [-number if found.start() in minus else number for found, number in _numbers_at(rest)]
        return [*dice_of(value), *signed]
    return []


def _in_text(number: int | str, key: str, texts: Texts, block: Block) -> bool:
    if isinstance(number, str):
        return dice(number) == number and number.lower() in block.dice
    if key in COUNTS and number == 1:
        return True
    if key in LEVELS and number in texts.levels:
        return True
    if number < 0:
        return -number in block.negatives
    return number in block.digits or (key in WORDED and number in block.words)


def _walk(value: object, where: str = "") -> Iterator[tuple[str, object]]:
    """Every value under `value` with its path (a `by_level` key is a number too: its level)."""
    if isinstance(value, dict):
        for key, item in value.items():
            path = f"{where}.{key}" if where else str(key)
            if where.endswith("by_level"):
                yield f"{path}.level", int(key) if str(key).isdecimal() else key
            yield path, item
            yield from _walk(item, path)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            path = f"{where}.{index}"
            yield path, item
            yield from _walk(item, path)


# --------------------------------------------------------------------------------------------------- coverage


def _coverage_warnings(overlay: dict, texts: Texts) -> list[str]:
    """A record marked `full` whose English text has numbers no effect states (but a feature's level)."""
    if overlay.get("coverage") != "full":
        return []
    stated: set[int] = set()
    for where, value in _walk(_effect_values(overlay)):
        for number in _stated(value, where.rsplit(".", 1)[-1]):
            stated |= {abs(number)} if isinstance(number, int) else set(numbers_of(number))
    left = sorted(texts.digits - stated - texts.levels)
    if not left:
        return []
    return [f"coverage is full, but no effect states {', '.join(map(str, left))} of the English text"]


def _coverage_texts(english: dict, texts: Texts) -> Texts:
    """The text a `full` coverage is held to: a background's benefit lines its effects come of, else the record's."""
    if english["kind"] != "background":
        return texts
    lines = background_benefits(english["draft"].get("text_uk") or "")
    granting = " ".join(line["desc"] for line in lines if line["type"] in GRANTING_BENEFITS)
    return _texts({"text_uk": granting})


def shipped_coverage(kind: str, draft: dict) -> str | None:
    """The coverage the catalog shows for the record built from `draft` (the merged one): `full` («автоматично на
    листі»), `partial` or `none` («лише текст»), as `effect_facets` makes it of the slice `effects_slice` cuts from
    the record (a feature kind's features as `data.homebrew.features`); None for a kind that grants nothing."""
    data = draft.get("data") if isinstance(draft.get("data"), dict) else {}
    record = {**data}
    if kind in FEATURE_KINDS:
        features = [feature for feature in draft.get("features") or [] if isinstance(feature, dict)]
        record["homebrew"] = {
            "features": [{"text": feature.get("text_uk"), "effects": feature.get("effects")} for feature in features]
        }
    sliced = effects_slice({"data": record})
    return effect_facets(kind, data.get("item_type"), sliced["data"], record_effects(sliced)).get("coverage")


def _shipped_findings(kind: str, overlay: dict, draft: dict) -> list[tuple[str, bool]]:
    """The record's `coverage` against what the catalog will show for it (`shipped_coverage`)."""
    declared, shipped = overlay.get("coverage"), shipped_coverage(kind, draft)
    blocks = _shipped_blocks(kind, draft)
    if declared == "partial" and shipped == "full":
        why = (
            "every effects block it ships is full: mark the block whose text is left partial"
            if blocks
            else "it ships item_base / magic_bonus and no effects block to say partial: express what is left in a "
            "block marked partial, or merge nothing (text only)"
        )
        return [(f"coverage is partial, but the catalog would show it full (automatic on the sheet): {why}", False)]
    if declared == "full" and shipped == "partial":
        partial = [where for where, block in blocks if block.get("coverage") != "full"]
        if partial:
            return [(f"coverage is full, but {', '.join(partial)} is partial", False)]
        left = "a feature with text has no effects block"
        return [(f"coverage is full, but the catalog would show it partial: {left}", True)]
    return []


def _shipped_blocks(kind: str, draft: dict) -> list[tuple[str, dict]]:
    """The effects blocks the record built from `draft` has, with their places."""
    data = draft.get("data") if isinstance(draft.get("data"), dict) else {}
    found = [("data.effects", data["effects"])] if isinstance(data.get("effects"), dict) else []
    if kind in FEATURE_KINDS:
        for index, feature in enumerate(draft.get("features") or []):
            if isinstance(feature, dict) and isinstance(feature.get("effects"), dict):
                found.append((f"features.{index}.effects", feature["effects"]))
    return found


# --------------------------------------------------------------------------------------------------- files


def _sibling(overlay: Path, suffix: str) -> Path:
    if not overlay.name.endswith(OVERLAY_SUFFIX):
        raise ValueError(f"{overlay}: not an effects overlay (*{OVERLAY_SUFFIX})")
    return overlay.with_name(overlay.name[: -len(OVERLAY_SUFFIX)] + suffix)


class BatchError(ValueError):
    """A batch next to an overlay that is no batch: not JSON, or not `{"records": [...]}` of records with a draft."""

    def __init__(self, path: Path, reason: str) -> None:
        super().__init__(f"{path}: {reason}")
        self.path, self.reason = path, reason


def _records(path: Path) -> dict[str, dict]:
    """The records of the batch at `path` by `source_key`; `BatchError` when it is no batch."""
    try:
        batch = read_json(path)
    except (OSError, ValueError) as error:  # a JSON or UTF-8 error is a ValueError
        raise BatchError(path, str(error)) from None
    records = batch.get("records") if isinstance(batch, dict) else None
    if not isinstance(records, list):
        raise BatchError(path, 'expected {"records": [...]}')
    found = {}
    for index, record in enumerate(records):
        valid = isinstance(record, dict) and isinstance(record.get("source_key"), str)
        if not valid or not isinstance(record.get("draft"), dict) or not isinstance(record.get("kind"), str):
            raise BatchError(path, f"records.{index}: not a record with a source_key, a kind and a draft")
        found[record["source_key"]] = record
    return found


if __name__ == "__main__":
    raise SystemExit(main())
