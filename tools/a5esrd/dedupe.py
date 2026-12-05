"""Is an A5E item that shares its English name with a dnd-sheet item (or an open item already taken) the same item?

The owner's rule (2026-12-04): a same-name item whose mechanics are the same is a near-duplicate and is not taken
(«дуплікати з незначними правками — не додаємо»); one whose mechanics differ is taken as «<Name> (A5E)». Mechanics
are what `mechanics` reads from the English text: the numbers that matter — bonuses (`+1`), dice (`2d6 + 2`), DCs,
AC, distances (feet, miles), durations, charges, uses (once, 3/day), hit points, percentages, ability scores and
spell levels — and the effects named: damage types, conditions (5e's and A5E's own: rattled, slowed, fatigue, …)
and a few effect words (advantage, resistance, temporary hit points, expertise die, darkvision, …). Prices (gp) and
any other wording do not count. Two texts have the same mechanics when they name the same set of these.

The texts compared are kept in memory only: nothing of dnd-sheet's text is written anywhere (it is not open).

Spells share the reader (`tools.a5esrd.spell_dedupe`): a spell's text is read with `SPELL_EFFECTS` too (`mechanics`'
`extra`) and its fields come as tokens (`Compared.facts`); an item is read as before, so its decisions do not change.
"""

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

DAMAGE_TYPES = (
    "acid",
    "bludgeoning",
    "cold",
    "fire",
    "force",
    "lightning",
    "necrotic",
    "piercing",
    "poison",
    "psychic",
    "radiant",
    "slashing",
    "thunder",
)
#: 5e's conditions and A5E's own (and its fatigue, strife, bloodied).
CONDITIONS = (
    "blinded",
    "charmed",
    "deafened",
    "frightened",
    "grappled",
    "incapacitated",
    "invisible",
    "paralyzed",
    "petrified",
    "poisoned",
    "prone",
    "restrained",
    "stunned",
    "unconscious",
    "exhaustion",
    "bloodied",
    "confused",
    "doomed",
    "rattled",
    "slowed",
    "fatigue",
    "strife",
)
#: An effect named in the text → its token (word forms folded: `immune` is `immunity`).
EFFECTS = {
    r"advantage": "advantage",
    r"disadvantage": "disadvantage",
    r"resistan(?:ce|t)": "resistance",
    r"immun(?:e|ity|ities)": "immunity",
    r"vulnerab(?:le|ility|ilities)": "vulnerability",
    r"temporary hit points": "temporary hit points",
    r"expertise dice?": "expertise die",
    r"darkvision": "darkvision",
    r"blindsight": "blindsight",
    r"tremorsense": "tremorsense",
    r"truesight": "truesight",
    r"telepath(?:y|ically)": "telepathy",
    r"teleport(?:s|ed|ation)?": "teleport",
    r"(?:fly|flying) speed": "fly speed",
    r"swim(?:ming)? speed": "swim speed",
    r"climb(?:ing)? speed": "climb speed",
    r"critical hits?": "critical hit",
    r"concentration": "concentration",
}

