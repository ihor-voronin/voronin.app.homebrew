"""The rule-based parser: proposals of what an Open5e record grants, read from its English text (spec §8.2).

    uv run python -m tools.effects.parse [--force] content/open5e/item/vom-001.en.json [...]

writes `content/open5e/item/vom-001.effects.json` next to each batch (a directory: every `*.en.json` in it). An
overlay already there is the agents' completed work: it is never overwritten without `--force` (the batch is skipped
with a line saying so, and the exit code is 1):

    {"notes": [...]?, "records": [{"source_key", "item_base"?, "magic_bonus"?, "effects"?,
                                   "features"?: [{"name", "level", "index", "effects"}], "coverage", "notes": [...]}]}

Only records where a rule matched are there; `notes` are what the parser saw but could not express (for the agents
that complete the overlay). The parser is conservative: a number only goes into an effect when an unconditional
sentence says it; a conditional one («against undead», «while raging», «for 1 hour», an option to choose) is a note,
never a numeric effect. Every number in an effect is in the record's English text. Grant ids are `<type>-<n>`,
numbered per record in text order (the record's text, then its features'), so the same text gives the same file.
A feature is named by its English name, its level and its `index`, its position in the record's `features` (the
same in the Ukrainian batch): the import matches it by `index` and level, since the Ukrainian name differs
(`homebrew.imports.effects`), and `tools.effects.check` matches all three against the English batch.

A background's effects are what its benefit lines narrow, read back from its English text as the mapper read them
(`tools.effects.common.background_reading`, Open5e's typed benefits through `read_benefits`): a `proficiency` grant
`choose {count, from}` per narrowed choice (`from: "any"` when any language will do), an `ability` bonus per A5E fixed
increase and one `ability` bonus `choose` from the other five abilities for A5E's «and one other ability score». They
come in the order the record's «Choice by the book» line says them (skills, tools, languages, ability scores); a
benefit line the reader cannot read whole is a note, never a guess. A background with nothing narrowed has no record:
its fixed proficiencies and `*_any` counts are dnd's fields (`mechanics`).

The effects texts the sheet shows (`note`, `action`, `feature`, `on_empty`) are Ukrainian, so the parser writes none
of them: those are the agents' (`translation/BRIEF-effects.md`). A wave-1 homebrew spell is named
`{"open5e": <source_key>}`; the import resolves it to `{"homebrew": <entry id>}` (as wave 2 does for subclass
spells)."""

import argparse
import functools
import re
import sys
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from homebrew.authoring.domain.effects import item_base as ordered_item_base
from homebrew.authoring.domain.effects import parse_effects
from tools.effects.common import (
    ABILITIES,
    EN_SUFFIX,
    SpellIndex,
    background_reading,
    bonus_targets,
    dice,
    enum,
    item_base_keys,
    number,
    overlay_path,
    proficiency_keys,
    skill_names,
    spell_index,
)
from tools.open5e.common import read_json, write_json

#: The file's own note when a record names a wave-1 homebrew spell.
OPEN5E_SPELLS_NOTE = (
    'Spells {"open5e": <source_key>} are wave-1 homebrew spells (content/open5e/spell): the import resolves each to '
    '{"homebrew": <entry id>} before building, as it does for subclass spells.'
)
#: Item types whose effects are temporary (owner's decision 2): text only, never an effect.
TEMPORARY_ITEMS = ("potion", "scroll")
MAGIC_BASES = ("armor", "shield", "weapon", "ammunition")

_I = re.IGNORECASE
_ABILITY = r"(?:Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma)"
_N = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)"
#: What a sentence may say about the item itself without being a condition: the item's state is `active`.
_ITEM_STATE = re.compile(
    r"\b(?:while|when|as long as)\s+(?:you(?:'re|\s+are)?\s+)?(?:wearing|holding|wielding|carrying|attuned\s+to|wear|"
    r"hold|wield|carry)\b[^,.;:]*?\b(?:this|these|the|it|them|its|your)\b(?:(?!\b(?:and|or|in|on|while|when)\b)[^,.;:])*",
    _I,
)
#: Where a clause of a sentence starts («…, and you have …»; «…; you …»).
_CLAUSE_JOIN = re.compile(r",\s*(?:and|but)\s+|;\s*", _I)
#: An opening phrase that is the condition of every clause after it.
_OPENING = re.compile(
    r"\W*(?:while|when|whenever|if|as\s+long\s+as|until|unless|during|after|before|once|as\s+an?\s+\w+|for)\b", _I
)
_BENIGN = re.compile(
    r"\bif\s+you\s+(?:don't|do\s+not)\s+already\s+have\s+(?:it|this\s+proficiency)"
    r"|\bif\s+you\s+(?:aren't|are\s+not)\s+already\s+proficient(?:\s+with\s+it)?"
    r"|\bcan\s+be\s+(?:wielded|used)\s+as\s+a\s+magic\s+[\w-]+(?:\s+[\w-]+)?"
    r"|\bfunctions\s+as\s+a\s+magic\s+[\w-]+(?:\s+[\w-]+)?"
    r"|\byou\s+gain\s+the\s+following\s+benefits",
    _I,
)
#: A sentence's level intro («Beginning at 11th level, …»): the feature's own level is no condition, another one is.
_LEVEL_INTRO = re.compile(
    r"\W*(?:also\s+)?(?:(?:starting|beginning)\s+)?at\s+(?P<n>\d+)(?:st|nd|rd|th)\s+level(?:\s+in\s+this\s+class)?"
    r"\s*,?\s*",
    _I,
)
#: What makes a numeric effect conditional or not the character's own (owner's decision 9: a note, never a number).
_CONDITION = re.compile(
    r"\b(?:against|if|when|whenever|until|unless|while|during|after|before|as\s+long\s+as|as\s+if|instead|except|"
    r"from|on\s+a\s+(?:hit|failed|successful)|in\s+(?:dim\s+light|darkness|bright\s+light|sunlight)|underwater|"
    r"rag(?:e|es|ing)|for\s+(?:\d+|one|an?|the\s+next)\s+(?:rounds?|minutes?|hours?|days?|turns?|weeks?)|"
    r"can|could|may|might|must|action|reaction|expend|spend|charges?|creatures?|ally|allies|target|friendly|beasts?|"
    r"familiar|mount|companion|enem(?:y|ies)|foes?|temporar(?:y|ily))\b",
    _I,
)
#: What makes it conditional when it comes after the match, in its own clause («damage dealt by the breath weapons
#: of dragons», «possessed by undead», «damage that originates from a plant»); before the match «by» is no condition
#: («Favored by those with ties to nature», «your hit point maximum is reduced by 5»).
_TAIL_CONDITION = re.compile(r"\b(?:by|dealt\s+by|caused\s+by|originat\w*)\b", _I)
#: The same for a spell an entry lets you cast: casting is an action and may cost charges, but not «if»/«when».
_SPELL_CONDITION = re.compile(
    r"\b(?:against|if|when|whenever|unless|while|during|after|before|as\s+long\s+as|as\s+if|instead|except|"
    r"creatures?|ally|allies|target|beasts?|familiar|mount|companion|it\s+can|they\s+can)\b",
    _I,
)
#: Where an option to choose starts: what follows in the text is one option among several.
_ALTERNATIVES = re.compile(
    r"\bchoose\s+(?:one|which|two)\s+(?:of\s+the\s+following|of\s+these|blessing|option)|\bchoose\s+which\b|"
    r"\bselect\s+one\s+of\s+the\s+following|\bfollowing\s+options\b|\bone\s+of\s+the\s+following\b(?!\s+spells)",
    _I,
)
#: Several versions of an item in one text (`Spearbiter (Uncommon). … (Rare).`).
_VERSION = re.compile(r"\((?:Common|Uncommon|Rare|Very Rare|Legendary)\)\.")
#: Where the match's clause ends: another clause with its own subject («…, and you have …»), not the rest of a list
#: («charmed, frightened, or possessed by undead» goes on).
_CLAUSE_END = re.compile(
    r";|,\s*(?:but|which)\b|,\s*and,|,\s*(?:(?:and|or|so),?\s+)?(?:you|your|it|its|the|this|each|if|when|whenever|while|"
    r"in\s+addition)\b|\.(?:\s|$)|\n",
    _I,
)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[\"'(*\-•A-Z])|\n+")
_BULLET = re.compile(r"\s*[-•*]\s")
_NUMBER = re.compile(r"\d+")
#: Numbers that are no mechanics: book titles.
_NOT_MECHANICS = re.compile(r"Deep Magic for 5th Edition|5th Edition|Tome of Beasts \d|Creature Codex", _I)