_PRICE = re.compile(r"\b\d[\d,]*\s*(?:gp|sp|cp|pp|gold pieces?|gold)\b", re.IGNORECASE)
_DICE = re.compile(r"\b(\d*)d(\d+)(?:\s*([+−–-])\s*(\d+)\b)?")
_BONUS = re.compile(r"(?<![\w+\-–−])([+−–-])(\d+)\b(?!\s*(?:°|degrees?\b|%))")
_DC = re.compile(r"\bDC\s*(\d+)")
_AC = re.compile(r"\b(?:AC|Armor Class)\s*(?:of\s*)?(\d+)")
_RANGE = re.compile(r"\b(\d[\d,]*)(?:\s*|-)(feet|foot|ft\b\.?|miles?|mile)(?![a-z])", re.IGNORECASE)
_TIME = re.compile(r"\b(\d+)(?:\s*|-)(round|minute|hour|day|week|month|year)s?\b", re.IGNORECASE)
#: «for the next hour», «an hour», «one minute» are 1 of the unit.
_ONE_UNIT = re.compile(r"\b(?:a|an|one|the next)\s+(round|minute|hour|day|week|month|year)\b", re.IGNORECASE)
_CENTURY = re.compile(r"\b(?:a|one) century\b", re.IGNORECASE)
#: «7 charges», «1 of its charges», «a charge», «1 additional charge» (not «a number of charges»).
_CHARGES = re.compile(
    r"\b(\d+)\s+(?:(?:of\s+)?[\w’']+\s+){0,2}?charges?\b|\b(?:a|an)\s+(?:additional\s+|extra\s+)?charge\b",
    re.IGNORECASE,
)
#: Uses by frequency: «once per dawn», «3 times per day», «once between long rests», «3/day». «Can't be used (this
#: way) again until the next dawn» and «… until you finish a long rest» are the same. A dawn, a day and a long rest
#: are one recharge (A5E often says «between long rests» for 5e's «until the next dawn»: wording, not mechanics);
#: a short rest is another.
_USES = re.compile(
    r"\b(once|twice|thrice|\d+ times)\s+(?:per|each|a|every|between)\s+"
    r"(days?|dawns?|dusks?|long rests?|short rests?)\b|\b(\d+)/day\b",
    re.IGNORECASE,
)
_AGAIN = re.compile(
    r"\buntil (?:the next (dawn|dusk|day)|you finish a (long|short) rest)\b",
    re.IGNORECASE,
)
#: An object's own size («1 foot long», «a 1-foot-high vessel», «6 inches wide») is description, not a distance. Only
#: 1 foot and inches: «a line 120 feet long» is an area.
_DIMENSION = re.compile(
    r"\b(?:1|one)(?:\s+|-)foot(?:\s+|-)(?:long|wide|tall|high|deep|across|thick|in diameter|diameter)\b"
    r"|\b\d[\d,]*(?:\s+|-)inch(?:es)?\b",
    re.IGNORECASE,
)
_HP = re.compile(r"\b(\d+)\s+(?:temporary\s+)?hit points?\b", re.IGNORECASE)
_PERCENT = re.compile(r"\b(\d+)\s*(?:%|percent\b)", re.IGNORECASE)
_SCORE = re.compile(
    r"\bscores? (?:of|is|are|becomes?|to|increases? by|equal to|by)\s*(\d+)|\bmaximum of (\d+)\b", re.IGNORECASE
)
_LEVEL = re.compile(r"\b(\d+)(?:st|nd|rd|th)[- ]level\b|\blevel (\d+)\b|\bup to (\d+)(?:st|nd|rd|th)\b", re.IGNORECASE)
#: «1 of its 3 charges», «1 to 3 of its charges»: both numbers.
_CHARGES_OF = re.compile(r"\b(\d+) (?:of (?:its|the [\w’']+) |to )(\d+) (?:of its )?charges\b", re.IGNORECASE)
#: Not the conditions: «slowed by difficult terrain» (5e: difficult terrain costs no extra movement), the creature
#: «invisible stalker».
_NOT_CONDITION = re.compile(r"\bslowed by difficult terrain\b|\binvisible stalkers?\b", re.IGNORECASE)
_MARKUP = re.compile(r"[*_|#]")
_NUMBER_WORDS = {
    word: str(number)
    for number, word in enumerate(
        ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")
    )
}
_NUMBER_WORD = re.compile(r"\b(" + "|".join(_NUMBER_WORDS) + r")\b", re.IGNORECASE)
_SENTENCE = re.compile(r"(?<=[.;:!?])\s+|\n+")
#: A sentence naming damage types as damage (or a resistance, immunity or vulnerability to them): «force a creature
#: to make a saving throw» names no damage.
_DAMAGE_CONTEXT = re.compile(r"\bdamage\b|resistan|immun|vulnerab|\bweapons?\b|\bammunition\b", re.IGNORECASE)


#: What a spell's text names beyond an item's (`mechanics(text, extra=SPELL_EFFECTS)`): the saving throw's ability,
#: a spell attack, half damage on a save, healing. Items are read without them, so their decisions stay as they were.
#: The A5E SRD's stat line «Saving Throw: Dexterity halves» (at the head of an A5E spell's text) reads as the same.
SPELL_EFFECTS = {
    **{
        rf"{ability} (?:saving throws?|saves?)|saving throw:\s*{ability}": f"save {ability}"
        for ability in ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")
    },
    r"(?:melee |ranged )?spell attacks?": "spell attack",
    r"half as much damage|half (?:the )?damage|saving throw:\s*\w+\s+halves": "half damage",
    r"regains?": "healing",  # «regains hit points» (the number already read as `hp 5`)
}


def mechanics(text: str, *, extra: Mapping[str, str] | None = None) -> Counter[str]:
    """The mechanics tokens of an English text (Markdown or plain), counted. `extra`: more effect patterns (a regex
    over the lowercased text, whole words) → their tokens, read like `EFFECTS` (`SPELL_EFFECTS` for a spell)."""
    text = _PRICE.sub(" ", text)
    found_in_tables = _table_numbers(text)
    text = _MARKUP.sub(" ", text.replace("’", "'"))
    text = _ONE_UNIT.sub(lambda m: f"1 {m[1]}", text)
    text = _CENTURY.sub("100 years", text)
    found: Counter[str] = Counter(found_in_tables)
    for sentence in _SENTENCE.split(text):
        if _DAMAGE_CONTEXT.search(sentence):
            for word in DAMAGE_TYPES:
                if re.search(rf"\b{word}\b", sentence, re.IGNORECASE):
                    found[word] += 1

    def take(pattern: re.Pattern[str], token, source: str) -> str:
        def one(match: re.Match[str]) -> str:
            tokens = token(match)
            for found_token in (tokens,) if isinstance(tokens, str) else tokens:
                if found_token:
                    found[found_token] += 1
            return " "

        return pattern.sub(one, source)

    text = take(_USES, _uses, text)
    text = take(_AGAIN, lambda m: f"uses 1/{'short rest' if m[2] == 'short' else 'day'}", text)
    text = take(_CHARGES_OF, lambda m: (f"charges {m[1]}", f"charges {m[2]}"), text)
    text = _NUMBER_WORD.sub(lambda m: _NUMBER_WORDS[m[1].lower()], text)
    text = take(_DICE, _dice, text)
    text = take(_DC, lambda m: f"DC {m[1]}", text)
    text = take(_AC, lambda m: f"AC {m[1]}", text)
    text = _DIMENSION.sub(" ", text)
    text = take(_RANGE, _range, text)
    text = take(_TIME, lambda m: f"time {m[1]} {m[2].lower()}", text)
    text = take(_CHARGES, lambda m: f"charges {m[1] or 1}", text)
    text = take(_HP, lambda m: f"hp {m[1]}" if m[1] != "0" else "", text)  # «reduced to 0 hit points»: no number
    text = take(_PERCENT, lambda m: f"{m[1]}%", text)
    text = take(_LEVEL, lambda m: f"level {m[1] or m[2] or m[3]}", text)
    text = take(_SCORE, lambda m: f"score {m[1] or m[2]}", text)
    text = take(_BONUS, lambda m: f"bonus {'+' if m[1] == '+' else '-'}{m[2]}", text)
    lower = text.casefold()
    for word in CONDITIONS:
        if re.search(rf"\b{word}\b", _NOT_CONDITION.sub(" ", text), re.IGNORECASE):
            found[word] += 1
    for pattern, token in {**EFFECTS, **(extra or {})}.items():
        if re.search(rf"\b(?:{pattern})\b", lower):
            found[token] += 1
    return found