_BONUS = re.compile(r"\+\s?(\d+) bonus to\s+", _I)
_LIST_JOIN = re.compile(r"\s*(?:,\s*and|,\s*or|,|\band\b|\bor\b)\s*(?:to\s+)?", _I)
_UNARMORED = re.compile(
    r"\b(?:if|while)\s+you\s+(?:are\s+|aren't\s+|are\s+not\s+)?(?:wearing|wear|using|use|wielding|wield)\s+"
    r"(?P<first>no\s+armor|no\s+shield|armor|a\s+shield)(?:\s+(?:and|or)\s+(?:are\s+)?(?:using|use|wielding|wield|"
    r"wearing|wear)\s+(?P<second>no\s+shield|no\s+armor|a\s+shield|armor))?",
    _I,
)


@dataclass(frozen=True)
class Target:
    """One thing a `+N bonus to …` names: `kind` is `bonus` (a `bonus` grant to `target`), `ac`, `magic` (attack and
    damage rolls with the item itself) or `review` (what the parser leaves to the agents)."""

    kind: str
    target: str = ""
    why: str = ""


def _skill_alternation() -> str:
    return "|".join(sorted((re.escape(name) for name in skill_names()), key=len, reverse=True))


_SKILL = rf"(?:{_skill_alternation()})"
_TARGETS: tuple[tuple[re.Pattern, Callable[[re.Match], Target]], ...] = (
    (
        re.compile(
            r"attack\s+and\s+damage\s+rolls(?:\s+made)?\s+with\s+(?:it\b|this\s+(?:[\w-]+,?\s+){0,2}[\w-]+)", _I
        ),
        lambda m: Target("magic", why=m.group(0)),
    ),
    (
        re.compile(r"(?:the\s+)?attack\s+(?:and|or)\s+damage\s+rolls\b(?:[^,.;]*)", _I),
        lambda m: Target("review", why="a bonus to attack and damage rolls not of this item"),
    ),
    (re.compile(r"(?:your\s+)?spell\s+attack\s+rolls", _I), lambda m: Target("bonus", "attack:spell")),
    (
        re.compile(r"(?:the\s+)?attack\s+rolls(?:\s+(?:made\s+)?with\s+(?:it\b|this\s+[\w\s,-]+))?", _I),
        lambda m: Target("review", why="a bonus to attack rolls only (not damage)"),
    ),
    (
        re.compile(r"(?:the\s+)?damage(?:\s+rolls)?(?:\s+(?:made\s+)?with\s+[\w\s,-]+)?", _I),
        lambda m: Target("review", why="a bonus to damage only"),
    ),
    (
        re.compile(
            r"(?:your\s+)?spell\s+save\s+DCs?|(?:the\s+)?(?:saving\s+throw\s+)?DCs?\s+(?:of|for)\s+your\s+spells", _I
        ),
        lambda m: Target("bonus", "spell_dc"),
    ),
    (re.compile(r"(?:your\s+)?(?:AC|Armor\s+Class)\b", _I), lambda m: Target("ac")),
    (
        re.compile(rf"(?P<ab>{_ABILITY})\s+saving\s+throws", _I),
        lambda m: Target("bonus", f"saving_throws:{ABILITIES[m['ab'].lower()]}"),
    ),
    (re.compile(r"(?:all\s+)?saving\s+throws", _I), lambda m: Target("bonus", "saving_throws")),
    (re.compile(r"(?:all\s+)?ability\s+checks", _I), lambda m: Target("bonus", "ability_checks")),
    (re.compile(r"initiative(?:\s+rolls)?", _I), lambda m: Target("bonus", "initiative")),
    (
        re.compile(rf"(?:your\s+)?passive\s+(?:{_ABILITY}\s+\()?(?P<skill>{_SKILL})\)?(?:\s+score)?", _I),
        lambda m: Target("bonus", f"passive:{skill_names()[m['skill'].lower()]}"),
    ),
    (
        re.compile(rf"(?:{_ABILITY}\s+\()?(?P<skill>{_SKILL})\)?\s+checks", _I),
        lambda m: Target("bonus", f"skill:{skill_names()[m['skill'].lower()]}"),
    ),
)


@dataclass
class Sentence:
    start: int
    end: int
    #: The list header a bullet line is under (`… you gain the following benefits:`), else "".
    header: str = ""
    #: A bullet line under no header (the sentence before it doesn't end with «:»): what it is a list of is unknown.
    orphan: bool = False


@dataclass
class Found:
    """What one text gave: grants by position, notes, the spans of text an expressed effect says."""

    grants: list[tuple[int, int, dict]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    spans: list[tuple[int, int]] = field(default_factory=list)
    charges: dict | None = None
    magic: list[tuple[int, int]] = field(default_factory=list)
    open5e_spells: bool = False

    def grant(self, position: int, grant: dict, span: tuple[int, int] | None = None) -> None:
        self.grants.append((position, len(self.grants), grant))
        if span is not None:
            self.spans.append(span)


@dataclass
class Text:
    """A text and its sentences, and what the parser knows of the entry it belongs to."""

    text: str
    kind: str  # item, feat, feature
    spells: SpellIndex
    data: dict = field(default_factory=dict)
    level: int | None = None
    sentences: list[Sentence] = field(default_factory=list)
    found: Found = field(default_factory=Found)

    def __post_init__(self) -> None:
        self.sentences = _sentences(self.text)
        alternatives = _ALTERNATIVES.search(self.text)
        self.alternatives_from = alternatives.start() if alternatives else len(self.text) + 1

    def sentence(self, position: int) -> Sentence:
        for sentence in self.sentences:
            if sentence.start <= position < sentence.end:
                return sentence
        return Sentence(position, len(self.text))

    def snippet(self, position: int) -> str:
        sentence = self.sentence(position)
        words = " ".join(self.text[sentence.start : sentence.end].split())
        return words if len(words) <= 200 else words[:197] + "..."

    def note(self, position: int, label: str) -> None:
        line = f"{label}: «{self.snippet(position)}»"
        if line not in self.found.notes:
            self.found.notes.append(line)

    def window(self, start: int, end: int, *, tail: bool = True) -> str:
        """What the sentence says around a match: its list header, its opening phrase («While …,», «When …,»), the
        match's own clause before and after it; the item's own state and benign phrases taken out. Another clause
        of the sentence («…, and you have …») is not the match's condition."""
        sentence = self.sentence(start)
        before = self.text[sentence.start : start]
        intro = _LEVEL_INTRO.match(before)
        if intro and self.level is not None and int(intro["n"]) == self.level:
            before = before[intro.end() :]
        cuts = list(_CLAUSE_JOIN.finditer(before))
        lead = ""
        if cuts:
            opening = _OPENING.match(before)
            lead = before[: before.index(",")] if opening and "," in before else ""
            before = before[cuts[-1].end() :]
        after = self.tail(start, end) if tail else ""
        context = f"{sentence.header} {lead} {before} {after}"
        return _BENIGN.sub(" ", _ITEM_STATE.sub(" ", context))

    def tail(self, start: int, end: int) -> str:
        """The rest of the match's clause after it."""
        sentence = self.sentence(start)
        clause = _CLAUSE_END.search(self.text, end, sentence.end)
        return self.text[end : clause.start() if clause else sentence.end]

    def conditional(self, start: int, end: int, *, tail: bool = True) -> bool:
        if start > self.alternatives_from or self.unanchored(start):
            return True
        after = _ITEM_STATE.sub(" ", self.tail(start, end)) if tail else ""
        return bool(_TAIL_CONDITION.search(after) or _CONDITION.search(self.window(start, end, tail=tail)))

    def unanchored(self, position: int) -> bool:
        """Whether the sentence at `position` is a bullet under no header, or opens at another level than the
        feature's («At 6th level, …» in a 1st-level feature): what it says holds then is not known."""
        sentence = self.sentence(position)
        intro = _LEVEL_INTRO.match(self.text, sentence.start, sentence.end)
        other_level = intro is not None and self.level is not None and int(intro["n"]) != self.level
        # A feat's bullets are the feat's benefits, whatever the sentence before them says.
        return (sentence.orphan and self.kind != "feat") or other_level

    def start_conditional_spell(self, position: int) -> bool:
        """Whether a spell cast at `position` has a condition before it, or is no cast of yours."""
        sentence = self.sentence(position)
        before = _BENIGN.sub(" ", _ITEM_STATE.sub(" ", f"{sentence.header} {self.text[sentence.start : position]}"))
        if position > self.alternatives_from or self.unanchored(position) or _SPELL_CONDITION.search(before):
            return True
        return not re.search(r"\byou\b", before, _I)


def _sentences(text: str) -> list[Sentence]:
    sentences: list[Sentence] = []
    start = 0
    header = ""
    in_bullet = False
    separator = ""
    for match in [*_SENTENCE_END.finditer(text), None]:
        end = match.start() if match else len(text)
        if end > start:
            body = text[start:end]
            if _BULLET.match(body) or (in_bullet and "\n" not in separator):
                # A bullet, or a sentence of the bullet's own line (its item goes on): under the same header.
                sentences.append(Sentence(start, end, header, orphan=not header))
                in_bullet = True
            else:
                # A header ends with «:», or has its first bullet inline («… benefits: - You have …»).
                inline = re.search(r":\s*[-•*]\s", body)
                header = body if body.rstrip().endswith(":") else body[: inline.start() + 1] if inline else ""
                sentences.append(Sentence(start, end))
                in_bullet = False
        separator = match.group(0) if match else ""
        start = match.end() if match else len(text)
    return sentences


# ---------------------------------------------------------------------------------------------------- bonuses


@dataclass(frozen=True)
class Bonus:
    """One `+N bonus to …`: where it is in the text, its value, the AC's `when`, and whether it has a condition."""

    start: int
    end: int
    value: int
    when: tuple[str, ...]
    conditional: bool


def _bonuses(text: Text) -> None:
    for match in _BONUS.finditer(text.text):
        targets, end = _targets(text.text, match.end())
        if not targets:
            continue
        when, end_when = _when(text.text, end, text.sentence(match.start()).end)
        if "or" in _joins(text.text[match.end() : end]):
            text.note(match.start(), "bonus with a choice of targets")
            continue
        conditional = text.conditional(match.start(), max(end, end_when))
        bonus = Bonus(match.start(), end, int(match[1]), tuple(when), conditional)
        for target in targets:
            _bonus(text, bonus, target)


def _joins(targets: str) -> set[str]:
    return {word.lower() for word in re.findall(r"\b(and|or)\b", targets, _I)}


def _targets(text: str, start: int) -> tuple[list[Target], int]:
    """The targets a `+N bonus to` lists from `start`, and where the list ends."""
    found: list[Target] = []
    position = start
    while True:
        for pattern, make in _TARGETS:
            match = pattern.match(text, position)
            if match:
                found.append(make(match))
                position = match.end()
                break
        else:
            return found, position
        join = _LIST_JOIN.match(text, position)
        if not join or join.end() == position:
            return found, position
        nxt = any(pattern.match(text, join.end()) for pattern, _ in _TARGETS)
        if not nxt:
            return found, position
        position = join.end()


def _when(text: str, start: int, stop: int) -> tuple[list[str], int]:
    """`armor_class.when` from «if you are using no shield» / «while you wear no armor …» right after the AC."""
    match = _UNARMORED.search(text, start, stop)
    if match is None or text[start : match.start()].strip(" ,") != "":
        return [], start
    parts = [part.lower() for part in (match["first"], match["second"]) if part]
    if not all(part.startswith("no") for part in parts):
        return [], start
    when = []
    if any("armor" in part for part in parts):
        when.append("unarmored")
    if any("shield" in part for part in parts):
        when.append("no_shield")
    return when, match.end()


def _bonus(text: Text, bonus: Bonus, target: Target) -> None:
    span = (bonus.start, bonus.end)
    if bonus.conditional:
        text.note(bonus.start, f"+{bonus.value} bonus with a condition (note, not a number)")
        return
    if target.kind == "review":
        text.note(bonus.start, f"+{bonus.value}: {target.why}")
        return
    # The item's own +N: a weapon's attack and damage, an armor's or a shield's AC (`magic_bonus`, not an effect).
    own_ac = target.kind == "ac" and _base_kind(text.data) in ("armor", "shield") and not bonus.when
    if target.kind == "magic" or (text.kind == "item" and own_ac):
        text.found.magic.append((bonus.value, bonus.start))
        text.found.spans.append(span)
        return
    if target.kind == "ac":
        grant: dict = {"type": "armor_class", "mode": "bonus", "value": bonus.value}
        if bonus.when:
            grant["when"] = list(bonus.when)
        text.found.grant(bonus.start, grant, span)
        return
    if target.target in bonus_targets():
        text.found.grant(bonus.start, {"type": "bonus", "target": target.target, "value": bonus.value}, span)


def _special_bonuses(text: Text) -> None:
    """Bonuses said otherwise than `+N bonus to …`: initiative (a feat's «When rolling initiative you gain a +5
    bonus») and passive scores («Your passive Perception and passive Investigation scores increase by 5»)."""
    initiative = re.compile(
        r"\bwhen\s+(?:rolling|you\s+roll)\s+initiative,?\s+you\s+(?:gain|have|get)\s+a\s+\+(\d+)\s+bonus", _I
    )
    for match in initiative.finditer(text.text):
        if text.conditional(match.start(), match.end()):
            text.note(match.start(), "initiative bonus with a condition")
            continue
        text.found.grant(
            match.start(), {"type": "bonus", "target": "initiative", "value": int(match[1])}, match.span()
        )
    passive = re.compile(
        rf"\byour\s+passive\s+(?P<a>{_SKILL})(?:\s+and\s+passive\s+(?P<b>{_SKILL}))?\s+scores?\s+increases?\s+by\s+"
        r"(?P<n>\d+)",
        _I,
    )
    spell_dc = re.compile(
        r"\b(?:the\s+save\s+DC\s+(?:for|of)\s+your\s+spells|your\s+spell\s+save\s+DC)\s+increases\s+by\s+(?P<n>\d+)",
        _I,
    )
    for match in spell_dc.finditer(text.text):
        if text.conditional(match.start(), match.end()):
            text.note(match.start(), "spell save DC bonus with a condition")
            continue
        grant = {"type": "bonus", "target": "spell_dc", "value": int(match["n"])}
        text.found.grant(match.start(), grant, match.span())
    for match in _AC_BASE.finditer(text.text):
        _armor_class_base(text, match)
    for match in passive.finditer(text.text):
        if text.conditional(match.start(), match.end()):
            text.note(match.start(), "passive score bonus with a condition")
            continue
        for skill in (match["a"], match["b"]):
            if skill:
                key = skill_names()[skill.lower()]
                grant = {"type": "bonus", "target": f"passive:{key}", "value": int(match["n"])}
                text.found.grant(match.start(), grant, match.span())


#: «While you are wearing no armor and not wielding a shield, your Armor Class equals 16 + your Dexterity modifier».
_AC_BASE = re.compile(
    rf"\b(?:while|if)\s+you\s+are\s+(?P<when>wearing\s+no\s+armor(?:\s+and\s+(?:not\s+wielding\s+a|using\s+no|wielding\s+no)"
    rf"\s+shield)?),\s+your\s+(?:AC|Armor\s+Class)\s+(?:equals|is)\s+(?P<n>\d+)\s+\+\s+your\s+(?P<ab>{_ABILITY})"
    r"\s+modifier",
    _I,
)


def _armor_class_base(text: Text, match: re.Match) -> None:
    if text.conditional(match.start(), match.end()):
        text.note(match.start(), "armor class formula with a condition")
        return
    when = ["unarmored", "no_shield"] if "shield" in match["when"].lower() else ["unarmored"]
    grant = {
        "type": "armor_class",
        "mode": "base",
        "value": int(match["n"]),
        "add": [ABILITIES[match["ab"].lower()]],
        "when": when,
    }
    text.found.grant(match.start(), grant, match.span())


# ---------------------------------------------------------------------------------------------------- abilities


def _abilities(text: Text) -> None:
    listed = rf"{_ABILITY}(?:(?:,\s*|\s+or\s+|,\s*or\s+|\s+and\s+){_ABILITY})*"
    increase = re.compile(
        rf"\b(?:increase\s+your\s+(?P<a1>{listed})\s+score\s+by|your\s+(?P<a2>{listed})\s+scores?\s+increases?\s+by|"
        rf"(?P<any>an\s+ability\s+score\s+of\s+your\s+choice\s+increases\s+by|increase\s+one\s+ability\s+score\s+of\s+"
        rf"your\s+choice\s+by))\s+(?P<n>\d+)(?:,?\s+(?:to|up\s+to)\s+a\s+maximum\s+of\s+(?P<cap>\d+))?",
        _I,
    )
    for match in increase.finditer(text.text):
        if text.conditional(match.start(), match.end()):
            text.note(match.start(), "ability increase with a condition")
            continue
        grant: dict = {"type": "ability", "mode": "bonus", "value": int(match["n"])}
        if match["cap"]:
            grant["cap"] = int(match["cap"])
        listed_names = match["a1"] or match["a2"] or ""
        named = [ABILITIES[name.lower()] for name in re.findall(_ABILITY, listed_names, _I)]
        if match["any"]:
            grant["choose"] = {"count": 1, "from": "any"}
        elif len(named) == 1:
            grant["ability"] = named[0]
        elif " and " in listed_names:
            text.note(match.start(), "several abilities increased at once")
            continue
        else:
            grant["choose"] = {"count": 1, "from": list(dict.fromkeys(named))}
        text.found.grant(match.start(), grant, match.span())
    chosen = re.compile(r"\bthe\s+chosen\s+ability\s+score\s+increases\s+by\s+\d+", _I)
    for match in chosen.finditer(text.text):
        text.note(match.start(), "ability increase tied to an earlier choice")
    fixed = re.compile(rf"\byour\s+(?P<ab>{_ABILITY})\s+score\s+(?:is|becomes|changes\s+to)\s+(?P<n>\d+)", _I)
    for match in fixed.finditer(text.text):
        if text.conditional(match.start(), match.end()):
            text.note(match.start(), "ability score set with a condition")
            continue
        value = int(match["n"])
        if value > 30:
            continue
        grant = {"type": "ability", "ability": ABILITIES[match["ab"].lower()], "mode": "set", "value": value}
        text.found.grant(match.start(), grant, match.span())


# ---------------------------------------------------------------------------------------------------- defenses


def _defenses(text: Text) -> None:
    damage = "|".join(enum("damage"))
    types = rf"(?P<list>(?:(?:{damage})(?:\s+damage)?(?:,\s*and\s+|,\s*or\s+|,\s*|\s+and\s+|\s+or\s+))*(?:{damage}))"
    resist = re.compile(
        rf"(?:\byou\s+(?:also\s+)?|(?<=\band\s))(?:have|gain|are|become)\s+(?P<mode>resistance|immunity|vulnerability|"
        rf"resistant|immune|"
        rf"vulnerable)\s+to\s+{types}\s+damage\b",
        _I,
    )
    for match in resist.finditer(text.text):
        mode = {"resistant": "resistance", "immune": "immunity", "vulnerable": "vulnerability"}.get(
            match["mode"].lower(), match["mode"].lower()
        )
        if re.search(r"\bor\b", match["list"], _I):
            text.note(match.start(), f"{mode} to a damage type to choose")
            continue
        if text.conditional(match.start(), match.end()):
            text.note(match.start(), f"{mode} with a condition")
            continue
        kinds = list(dict.fromkeys(re.findall(damage, match["list"].lower())))
        text.found.grant(match.start(), {"type": "defense", "mode": mode, "damage": kinds}, match.span())
    conditions = "|".join(enum("condition"))
    immune = re.compile(
        rf"\byou\s+(?:also\s+)?(?:have\s+immunity\s+to|are\s+immune\s+to|become\s+immune\s+to|can't\s+be|cannot\s+be)\s+"
        rf"(?:being\s+)?(?:the\s+)?(?P<list>(?:(?:{conditions})(?:,\s*and\s+|,\s*or\s+|,\s*|\s+and\s+|\s+or\s+))*"
        rf"(?:{conditions}))(?:\s+condition)?\b",
        _I,
    )
    for match in immune.finditer(text.text):
        if text.conditional(match.start(), match.end()):
            text.note(match.start(), "condition immunity with a condition")
            continue
        kinds = list(dict.fromkeys(re.findall(conditions, match["list"].lower())))
        text.found.grant(match.start(), {"type": "defense", "mode": "immunity", "conditions": kinds}, match.span())


# ---------------------------------------------------------------------------------------------------- senses, speed


def _senses(text: Text) -> None:
    sense = r"(?P<sense>darkvision|blindsight|tremorsense|truesight)"
    patterns = (
        re.compile(
            rf"\b{sense}\s+(?:out\s+)?(?:to\s+a\s+range\s+of|with\s+a\s+range\s+of|out\s+to|to)\s+(?P<n>\d+)\s+(?:feet|ft)",
            _I,
        ),
        re.compile(rf"\b(?P<n>\d+)\s+(?:feet|ft\.?)\s+of\s+{sense}", _I),
        re.compile(
            r"\byou\s+can\s+see\s+in\s+dim\s+light\s+within\s+(?P<n>\d+)\s+feet\s+of\s+you\s+as\s+if\s+it\s+were\s+bright\s+light",
            _I,
        ),
    )
    for pattern in patterns:
        for match in pattern.finditer(text.text):
            name = (match.groupdict().get("sense") or "darkvision").lower()
            value = int(match["n"])
            window = text.window(match.start(), match.end())
            # «You can see in dim light … as if» is the species' darkvision itself, not a condition.
            if pattern is patterns[2]:
                window = window.replace("can", " ")
            if (
                match.start() > text.alternatives_from
                or text.unanchored(match.start())
                or _TAIL_CONDITION.search(_ITEM_STATE.sub(" ", text.tail(match.start(), match.end())))
                or _CONDITION.search(window)
                or not re.search(r"\byou", window + match[0], _I)
            ):
                text.note(match.start(), f"{name} with a condition or not yours")
                continue
            if not (5 <= value <= 300 and value % 5 == 0):
                continue
            text.found.grant(match.start(), {"type": "sense", "sense": name, "range": value}, match.span())
    grow = re.compile(
        r"\b(?:darkvision|its\s+range)\b[^.]*?\b(?:increases?|is\s+extended)\b[^.]*?\bby\s+\d+\s+feet", _I
    )
    for match in grow.finditer(text.text):
        text.note(match.start(), "a sense's range increased")


_MOVEMENT = {"walking": "walk", "flying": "fly", "swimming": "swim", "climbing": "climb", "burrowing": "burrow"}


def _speeds(text: Text) -> None:
    given = re.compile(
        r"\b(?:you\s+(?:also\s+)?(?:have|gain)|gives\s+you|giving\s+you|grants\s+you)\s+an?\s+"
        r"(?P<m>flying|swimming|climbing|burrowing|walking)\s+speed\s+(?:of\s+(?P<n>\d+)\s+feet|"
        r"(?P<equal>equal\s+to\s+your\s+(?:walking\s+)?speed))",
        _I,
    )
    for match in given.finditer(text.text):
        movement = _MOVEMENT[match["m"].lower()]
        if text.conditional(match.start(), match.end()):
            text.note(match.start(), f"{movement} speed with a condition")
            continue
        if match["equal"]:
            grant: dict = {"type": "speed", "movement": movement, "mode": "equal_walk"}
        else:
            grant = {"type": "speed", "movement": movement, "mode": "set", "value": int(match["n"])}
        text.found.grant(match.start(), grant, match.span())
    faster = re.compile(
        r"\byour\s+(?:walking\s+|base\s+walking\s+|movement\s+)?speed\s+increases\s+by\s+(?P<n>\d+)\s+feet", _I
    )
    for match in faster.finditer(text.text):
        if text.conditional(match.start(), match.end()):
            text.note(match.start(), "speed increase with a condition")
            continue
        grant = {"type": "speed", "movement": "walk", "mode": "bonus", "value": int(match["n"])}
        text.found.grant(match.start(), grant, match.span())


# ---------------------------------------------------------------------------------------------------- proficiency

_PROFICIENCY = re.compile(
    # The lists are looked ahead, not consumed: «… with longbows, and you gain proficiency in Stealth» is two.
    r"\byou\s+(?:also\s+)?(?:gain|have)\s+proficiency\s+(?:with|in)\s+(?=(?P<list>[^.;:]+))"
    r"|\byou\s+are\s+(?:also\s+)?proficient\s+(?:with|in)\s+(?=(?P<list2>[^.;:]+))"
    r"|\byou\s+can\s+speak,\s+read,\s+and\s+write\s+(?=(?P<languages>[^.;:]+))",
    _I,
)
_LIST_STOP = re.compile(
    r",?\s+(?:if|while|when|whenever|unless|as\s+long\s+as|but|which|and\s+(?:you|do|can|add|your|have|the)|"
    r"instead|for|of\s+your\s+choice|that)\b|,\s+and\s+(?!(?:the\s+)?[A-Z])",
    _I,
)
_CHOICE = re.compile(
    rf"^(?:your\s+choice\s+of\s+)?(?P<n>{_N})\s+(?:(?P<cat>skills?|tools?|weapons?|languages?|saving\s+throws?)"
    r"|(?P<other>[\w'’ -]+?))(?:\s+of\s+your\s+choice)?$",
    _I,
)


def _proficiencies(text: Text) -> None:
    for match in _PROFICIENCY.finditer(text.text):
        raw = match["list"] or match["list2"] or match["languages"]
        stop = _LIST_STOP.search(raw)
        listed = raw[: stop.start()] if stop else raw
        group = "list" if match["list"] else "list2" if match["list2"] else "languages"
        end = match.start(group) + len(listed)
        if text.conditional(match.start(), end):
            text.note(match.start(), "proficiency with a condition")
            continue
        chosen = _choice(listed, raw, match["languages"] is not None)
        if chosen is not None:
            category, count = chosen
            if category is None:
                text.note(match.start(), "proficiency to choose")
                continue
            grant = {"type": "proficiency", "category": category, "choose": {"count": count, "from": "any"}}
            text.found.grant(match.start(), grant, (match.start(), end))
            continue
        items = [item for item in re.split(r",\s*(?:and\s+|or\s+)?|\s+and\s+|\s+or\s+", listed.strip()) if item]
        if re.search(r"\bor\b", listed, _I):
            _proficiency_choice(text, match.start(), end, items, languages=match["languages"] is not None)
            continue
        # «… martial weapons that have the Finesse property»: the last thing listed is narrowed, dnd has no key for it.
        narrowed = stop is not None and re.match(r",?\s+(?:that|which)\b", stop.group(0), _I) and items
        if narrowed:
            items, last = items[:-1], items[-1]
        keyed, unknown = _keyed(items, languages=match["languages"] is not None)
        if narrowed:
            unknown.append(f"{' '.join(last.split())} {raw[stop.start() :].strip(' ,')[:40]}")
        for category, keys in keyed.items():
            grant = {"type": "proficiency", "category": category, "keys": keys}
            text.found.grant(match.start(), grant, (match.start(), end) if not unknown else None)
        if unknown:
            text.note(match.start(), f"proficiency dnd has no key for ({', '.join(unknown)})")


def _choice(listed: str, raw: str, languages: bool) -> tuple[str | None, int] | None:
    """`(category, count)` of «two tools of your choice» / «one language of your choice»; `(None, count)` when the
    choice is among things dnd has no list of; None when it is no choice of any."""
    match = _CHOICE.match(listed.strip())
    if match is None or not re.search(r"of\s+your\s+choice|your\s+choice", raw, _I):
        return None
    count = number(match["n"]) or 0
    cat = (match["cat"] or "").lower()
    category = {"skill": "skill", "tool": "tool", "weapon": "weapon", "language": "language", "saving": "save"}.get(
        cat.split()[0].rstrip("s") if cat else ""
    )
    if languages:
        category = "language"
    return (category, count) if count else None


def _proficiency_choice(text: Text, position: int, end: int, items: list[str], *, languages: bool) -> None:
    keyed, unknown = _keyed(items, languages=languages)
    if unknown or len(keyed) != 1:
        text.note(position, "proficiency to choose among things of different kinds")
        return
    [(category, keys)] = keyed.items()
    grant = {"type": "proficiency", "category": category, "choose": {"count": 1, "from": keys}}
    text.found.grant(position, grant, (position, end))


def _keyed(items: Sequence[str], *, languages: bool) -> tuple[dict[str, list[str]], list[str]]:
    keyed: dict[str, list[str]] = {}
    unknown: list[str] = []
    for item in items:
        found = _key(item, languages=languages)
        if found is None:
            unknown.append(" ".join(item.split()))
            continue
        for category, key in found:
            keyed.setdefault(category, [])
            if key not in keyed[category]:
                keyed[category].append(key)
    return keyed, unknown


def _key(item: str, *, languages: bool) -> list[tuple[str, str]] | None:
    """The `(category, key)`s one listed thing is in dnd's keys, or None."""
    words = " ".join(item.replace("’", "'").split()).lower()
    words = re.sub(r"^(?:with|in)\s+", "", words)
    words = re.sub(r"^(?:the|a|an|all)\s+", "", words)
    words = re.sub(r"\s+(?:skills?|proficiency)$", "", words)
    if languages:
        return [("language", words)] if words in proficiency_keys("language") else None
    found = _proficiency_names().get(words)
    return list(found) if found else None


@functools.cache
def _proficiency_names() -> dict[str, tuple[tuple[str, str], ...]]:
    """What a text calls each of dnd's proficiency keys (lowercase, the article dropped) → `(category, key)`s."""
    names: dict[str, tuple[tuple[str, str], ...]] = {}
    for name, key in skill_names().items():
        names[name] = (("skill", key),)
    for name, key in ABILITIES.items():
        names[f"{name} saving throws"] = names[f"{name} saving throw"] = (("save", key),)
    for name, key in (("light armor", "light"), ("medium armor", "medium"), ("heavy armor", "heavy")):
        names[name] = (("armor", key),)
    names["shields"] = names["shield"] = (("armor", "shield"),)
    names["armor"] = (("armor", "light"), ("armor", "medium"), ("armor", "heavy"))
    for key in proficiency_keys("weapon"):
        plural = f"{key}es" if key.endswith(("sh", "ch", "x", "s")) else f"{key}s"
        for name in (key, plural, f"{key} weapon", f"{key} weapons"):
            names[name] = (("weapon", key),)
    for key in proficiency_keys("tool"):
        names[key] = (("tool", key),)
    for key in proficiency_keys("language"):
        names[key] = (("language", key),)
    return names


# ---------------------------------------------------------------------------------------------------- items


def _base_kind(data: dict) -> str | None:
    base = data.get("_item_base")
    return base.get("kind") if isinstance(base, dict) else None


def item_base(data: dict, name: str) -> tuple[dict | None, str | None]:
    """`data.item_base` from `data.base_item` / `group` (Open5e's), or from the name of an armor or piece of
    ammunition that has none; and a note when the base comes from the name or is not dnd's."""
    item_type = (data.get("item_type") or "").lower()
    if item_type == "shield":
        return {"kind": "shield", "key": "shield"}, None
    base = data.get("base_item")
    if isinstance(base, str) and base.strip():
        return _open5e_base(base, (data.get("group") or "").lower(), name)
    if item_type in ("armor", "ammunition"):
        words = re.sub(r"[^a-z ]+", " ", name.lower().replace("-", " "))
        keys = item_base_keys(item_type)
        found = [key for key in keys if re.search(rf"\b{re.escape(key)}s?\b", words)]
        if item_type == "ammunition" and not found and re.search(r"\barrows?\b", words):
            found = ["arrow"]
        if found:
            key = max(found, key=len)
            return {"kind": item_type, "key": key}, f"item_base {item_type} «{key}» taken from the name"
        return None, f"{item_type} without a base item dnd knows"
    return None, None


def _open5e_base(base: str, group: str, name: str) -> tuple[dict | None, str | None]:
    """The item base Open5e's `base_item` and `group` say, unless dnd has no such key or the name says another."""
    key = _base_key(base)
    kind = "armor" if "armor" in group else "weapon" if "weapon" in group else None
    if not (kind and key in item_base_keys(kind)):
        return None, f"base item «{base}» is not one of dnd's"
    named = _named_bases(name)
    if named and key not in named:
        # «Trident of the Vortex» whose Open5e base is a whip: which one it is, is for review.
        return None, f"the name says {', '.join(sorted(named))}, Open5e's base item is «{base}»: left for review"
    return {"kind": kind, "key": key}, None


def _named_bases(name: str) -> set[str]:
    """dnd's weapon and armor keys a name says (`Trident of the Vortex` → trident), each the longest one that
    matches (`Half Plate` is half plate, not plate)."""
    words = re.sub(r"[^a-z ]+", " ", name.lower().replace("-", " "))
    keys = {*item_base_keys("weapon"), *item_base_keys("armor")}
    found = {key for key in keys if re.search(rf"\b{re.escape(key)}(?:s|es)?\b", words)}
    return {key for key in found if not any(key != other and key in other for other in found)}


def _base_key(base: str) -> str:
    key = " ".join(base.lower().split())
    if "," in key:  # Open5e's «Crossbow, hand»
        noun, kind = (part.strip() for part in key.split(",", 1))
        key = f"{kind} {noun}"
    return key


_CHARGES = re.compile(rf"\b(?:has|have|holds|contains|with)\s+(?P<n>{_N})\s+charges?\b", _I)
_RECHARGE = re.compile(
    r"\bregains?\s+(?P<amount>all(?:\s+of)?(?:\s+its)?(?:\s+expended)?|\d+d\d+(?:\s*[+-]\s*\d+)?|\d+)"
    r"(?:\s+expended)?(?:\s+charges?)?\s+(?:daily\s+|each\s+day\s+)?(?:at|each)\s+"
    r"(?P<when>dawn|dusk|midnight|sunset|sunrise)"
    r"|\bregains?\s+(?P<amount2>all(?:\s+of)?(?:\s+its)?(?:\s+expended)?|\d+d\d+(?:\s*[+-]\s*\d+)?|\d+)"
    r"(?:\s+expended)?(?:\s+charges?)?\s+when\s+you\s+finish\s+a\s+(?P<rest>short\s+or\s+long|long|short)\s+rest",
    _I,
)
_RECHARGE_ON = {"dawn": "dawn", "sunrise": "dawn", "midnight": "dawn", "dusk": "dusk", "sunset": "dusk"}
_ANY_RECHARGE = re.compile(
    r"\b(?:regains?|recharges?|restores?|replenish(?:es)?|gains?|loses?)\b[^.]*\bcharges?\b"
    r"|\bcharges?\b[^.]*\b(?:regains?|recharges?|replenish(?:es)?)\b",
    _I,
)


def _charges(text: Text) -> None:
    counts = {}
    for match in _CHARGES.finditer(text.text):
        value = number(match["n"])
        sentence = text.sentence(match.start())
        clause = re.compile(r"\s+and\s+|[,;.]").search(text.text, match.end(), sentence.end)
        tail = text.text[match.end() : clause.start() if clause else sentence.end]
        around = f"{text.text[sentence.start : match.start()]} {tail}"
        if re.search(r"\b(?:while|if|when|whenever|until|after|up\s+to|each\s+time)\b", around, _I):
            text.note(match.start(), "a charge count with a condition")
            continue
        if value and match["n"].isdecimal():
            counts.setdefault(value, match)
    if not counts:
        mention = re.search(r"\bcharges\b|\bexpend\w*\s+(?:\d+|a|one)\s+(?:of\s+its\s+)?charges?\b", text.text, _I)
        if mention:
            text.note(mention.start(), "charges without a count the parser could read")
        return
    if len(counts) > 1:
        first = min(match.start() for match in counts.values())
        text.note(first, "several charge counts")
        return
    [(most, has)] = counts.items()
    if not 1 <= most <= 99:
        return
    charges: dict = {"max": most, "recharge": _recharge(text)}
    text.found.charges = charges
    text.found.spans.append(has.span())
    if re.search(r"\blast\s+charge\b", text.text, _I):
        text.note(re.search(r"\blast\s+charge\b", text.text, _I).start(), "what happens when the last charge is spent")


def _recharge(text: Text) -> dict:
    found = []
    for match in _RECHARGE.finditer(text.text):
        tail_end = text.sentence(match.start()).end
        tail = text.text[match.end() : tail_end]
        if re.search(r"\b(?:or|though|as\s+long\s+as|if|unless|when|provided)\b", tail, _I):
            continue
        amount_text = (match["amount"] or match["amount2"]).lower()
        if amount_text.startswith("all"):
            amount: object = "all"
        elif "d" in amount_text:
            amount = dice(amount_text)
        else:
            amount = int(amount_text)
        if amount is None or (isinstance(amount, int) and not 1 <= amount <= 99):
            continue
        if match["when"]:
            on = _RECHARGE_ON[match["when"].lower()]
        else:
            on = "short" if "short" in match["rest"].lower() else "long"
        found.append(({"on": on, "amount": amount}, match))
    distinct = {(item["on"], str(item["amount"])) for item, _ in found}
    if len(distinct) == 1:
        recharge, match = found[0]
        text.found.spans.extend(m.span() for _, m in found)
        if match["when"] and match["when"].lower() == "midnight":
            text.note(match.start(), "regains charges at midnight: proposed as dawn")
        return recharge
    if found or _ANY_RECHARGE.search(text.text):
        where = _ANY_RECHARGE.search(text.text)
        text.note(where.start() if where else 0, "regains charges otherwise than daily: recharge «special»")
        return {"on": "special"}
    return {"on": "never"}


def _magic_bonus(text: Text, base: dict | None, name: str, notes: list[str]) -> int | None:
    """`data.magic_bonus` when the text gives the item's own +N (attack and damage of a weapon, AC of armor or a
    shield), one value and 1–3, cross-checked with a «+N» in the name (Review Focus 5)."""
    values = sorted({value for value, _ in text.found.magic})
    named = re.search(r"\+(\d)\b", name)
    if len(values) > 1:
        notes.append(f"several magic bonuses in the text ({', '.join(f'+{v}' for v in values)})")
        return None
    if named and (not values or int(named[1]) != values[0]):
        said = f"+{values[0]}" if values else "no unconditional bonus"
        notes.append(f"the name says +{named[1]}, the text {said}: magic bonus left for review")
        return None
    if not values:
        return None
    value = values[0]
    if base is None or base.get("kind") not in MAGIC_BASES:
        notes.append(f"+{value} magic bonus but no base item dnd knows")
        return None
    if not 1 <= value <= 3:
        notes.append(f"+{value} magic bonus beyond dnd's 0-3")
        return None
    return value


# ---------------------------------------------------------------------------------------------------- spells

_ORDINAL = r"(?P<lvl>\d)(?:st|nd|rd|th)"
_SPELL_LIST = re.compile(
    r"\bcharges?\s+to\s+cast\s+one\s+of\s+the\s+following\s+spells(?P<how>[^:.]*):\s*(?P<list>[^.]+?)\.(?=\s|$)"
    r"|\bto\s+cast\s+one\s+of\s+the\s+following\s+spells(?P<how2>[^:.]*\bwithout\s+(?:using|expending)\s+any\s+"
    r"charges[^:.]*):\s*(?P<list2>[^.]+?)\.(?=\s|$)",
    _I,
)
_LIST_ITEM = re.compile(r"^(?:or\s+|and\s+)?(?:the\s+)?(?P<name>[^()]+?)\s*\*?\s*(?:\((?P<inside>[^)]*)\))?\s*$", _I)
_COST = re.compile(
    rf"^(?P<n>\d+)\s+charges?(?:,\s*(?:cast\s+)?(?:at|as\s+an?)\s+{_ORDINAL}[- ]level(?:\s+spell)?)?$", _I
)
_USES = re.compile(
    r"\b(?:can't|cannot|can\s+not)\s+(?:be\s+used|use\s+(?:it|this\s+(?:property|feature|trait|ability))|do\s+so|"
    r"cast\s+(?:it|the\s+spell|this\s+spell|that\s+spell))(?:\s+(?:this\s+way|in\s+this\s+way))?\s+again\s+until\s+"
    r"(?:the\s+(?:next|following)\s+(?P<t>dawn|dusk)|you\s+finish\s+a\s+(?P<r>short\s+or\s+long|long|short)\s+rest)",
    _I,
)
_AT_WILL = re.compile(r"\bat\s+will\b|\bwithout\s+(?:using|expending)\s+(?:any\s+)?(?:of\s+its\s+)?charges?\b", _I)


def _spell_dc(how: str) -> tuple[int | str | None, bool, tuple[int, int] | None]:
    """The save DC a cast says (`(save DC 15)`, `(DC 15)`, «using your spell save DC»), whether it is unclear, and
    the span of its number in `how`."""
    if re.search(r"whichever\s+is\s+higher", how, _I):
        return None, True, None
    fixed = re.search(r"\((?:spell\s+)?(?:save\s+)?DC\s+(\d+)\)|\bsave\s+DC\s+(?:of\s+)?(\d+)", how, _I)
    if fixed:
        group = 1 if fixed[1] else 2
        return int(fixed[group]), False, fixed.span(group)
    if re.search(r"\byour\s+spell\s+save\s+DC\b", how, _I):
        return "own", False, None
    return None, False, None


def _spells(text: Text) -> None:
    listed: list[tuple[int, int]] = []
    for match in _SPELL_LIST.finditer(text.text):
        listed.append(match.span())
        _spell_list(text, match)
    for match in re.finditer(r"\bcast\s+", text.text, _I):
        if any(start <= match.start() < end for start, end in listed):
            continue
        _one_spell(text, match)


def _spell_list(text: Text, match: re.Match) -> None:
    how = match["how"] if match["how"] is not None else match["how2"]
    at_will = match["list2"] is not None
    if text.start_conditional_spell(match.start()):
        text.note(match.start(), "spells cast with a condition")
        return
    dc, unclear, _ = _spell_dc(how)
    if unclear:
        text.note(match.start(), "spell save DC «whichever is higher»: left for review")
    items = _split_list(match["list"] if match["list"] is not None else match["list2"])
    expressed = not unclear
    for item in items:
        parsed = _LIST_ITEM.match(item.strip())
        ref = text.spells.ref(parsed["name"].strip(), starred=_starred(item.split("(")[0])) if parsed else None
        if parsed is None or ref is None:
            text.note(match.start(), f"spell dnd and the wave-1 spells don't have («{item.strip()}»)")
            expressed = False
            continue
        grant: dict = {"type": "spell", "spell": ref}
        inside = (parsed["inside"] or "").strip()
        if at_will and not inside:
            pass
        elif not at_will and (cost := _COST.match(inside)):
            if cost["lvl"]:
                grant["cast_level"] = int(cost["lvl"])
            grant["cost"] = {"charges": int(cost["n"])}
        else:
            text.note(match.start(), f"spell cost not read («{item.strip()}»)")
            expressed = False
            continue
        if dc is not None:
            grant["dc"] = dc
        text.found.open5e_spells |= "open5e" in ref
        text.found.grant(match.start() + match.group(0).find(item.strip()), grant)
    if expressed:
        text.found.spans.append(match.span())


def _split_list(items: str) -> list[str]:
    """A spell list split at its commas and «or», not inside parentheses."""
    parts, depth, current = [], 0, ""
    for char in items:
        depth += {"(": 1, ")": -1}.get(char, 0)
        if char == "," and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += char
    parts.append(current)
    split = []
    for part in parts:
        split.extend(piece for piece in re.split(r"\s+or\s+(?![^(]*\))", part) if piece.strip())
    return [re.sub(r"^\s*(?:or|and)\s+", "", part) for part in split]


def _starred(name: str) -> bool:
    """«frostbite*»: the books' mark of a Deep Magic spell (not «*alarm*», which is italics)."""
    name = name.strip()
    return name.endswith("*") and not re.sub(r"^(?:or|and)\s+", "", name).startswith("*")


def _known_spell(text: Text, start: int) -> tuple[dict, int, int | None] | None:
    """The spell named at `start` (after «cast »): its ref, where its name ends, and the level a «2nd-level version
    of» casts it at."""
    level = None
    prefix = re.compile(rf"(?:the\s+|a\s+|an\s+)?(?:{_ORDINAL}[- ]level\s+(?:version\s+of\s+(?:the\s+)?)?)?", _I)
    head = prefix.match(text.text, start)
    if head and head["lvl"]:
        level = int(head["lvl"])
    position = head.end() if head else start
    words = list(re.finditer(r"[\w'’-]+\*?", text.text[position : position + 200]))
    for count in range(min(len(words), text.spells.longest), 0, -1):
        last = words[count - 1]
        between = text.text[position : position + last.end()]
        if re.search(r"[.,;:()\n]", between):
            continue
        ref = text.spells.ref(between.strip("*"), starred=_starred(between))
        if ref is not None:
            return ref, position + last.end(), level
    return None


def _named_spells(text: Text, start: int) -> tuple[list[dict], int, int | None, bool] | None:
    """The spells named at `start` («the darkness and misty step spells»): their refs, where the names end, the
    level of a «2nd-level version of», and whether they are a choice («black tentacles or …»)."""
    known = _known_spell(text, start)
    if known is None:
        return None
    ref, end, level = known
    refs = [ref]
    choice = False
    # «X, Y, or Z» / «X and Y»: a bare comma joins too; any «or» in the chain makes it a choice.
    while joined := re.match(r"\s*,\s*(?:(and|or)\s+)?|\s+(and|or)\s+", text.text[end:]):
        word = (joined[1] or joined[2] or "").lower()
        more = _known_spell(text, end + joined.end())
        if more is None:
            # «cast X or <something else>»: an option, whatever the other one is.
            choice |= word == "or"
            break
        refs.append(more[0])
        choice |= word == "or"
        end = more[1]
    return refs, end, level, choice


def _next_sentence(text: Text, sentence: Sentence) -> Sentence | None:
    later = [other for other in text.sentences if other.start >= sentence.end]
    return later[0] if later else None


def _spell_limit(
    text: Text, sentence: Sentence, end: int, *, single: bool
) -> tuple[dict, list[tuple[int, int]]] | None:
    """How often a spell named in `sentence` (its names end at `end`) can be cast: its cost in the item's charges,
    at will, or once until a dawn, dusk or rest (said in this sentence or the next); None when the text says none
    of these. With the spans of the numbers that say it."""
    before = text.text[sentence.start : end]
    cost = re.search(
        r"\bexpend\s+(?P<n>\d+)\s+(?:of\s+(?:its|the\s+[\w']+)\s+)?charges?\s+(?:to|and)\s+(?:cast\s+)?", before, _I
    )
    if cost and text.kind == "item":
        return {"cost": {"charges": int(cost["n"])}}, [(sentence.start + cost.start(), sentence.start + cost.end())]
    if _AT_WILL.search(text.text, sentence.start, sentence.end):
        return {}, []
    following = _next_sentence(text, sentence)
    uses = _USES.search(text.text, end, sentence.end) or (
        _USES.search(text.text, following.start, following.end) if following else None
    )
    if uses and single:
        per = uses["t"].lower() if uses["t"] else ("short" if "short" in uses["r"].lower() else "long")
        return {"uses": 1, "per": per}, [uses.span()]
    return None


def _one_spell(text: Text, match: re.Match) -> None:
    named = _named_spells(text, match.end())
    if named is None:
        return
    refs, end, level, choice = named
    sentence = text.sentence(match.start())
    if text.start_conditional_spell(match.start()):
        text.note(match.start(), "spell cast with a condition")
        return
    if choice:
        text.note(match.start(), "a spell to choose among several")
        return
    if re.search(r"\britual\b", text.text[end : sentence.end], _I):
        text.note(match.start(), "a spell cast only as a ritual")
        return
    rest = text.text[end : sentence.end]
    grant: dict = {}
    spans = [(match.start(), end)]  # «cast» and the names, a «2nd-level version of» among them
    later = re.search(rf"^\s*(?:\([^)]*\)\s*)?(?:spells?\s+)?(?:at|as\s+an?)\s+{_ORDINAL}[- ]level\b", rest, _I)
    if level is None and later:
        level = int(later["lvl"])
        spans.append((end + later.start(), end + later.end()))
    if level is not None:
        grant["cast_level"] = level
    limit = _spell_limit(text, sentence, end, single=len(refs) == 1)
    if limit is None:
        text.note(match.start(), "spell cast without a cost or limit the parser could read")
        return
    grant.update(limit[0])
    spans.extend(limit[1])
    dc, unclear, dc_span = _spell_dc(rest)
    if unclear:
        text.note(match.start(), "spell save DC «whichever is higher»: left for review")
    elif dc is not None:
        grant["dc"] = dc
        if dc_span:
            spans.append((end + dc_span[0], end + dc_span[1]))
    for ref in refs:
        text.found.open5e_spells |= "open5e" in ref
        text.found.grant(match.start(), {"type": "spell", "spell": ref, **grant})
    text.found.spans.extend(spans)


_ADVANTAGE = re.compile(r"\byou\s+(?:have|gain|get)\s+(?:dis)?advantage\s+on\b", _I)


def _advantages(text: Text) -> None:
    """Advantage the character has: no number, but mechanics the rules don't express (the agents write `advantage`
    with its `against` in Ukrainian), so a note and the record stays partial."""
    for match in _ADVANTAGE.finditer(text.text):
        text.note(match.start(), "advantage or disadvantage (left to the agents)")


# ---------------------------------------------------------------------------------------------------- records

RULES: tuple[Callable[[Text], None], ...] = (
    _bonuses,
    _special_bonuses,
    _abilities,
    _defenses,
    _senses,
    _speeds,
    _proficiencies,
    _spells,
    _advantages,
)


def parse_text(text: Text) -> Found:
    for rule in RULES:
        rule(text)
    return text.found


#: Mechanics the rules express when they can: a proficiency, a spell, a sense, a defense, a speed. One of them
#: outside every expressed effect means something stayed text (coverage partial), number or not.
_MECHANICS = re.compile(
    r"\bproficien(?:cy|t)\b(?!\s+bonus)"
    r"|\blearn\s+(?:the\s+)?\*?[\w' ]{1,40}?\*?\s+(?:cantrip|spell)s?\b|\bcantrips?\b|\bcan\s+cast\b|\bto\s+cast\b"
    r"|\balways\s+(?:have|has)\b[^.]*\bprepared\b"
    r"|\b(?:darkvision|blindsight|tremorsense|truesight)\b"
    r"|\b(?:resistance|resistant|immunity|immune|vulnerability|vulnerable)\b"
    r"|\b(?:flying|swimming|climbing|burrowing)\s+speed\b|\bspeed\s+increases\b",
    _I,
)


def _unexpressed(text: str, spans: Sequence[tuple[int, int]], level: int | None = None) -> bool:
    """Whether the text says something no expressed effect says (then coverage is partial): a number outside every
    span an expressed effect covers, or a proficiency, spell, sense, defense or speed phrase no expressed effect
    touches."""
    ignored = [match.span() for match in _NOT_MECHANICS.finditer(text)]
    if level is not None:
        intro = re.compile(
            rf"\b(?:starting|beginning)?\s*(?:at|when\s+you\s+reach)\s+{level}(?:st|nd|rd|th)\s+level", _I
        )
        ignored += [match.span() for match in intro.finditer(text)]
    covered = [*spans, *ignored]
    numbers = any(
        not any(start <= m.start() and m.end() <= end for start, end in covered) for m in _NUMBER.finditer(text)
    )
    phrases = any(
        not any(m.start() < end and start < m.end() for start, end in spans) for m in _MECHANICS.finditer(text)
    )
    return numbers or phrases


def _grants(found: Found) -> list[dict]:
    """The grants in text order, each once."""
    seen: list[dict] = []
    for _, _, grant in sorted(found.grants, key=lambda item: (item[0], item[1])):
        if grant not in seen:
            seen.append(grant)
    return seen


class Ids:
    """`<type>-<n>` per record, numbered in text order."""

    def __init__(self) -> None:
        self.counts: dict[str, int] = {}

    def __call__(self, grant: dict) -> dict:
        kind = grant["type"]
        self.counts[kind] = self.counts.get(kind, 0) + 1
        return {"id": f"{kind.replace('_', '-')}-{self.counts[kind]}", **grant}


def _block(grants: list[dict], coverage: str, *, active: str | None = None, charges: dict | None = None) -> dict:
    block: dict = {"format": 1}
    if active:
        block["active"] = active
    if charges:
        block["charges"] = charges
    block["grants"] = grants
    block["coverage"] = coverage
    return parse_effects(block).to_json()


def parse_record(record: dict, spells: SpellIndex | None = None) -> dict | None:
    """The overlay record of one batch record, or None when no rule found anything."""
    spells = spells or spell_index()
    kind = record["kind"]
    draft = record["draft"]
    if kind == "item":
        return _item(record, draft, spells)
    if kind == "feat":
        return _feat(record, draft, spells)
    if kind in ("subclass", "species"):
        return _featured(record, draft, spells)
    if kind == "background":
        return _background(record)
    return None


def _item(record: dict, draft: dict, spells: SpellIndex) -> dict | None:
    data = dict(draft.get("data") or {})
    name = draft.get("name_en") or ""
    base, base_note = item_base(data, name)
    data["_item_base"] = base
    notes: list[str] = []
    text = Text(draft.get("text_uk") or "", "item", spells, data)
    item_type = (data.get("item_type") or "").lower()
    temporary = item_type in TEMPORARY_ITEMS
    versions = len(_VERSION.findall(text.text)) >= 2
    if not temporary and not versions:
        parse_text(text)
        _charges(text)
    if versions:
        notes.append("the text describes several versions of the item: effects left for review")
    magic = None if temporary or versions else _magic_bonus(text, base, name, notes)
    found = text.found
    grants = _spend_check(found, notes)
    # What the parser saw and could not express (coverage is partial then); where the base item came from is only
    # for the reader.
    unexpressed = [*found.notes, *notes]
    ids = Ids()
    granted = [ids(grant) for grant in grants]
    spends = any("cost" in grant for grant in granted)
    left = _unexpressed(text.text, found.spans)
    full = not unexpressed and not left and (found.charges is None or spends) and not temporary
    coverage = "full" if full else "partial"
    result: dict = {"source_key": record["source_key"]}
    if base:
        result["item_base"] = ordered_item_base(base)
    if magic:
        result["magic_bonus"] = magic
    if granted or found.charges:
        active = "attuned" if data.get("attunement") is True else None
        result["effects"] = _block(granted, coverage, active=active, charges=found.charges)
    if len(result) == 1 and not unexpressed:
        return None
    result["coverage"] = coverage
    result["notes"] = [*([base_note] if base_note else []), *unexpressed]
    result["_open5e"] = found.open5e_spells
    return result


def _spend_check(found: Found, notes: list[str]) -> list[dict]:
    """The grants an item can have: a cost in charges needs the item's charges, and no more than it has."""
    grants = []
    most = found.charges["max"] if found.charges else None
    for grant in _grants(found):
        cost = grant.get("cost", {}).get("charges")
        if cost is not None and (most is None or cost > most):
            notes.append(f"a spell costs {cost} charges, the parser read {most or 'no'} charges")
            continue
        grants.append(grant)
    return grants


def _feat(record: dict, draft: dict, spells: SpellIndex) -> dict | None:
    text = Text(draft.get("text_uk") or "", "feat", spells)
    found = parse_text(text)
    grants = [grant for grant in _grants(found) if "cost" not in grant]
    ids = Ids()
    granted = [ids(grant) for grant in grants]
    notes = list(found.notes)
    full = not notes and not _unexpressed(text.text, found.spans)
    coverage = "full" if full else "partial"
    if not granted and not notes:
        return None
    result: dict = {"source_key": record["source_key"]}
    if granted:
        result["effects"] = _block(granted, coverage)
    result["coverage"] = coverage
    result["notes"] = notes
    result["_open5e"] = found.open5e_spells
    return result


def _featured(record: dict, draft: dict, spells: SpellIndex) -> dict | None:
    """A subclass or species: effects only in its features (its own mechanics already say the rest)."""
    ids = Ids()
    features: list[dict] = []
    notes: list[str] = []
    full = True
    open5e = False
    for index, feature in enumerate(draft.get("features") or []):
        level = feature.get("level")
        text = Text(feature.get("text_uk") or "", "feature", spells, level=level)
        found = parse_text(text)
        grants = [grant for grant in _grants(found) if "cost" not in grant]
        grants = [_without_uses(grant, feature.get("uses")) for grant in grants]
        feature_full = not found.notes and not _unexpressed(text.text, found.spans, level)
        full = full and feature_full
        notes += [f"{feature['name']} ({level}): {note}" for note in found.notes]
        open5e |= found.open5e_spells
        if grants:
            block = _block([ids(grant) for grant in grants], "full" if feature_full else "partial")
            features.append({"name": feature["name"], "level": level, "index": index, "effects": block})
    if not features and not notes:
        return None
    result: dict = {"source_key": record["source_key"]}
    if features:
        result["features"] = features
    result["coverage"] = "full" if full and not notes else "partial"
    result["notes"] = notes
    result["_open5e"] = open5e
    return result


def _background(record: dict) -> dict | None:
    """A background: its narrowed choices and A5E's ability increases, as its benefit lines say them (see the
    module); None when it has neither and every line was read."""
    reading = background_reading(record)
    grants: list[dict] = []
    for choice in reading.choices:
        chosen = list(choice.options) if choice.options is not None else "any"
        grants.append(
            {"type": "proficiency", "category": choice.category, "choose": {"count": choice.count, "from": chosen}}
        )
    for ability, value in reading.ability_fixed.items():
        grants.append({"type": "ability", "ability": ability, "mode": "bonus", "value": value})
    if reading.ability_choice:
        others = [key for key in ABILITIES.values() if key not in reading.ability_fixed]
        choose = {"count": reading.ability_choice, "from": others}
        grants.append({"type": "ability", "mode": "bonus", "value": 1, "choose": choose})
    notes = [f"benefit not read: «{' '.join(text.split())}»" for text in reading.unread]
    if not grants and not notes:
        return None
    coverage = "partial" if notes else "full"
    result: dict = {"source_key": record["source_key"]}
    if grants:
        ids = Ids()
        result["effects"] = _block([ids(grant) for grant in grants], coverage)
    result["coverage"] = coverage
    result["notes"] = notes
    result["_open5e"] = False
    return result


def _without_uses(grant: dict, uses: object) -> dict:
    """The grant without the feature's own `uses` and `per`: the feature's uses are its counter (brief rule 7)."""
    if not isinstance(uses, dict) or (grant.get("uses"), grant.get("per")) != (uses.get("count"), uses.get("per")):
        return grant
    return {key: value for key, value in grant.items() if key not in ("uses", "per")}


def parse_batch(batch: dict, spells: SpellIndex | None = None) -> dict:
    """The overlay of one English batch: a record for every record a rule found something in, in batch order."""
    spells = spells or spell_index()
    records = []
    open5e = False
    for record in batch["records"]:
        parsed = parse_record(record, spells)
        if parsed is None:
            continue
        open5e |= parsed.pop("_open5e")
        records.append(parsed)
    overlay: dict = {}
    if open5e:
        overlay["notes"] = [OPEN5E_SPELLS_NOTE]
    overlay["records"] = records
    return overlay


class OverlayExists(FileExistsError):
    """The overlay of a batch is there already (the agents' work): `parse_file` writes over it only when forced."""


def parse_file(path: Path, spells: SpellIndex | None = None, *, force: bool = False) -> Path:
    """Writes the overlay of the English batch at `path` next to it; `OverlayExists` when one is there and not
    `force`."""
    out = overlay_path(path)
    if out.exists() and not force:
        raise OverlayExists(f"{out}: exists, not overwritten (--force writes over it)")
    write_json(out, parse_batch(read_json(path), spells))
    return out


def batches(paths: Sequence[str]) -> Iterator[Path]:
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            yield from sorted(path.glob(f"*{EN_SUFFIX}"))
        else:
            yield path


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.effects.parse", description=__doc__.split("\n\n")[0])
    parser.add_argument("paths", nargs="+", help="English batches (*.en.json) or directories of them")
    parser.add_argument("--force", action="store_true", help="write over overlays already there (the agents' work)")
    args = parser.parse_args(argv)
    spells = spell_index()
    skipped = False
    for path in batches(args.paths):
        try:
            out = parse_file(path, spells, force=args.force)
        except OverlayExists as error:
            skipped = True
            sys.stdout.write(f"{error}\n")
            continue
        count = len(read_json(out)["records"])
        sys.stdout.write(f"{out}: {count} records\n")
    return 1 if skipped else 0


if __name__ == "__main__":
    raise SystemExit(main())