_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$", re.MULTILINE)
_NUMBER_CELL = re.compile(r"(\d[\d,]*)(?:\s*[–-]\s*(\d[\d,]*))?")


def _table_numbers(text: str) -> Counter[str]:
    """The plain numbers and number ranges a Markdown table's cells hold (`| Hill giant | 21 |`, `| 01–40 |`): a
    table's values are mechanics, written as no phrase the other patterns read."""
    found: Counter[str] = Counter()
    for row in _TABLE_ROW.findall(text):
        for cell in row.strip().strip("|").split("|"):
            match = _NUMBER_CELL.fullmatch(cell.strip())
            if match:
                low = int(match[1].replace(",", ""))
                high = None if match[2] is None else int(match[2].replace(",", "")) or 100  # d100's «98–00»
                found[f"table {low}" if high is None else f"table {low}–{high}"] += 1
    return found


def _uses(match: re.Match[str]) -> str:
    if match[3]:
        return f"uses {match[3]}/day"
    times = {"once": "1", "twice": "2", "thrice": "3"}.get(match[1].lower(), match[1].split()[0])
    return f"uses {times}/{'short rest' if match[2].lower().startswith('short') else 'day'}"


def _dice(match: re.Match[str]) -> str:
    count, die, sign, modifier = match[1] or "1", match[2], match[3], match[4]
    if sign is None:
        return f"dice {count}d{die}"
    return f"dice {count}d{die}{'+' if sign == '+' else '-'}{modifier}"


def _range(match: re.Match[str]) -> str:
    unit = "mi" if match[2].lower().startswith("mile") else "ft"
    return f"range {match[1].replace(',', '')} {unit}"


@dataclass(frozen=True)
class Decision:
    name: str
    kind: str  # "new", "a5e" (taken as «<Name> (A5E)»), "near-duplicate" (not taken)
    taken: bool
    reason: str


#: At most this many tokens of each side in a reason.
SHOWN = 6


@dataclass(frozen=True)
class Compared:
    """An item's English text, whether it requires attunement (None: not known) and by whom («by a spellcaster»;
    None: by anyone, or not known). Attunement is shown in a decision's reason but decides nothing (`MINOR_RENAMES`,
    `_core`: a minor edit)."""

    text: str
    attunement: bool | None = None
    attunement_by: str | None = None
    #: Tokens a record's own fields give beside its text (a spell's level, school, casting time, …: `spell_dedupe`).
    facts: frozenset[str] = frozenset()
    #: More effect patterns its text is read with (`mechanics`' `extra`: `SPELL_EFFECTS` for a spell).
    extra: Mapping[str, str] | None = None


def _signature(item: str | Compared, other: str | Compared) -> set[str]:
    found = Compared(item) if isinstance(item, str) else item
    paired = Compared(other) if isinstance(other, str) else other
    tokens = set(mechanics(found.text, extra=found.extra)) | found.facts
    if found.attunement is not None and paired.attunement is not None:
        tokens.add("attunement" if found.attunement else "no attunement")
        if found.attunement and paired.attunement:
            tokens.add(f"attunement {_whom(found.attunement_by)}")
    return tokens


_ATTUNED_BY = re.compile(r"requires attunement (by [^.;)*]+)", re.IGNORECASE)
_NOT_WHO = {"by", "a", "an", "or", "and", "creature", "of", "alignment"}
#: A5E's classes under dnd-sheet's names: the herald is A5E's paladin.
_SAME_CLASS = {"herald": "paladin"}


def attunement_by(text: str) -> str | None:
    """Whom a text's type line (or attunement note) says the item requires attunement by, or None."""
    found = _ATTUNED_BY.search(text)
    return found[1].strip() if found else None


def _whom(detail: str | None) -> str:
    """`by a druid, sorcerer, or wizard` → `by druid/sorcerer/wizard`; none → `by anyone`."""
    words = sorted(
        {_SAME_CLASS.get(w, w) for w in re.findall(r"[a-z]+", (detail or "").casefold()) if w not in _NOT_WHO}
    )
    return "by " + ("/".join(words) or "anyone")


def decide(
    text: str | Compared, others: Sequence[str | Compared], *, name: str = "", against: str = "dnd-sheet"
) -> Decision:
    """`text` (the A5E item's) against the texts of the same-name items `others` (`against` names whose they are):
    the same mechanics as any of them → a near-duplicate, not taken; else taken as «(A5E)», the reason naming what
    differs from the closest one (tokens only in A5E's, tokens only in the other's). A difference only in attunement
    or in A5E's names for exhaustion is a minor edit (`_core`): a near-duplicate, the reason naming it."""
    if not others:
        return Decision(name, "new", True, f"no {against} item of the name")
    best: tuple[int, set[str], set[str]] | None = None
    for other in others:
        ours = _signature(text, other)
        theirs = _signature(other, text)
        if _core(ours) == _core(theirs):
            listed = sorted(_core(ours))
            shown = ", ".join(listed[:SHOWN]) or "no numbers or effects"
            more = f" and {len(listed) - SHOWN} more" if len(listed) > SHOWN else ""
            reason = f"same mechanics as {against}'s ({shown}{more})"
            if ours != theirs:
                minor = f"A5E: {_listed(ours - theirs)}; {against}: {_listed(theirs - ours)}"
                reason += f"; only a minor edit differs ({minor})"
            return Decision(name, "near-duplicate", False, reason)
        only_ours, only_theirs = ours - theirs, theirs - ours
        size = len(_core(ours) ^ _core(theirs))
        if best is None or size < best[0]:
            best = (size, only_ours, only_theirs)
    assert best is not None
    _, only_ours, only_theirs = best
    return Decision(name, "a5e", True, f"A5E: {_listed(only_ours)}; {against}: {_listed(only_theirs)}")


#: Minor edits (the owner's «дуплікати з незначними правками — не додаємо»; coordinator's ruling 2026-12-04): a
#: difference only in these does not make another item. Requiring attunement or not, and by whom, is left out of the
#: comparison (`_core`); A5E's own names for exhaustion (fatigue, and strife for the mind) count as exhaustion.
MINOR_RENAMES = {"fatigue": "exhaustion", "strife": "exhaustion"}


def _core(tokens: set[str]) -> set[str]:
    """The mechanics that decide: the tokens without attunement, A5E's condition renames folded."""
    return {MINOR_RENAMES.get(token, token) for token in tokens if "attunement" not in token}


def _listed(tokens: set[str]) -> str:
    if not tokens:
        return "—"
    shown = sorted(tokens)
    more = f" (+{len(shown) - SHOWN} more)" if len(shown) > SHOWN else ""
    return ", ".join(shown[:SHOWN]) + more


#: Same-name items whose comparison was checked by hand against both English texts (2026-12-04), where the tokens
#: mislead: name → (kind, one-line reason; no text of dnd-sheet's). A near-duplicate here differs only in wording,
#: treasure notes, examples or descriptive sizes; an «(A5E)» one in a rule the tokens do not catch.
NEAR = "near-duplicate"
REVIEWED: dict[str, tuple[str, str]] = {
    "Cube of Force": (NEAR, "dnd-sheet only calls the barrier invisible (description); same charges, faces, recharge"),
    "Deck of Illusions": (NEAR, "the cards missing from a found deck are a treasure note; same draws and illusions"),
    "Defender": (NEAR, "dnd-sheet's +1/+2 is an example of moving the +3 to AC; the same rule"),
    "Eversmoking Bottle": (NEAR, "dnd-sheet only gives the winds' speeds in miles per hour; same cloud, radii, times"),
    "Eyes of Charming": (NEAR, "dnd-sheet repeats charm person's own 30-foot range; same charges and DC"),
    "Helm of Teleportation": (NEAR, "A5E does not repeat that a cast takes 1 charge; same 3 charges, 1d3 at dawn"),
    "Marvelous Pigments": (
        NEAR,
        "same painting rules and limits; A5E's «concentration» and «radiant light» are words",
    ),
    "Mirror of Life Trapping": (
        NEAR,
        "the mirror's size and the cells' fog are description; same DC, range, 12 cells",
    ),
    "Nine Lives Stealer": (
        NEAR,
        "dnd-sheet words the construct and undead exception as an immunity; same bonus, charges, DC",
    ),
    "Periapt of Health": (NEAR, "A5E's no-disease wording is dnd-sheet's immunity to disease; same effect"),
    "Pipes of the Sewers": (
        NEAR,
        "A5E's 24-hour immunity to the pipes is dnd-sheet's 24 hours unswayed; same rules",
    ),
    "Plate Armor of Etherealness": (
        NEAR,
        "once per 24 hours against once per dawn: a use a day either way; same effect",
    ),
    "Potion of Healing": (NEAR, "A5E's table adds only a crafting column (carats); same healing dice"),
    "Ring of Elemental Command": (
        NEAR,
        "A5E only states the save DC of the ring's dominate monster; same powers, charges",
    ),
    "Ring of Mind Shielding": (NEAR, "the same protection from thought-reading magic, worded without «immune»"),
    "Spell Scroll": (NEAR, "same save DCs and attack bonuses (A5E's unsigned) and the same DC 10 + level check"),
    "Sphere of Annihilation": (NEAR, "the same d100 outcomes for a portal or extradimensional space, in prose in A5E"),
    "Staff of Charming": (
        NEAR,
        "once per 24 hours against once per dawn: a use a day either way; same charges, spells",
    ),
    "Staff of Power": (NEAR, "an even result is dnd-sheet's 50 percent chance; same staff and retributive strike"),
    "Staff of the Python": (NEAR, "A5E only spells out that a snake with hit points left regains them; same snake"),
    "Wind Fan": (NEAR, "the same cumulative 20 percent chance for each use before the next dawn"),
    "Bead of Force": (NEAR, "only attunement differs (a minor edit); dnd-sheet's 1d4 + 4 beads is a treasure note"),
    "Armor of Resistance": (NEAR, "dnd-sheet's d10 table only picks the damage type; only attunement differs (minor)"),
    "Pearl of Power": (
        NEAR,
        "both restore a slot of up to 3rd level (a higher one comes back as 3rd); only attunement",
    ),
    "Bag of Tricks": ("a5e", "after the first use each day a creature is hostile on a 50% chance; 3 uses a day"),
    "Candle of Invocation": ("a5e", "tied to a deity, not to an alignment table; heralds added, no alignment rolls"),
    "Horn of Valhalla": ("a5e", "summons berserker hordes, 2 to 5 by horn, not 2d4 + 2 to 5d4 + 5 berserkers"),
    "Mace of Smiting": ("a5e", "an extra 2d6 (4d6 against constructs) on a natural 20, not fixed extra damage"),
    "Potion of Mind Reading": ("a5e", "detect thoughts for 1 hour, not for the spell's own duration"),
    "Rod of Lordly Might": ("a5e", "its terrify power and spear differ (one target, no 30-foot area)"),
    "Rod of Rulership": ("a5e", "no once-a-day limit on commanding obedience"),
    "Staff of Swarming Insects": ("a5e", "the cloud shrinks by 10 feet whenever you are in a damaging area"),
    "Sword of Sharpness": ("a5e", "an extra 4d6 slashing on a natural 20, not a fixed extra"),
    "Vicious Weapon": ("a5e", "an extra 2d6 on a natural 20, not a fixed extra 7"),
    "Wand of Binding": ("a5e", "its spells use your spell save DC, not DC 17"),
}
