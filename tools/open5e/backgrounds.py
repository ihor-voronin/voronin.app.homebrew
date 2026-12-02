"""Reads Open5e's typed background benefits (`benefits: [{name, desc, type}]`) into dnd-sheet's background fields.

Pure: regexes and dnd's lists below, no network, no files. The mapper (fields, «Choice by the book» line) and the
effects parser both read a background through `read_benefits`, so its text, fields and effects never disagree. A
benefit text no rule reads whole goes to `unread` and adds nothing: nothing is guessed from prose.
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field, replace

# dnd's lists, copied from dnd-sheet `backend/src/dndsheet/shared/rules.py` at commit 38c3b77 (ARTISAN_TOOLS,
# MUSICAL_INSTRUMENTS, ALL_TOOLS, LANGUAGES, SECRET_LANGUAGES); the gaming sets and vehicles are ALL_TOOLS' own.
ARTISAN_TOOLS = (
    "alchemist's supplies",
    "brewer's supplies",
    "calligrapher's supplies",
    "carpenter's tools",
    "cartographer's tools",
    "cobbler's tools",
    "cook's utensils",
    "glassblower's tools",
    "jeweler's tools",
    "leatherworker's tools",
    "mason's tools",
    "painter's supplies",
    "potter's tools",
    "smith's tools",
    "tinker's tools",
    "weaver's tools",
    "woodcarver's tools",
)
MUSICAL_INSTRUMENTS = ("bagpipes", "drum", "dulcimer", "flute", "horn", "lute", "lyre", "pan flute", "shawm", "viol")
GAMING_SETS = ("dice set", "dragonchess set", "playing card set", "three-dragon ante set")
VEHICLES = ("vehicles (land)", "vehicles (water)")
KITS = ("disguise kit", "forgery kit", "herbalism kit", "navigator's tools", "poisoner's kit", "thieves' tools")
ALL_TOOLS = ARTISAN_TOOLS + KITS + VEHICLES + GAMING_SETS + MUSICAL_INSTRUMENTS
LANGUAGES = (
    "common",
    "dwarvish",
    "elvish",
    "giant",
    "gnomish",
    "goblin",
    "halfling",
    "orc",
    "abyssal",
    "celestial",
    "draconic",
    "deep speech",
    "infernal",
    "primordial",
    "sylvan",
    "undercommon",
)
SECRET_LANGUAGES = ("thieves' cant",)
#: dnd's 18 skills (`rules.skills`); A5E adds Culture and Engineering, so an A5E «any skill» picks from all 20.
SKILLS = (
    "athletics",
    "acrobatics",
    "sleight_of_hand",
    "stealth",
    "arcana",
    "history",
    "investigation",
    "nature",
    "religion",
    "animal_handling",
    "insight",
    "medicine",
    "perception",
    "survival",
    "deception",
    "intimidation",
    "performance",
    "persuasion",
)
A5E_SKILLS = (*SKILLS, "culture", "engineering")
ABILITIES = {
    "strength": "str",
    "dexterity": "dex",
    "constitution": "con",
    "intelligence": "int",
    "wisdom": "wis",
    "charisma": "cha",
}

_SAME_NAME = (
    *("abacus", "backpack", "bell", "bullseye lantern", "candle", "club", "common clothes", "dagger", "fine clothes"),
    *("fishing tackle", "halberd", "handaxe", "healer's kit", "hooded lantern", "hunting trap", "ink pen"),
    *("light hammer", "mess kit", "merchant's scale", "miner's pick", "pouch", "quarterstaff", "robes", "shovel"),
    *("signal whistle", "signet ring", "snowshoes", "spear", "staff", "torch", "traveler's clothes", "waterskin"),
    *("whetstone", "disguise kit", "forgery kit", "herbalism kit", "navigator's tools", "thieves' tools"),
    *ARTISAN_TOOLS,
    *GAMING_SETS,
    *MUSICAL_INSTRUMENTS,
)
#: Open5e's equipment phrases (lowercase, `'` apostrophes, article dropped) → dnd's item name as dnd's own
#: backgrounds write it (`tools/open5e/dnd_names/names.json` `item`, `Clothes, common` read as `common clothes`).
ITEMS = {name: name for name in _SAME_NAME} | {
    "bag of 1,000 ball bearings": "ball bearings (bag of 1,000)",
    "belt pouch": "pouch",
    "bottle of ink": "ink (1 ounce bottle)",
    "bottle of black ink": "ink (1 ounce bottle)",
    "ink": "ink (1 ounce bottle)",
    "pen": "ink pen",
    "chalk": "chalk (1 piece)",
    "piece of chalk": "chalk (1 piece)",
    "sheet of parchment": "parchment (one sheet)",
    "sheet of paper": "paper (one sheet)",
    "day of rations": "rations (1 day)",
    "days rations": "rations (1 day)",
    "days worth of rations": "rations (1 day)",
    "50 feet of hempen rope": "hempen rope (50 feet)",
    "costume": "costume clothes",
    "robe": "robes",
    "herbalist kit": "herbalism kit",
    "cartographers' tools": "cartographer's tools",
    "traveling clothes": "traveler's clothes",
    "wood staff": "wooden staff",
    "dice": "dice set",
    "deck of cards": "playing card set",
}
#: Kinds of equipment «of your choice» → dnd's `equipment_type` (5e.tools keys).
EQUIPMENT_TYPES = {
    "artisan's tools": "toolArtisan",
    "musical instrument": "instrumentMusical",
    "instrument": "instrumentMusical",
    "gaming set": "setGaming",
}

#: Tool names the prose writes otherwise than dnd does.
TOOL_ALIASES = {
    "land vehicles": "vehicles (land)",
    "water vehicles": "vehicles (water)",
    "herbalist kit": "herbalism kit",
    "cartographers' tools": "cartographer's tools",
}
#: A group of tools by the name the prose gives it → (its tools, its name in the «by the book» line).
TOOL_GROUPS = {
    "artisan's tools": (ARTISAN_TOOLS, "artisan's tools"),
    "artisan's tools set": (ARTISAN_TOOLS, "artisan's tools"),
    "musical instrument": (MUSICAL_INSTRUMENTS, "musical instruments"),
    "gaming set": (GAMING_SETS, "gaming sets"),
    "vehicle": (VEHICLES, "vehicles"),
}


@dataclass(frozen=True)
class Choice:
    """One narrowed pick: `count` of `options` (dnd keys)."""

    category: str  # "skill" | "tool"
    count: int
    options: tuple[str, ...]


#: The longest hint of a hinted language pick dnd takes (`compendium-format.json` → `homebrew.languages` → `limits`).
MAX_LANGUAGE_HINT = 60


@dataclass(frozen=True)
class BackgroundReading:
    skills: tuple[str, ...] = ()
    skill_any: int = 0
    tools: tuple[str, ...] = ()
    tools_any: int = 0
    languages: tuple[str, ...] = ()
    languages_any_standard: int = 0
    #: Languages the book hints at (dnd 528a87b `languages_custom_any`): `{count, text_uk, text_en}`, the English in
    #: `text_uk` too (ruling R8: the translation step writes the Ukrainian).
    languages_custom_any: tuple[dict, ...] = ()
    choices: tuple[Choice, ...] = ()
    ability_fixed: dict[str, int] = field(default_factory=dict)  # A5E «+1 to Wisdom and …» → {"wis": 1}
    ability_choice: int = 0  # A5E «and one other ability score» → 1 (from the other five)
    equipment: list[dict] = field(default_factory=list)  # dnd's starting_equipment groups
    feature: str | None = None
    by_the_book: str | None = None  # the «Choice by the book» line's <what>, English; None when nothing is narrowed
    unread: tuple[str, ...] = ()  # benefit texts no rule read


class _Unread(Exception):
    """A part of this benefit text no rule reads."""


NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
_WORDS = {count: word for word, count in NUMBERS.items()}
_TYPOGRAPHIC = str.maketrans({"’": "'", "‘": "'", "ʼ": "'"})
_LIST = re.compile(r",\s*(?:and |or )?|\s+(?:and|or)\s+")


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", text.translate(_TYPOGRAPHIC)).strip().rstrip(".").strip()


def _number(word: str) -> int:
    if word not in NUMBERS:
        raise _Unread
    return NUMBERS[word]


def _counted(count: int, noun: str) -> str:
    return f"{_WORDS[count]} {noun}{'' if count == 1 else 's'}"


def _either(names: list[str]) -> str:
    if len(names) <= 2:
        return " or ".join(names)
    return f"{', '.join(names[:-1])}, or {names[-1]}"


def _skill_label(key: str) -> str:
    return " ".join(word if word == "of" else word.capitalize() for word in key.split("_"))


class _Reader:
    """Collects what the benefits say; each method reads one benefit's whole text or raises `_Unread`."""

    def __init__(self, a5e: bool) -> None:
        self.a5e = a5e
        self.lists: dict[str, list] = {
            key: [] for key in ("skills", "tools", "languages", "languages_custom_any", "choices", "equipment")
        }
        self.counts = {"skill_any": 0, "tools_any": 0, "languages_any_standard": 0, "ability_choice": 0}
        self.ability_fixed: dict[str, int] = {}
        self.notes: list[str] = []

    def snapshot(self) -> tuple:
        lists = {key: list(value) for key, value in self.lists.items()}
        return lists, dict(self.counts), dict(self.ability_fixed), list(self.notes)

    def restore(self, state: tuple) -> None:
        self.lists, self.counts, self.ability_fixed, self.notes = state

    # --- skills ---
    _SKILL_ANY = re.compile(
        r"(?:(?P<fixed>.+?), and )?(?:any )?(?P<n>\w+)(?: skills?)? of your choice(?: (?P<note>that .+))?"
    )
    _SKILL_PICK = re.compile(
        r"(?:(?P<fixed>.+?),? (?:and|plus) )?(?:either |your choice of (?P<n1>\w+) (?:between|from among) "
        r"|(?P<n2>\w+) of your choice from among )(?P<options>.+?)(?: (?P<basis>based on .+))?"
    )

    def skills(self, text: str) -> None:
        lowered = text.lower()
        if match := self._SKILL_ANY.fullmatch(lowered):
            count = _number(match["n"])
            self.lists["skills"] += self._skill_names(match["fixed"]) if match["fixed"] else []
            if self.a5e:  # ruling R4: dnd's «any skill» is the PHB's 18; A5E's any skill is a pick of its 20
                self.lists["choices"].append(Choice("skill", count, A5E_SKILLS))
                note = f" {match['note']}" if match["note"] else ""
                self.notes.append(f"{_counted(count, 'skill')} of your choice{note}")
            elif match["note"]:
                raise _Unread
            else:
                self.counts["skill_any"] += count
        elif match := self._SKILL_PICK.fullmatch(lowered):
            count = _number(match["n1"] or match["n2"] or "one")
            self.lists["skills"] += self._skill_names(match["fixed"]) if match["fixed"] else []
            options = self._skill_names(match["options"])
            self.lists["choices"].append(Choice("skill", count, tuple(options)))
            basis = f", {match['basis']}" if match["basis"] else ""
            labels = _either([_skill_label(key) for key in options])
            self.notes.append(f"{_counted(count, 'skill')} from {labels}{basis}")
        else:
            self.lists["skills"] += self._skill_names(lowered)

    @staticmethod
    def _skill_names(text: str) -> list[str]:
        names = [name.replace(" ", "_") for name in _LIST.split(text.strip())]
        if any(name not in A5E_SKILLS for name in names):
            raise _Unread
        return names

    # --- tools ---
    _COUNTED = re.compile(r"(?:(?P<n>one|two|a) )?(?:(?:type|kind) of )?(?P<what>.+?)(?: of your choice)?")
    _PICK_FROM = re.compile(r"(?:either |your choice of (?P<n>\w+) from |choose (?P<m>\w+) kind of )(?P<list>.+)")

    def tools(self, text: str) -> None:
        lowered = text.lower()
        if lowered == "no additional tool proficiencies":
            return
        if match := re.fullmatch(r"(\w+) of your choice", lowered):
            self.counts["tools_any"] += _number(match[1])
        elif match := self._PICK_FROM.fullmatch(lowered):
            self._tool_pick(_number(match["n"] or match["m"] or "one"), _LIST.split(match["list"]))
        else:
            for clause in re.split(r",\s*(?:and )?", lowered):
                elements = re.split(r"\s+or\s+", clause)
                count = self._counted(elements[0])["n"]
                if len(elements) == 1 and count is None and self._tool(clause):
                    self.lists["tools"].append(self._tool(clause))
                else:
                    self._tool_pick(_number("one" if count in {None, "a"} else count), elements)

    def _counted(self, text: str) -> re.Match[str]:
        """`text` as «[one|two|a] [type of] <what> [of your choice]»; an empty clause (a text ending in «,» or «, and»
        with nothing after it) is unread."""
        match = self._COUNTED.fullmatch(text)
        if match is None:
            raise _Unread
        return match

    def _tool(self, text: str) -> str | None:
        text = TOOL_ALIASES.get(text, text)
        return text if text in ALL_TOOLS else None

    def _tool_pick(self, count: int, elements: list[str]) -> None:
        options: list[str] = []
        labels: list[str] = []
        for element in elements:
            what = self._counted(element.strip())["what"]
            group = TOOL_GROUPS.get(what) or TOOL_GROUPS.get(what.removesuffix("s"))
            tool = self._tool(element.strip()) or self._tool(what)
            if group:
                options += group[0]
                labels.append(group[1])
            elif tool:
                if tool not in options:  # «artisan's tools or smith's tools»: smith's tools are artisan's tools
                    labels.append(tool)
                options.append(tool)
            else:
                raise _Unread
        self.lists["choices"].append(Choice("tool", count, tuple(dict.fromkeys(options))))
        self.notes.append(f"{_counted(count, 'tool')} from {_either(labels)}")

    # --- languages ---
    _OWN_OF_WHICH = re.compile(r"one of which is (?P<hint>.+)", re.IGNORECASE)

    def languages(self, text: str) -> None:
        """«N of your choice» is dnd's `languages_any_standard` (a standard language or the player's own text); a pick
        the book hints at is a hinted pick (`languages_custom_any`), the book's words its hint: «…, typically X» (all
        N), «…, one of which is X» (one of N, the rest standard), «Any N (X)» (dead languages: no standard ones).
        The hint is cut from the book's own text by the match on it (case ignored), never at an offset of its lower
        case: «İ» is two characters there."""
        lowered = text.lower()
        if lowered == "no additional languages":
            return
        if match := re.fullmatch(r"(\w+) (?:languages? )?of your choice(?:, (?P<rest>.+))?", text, re.IGNORECASE):
            count, rest = _number(match[1].lower()), match["rest"]
            if rest is None:
                self.counts["languages_any_standard"] += count
            elif rest.lower().startswith("typically "):
                self._hinted(count, rest)
            elif (own := self._OWN_OF_WHICH.fullmatch(rest)) and count > 1:
                self.counts["languages_any_standard"] += count - 1
                self._hinted(1, own["hint"])
            else:
                raise _Unread
            if rest:
                self.notes.append(f"{_counted(count, 'language')} of your choice, {rest}")
        elif match := re.fullmatch(r"any (\w+) \((?P<note>.+)\)", text, re.IGNORECASE):  # dead: no standard ones
            count = _number(match[1].lower())
            note = match["note"]
            self._hinted(count, f"any {_counted(count, 'language')}, {note}")
            self.notes.append(f"{_counted(count, 'language')} of your choice, {note}")
        else:
            names = _LIST.split(lowered)
            if any(name not in LANGUAGES + SECRET_LANGUAGES for name in names):
                raise _Unread
            self.lists["languages"] += names

    def _hinted(self, count: int, hint: str) -> None:
        """A hinted pick of `count` languages; a hint longer than dnd takes is not cut: the benefit is unread."""
        if len(hint) > MAX_LANGUAGE_HINT:
            raise _Unread
        self.lists["languages_custom_any"].append({"count": count, "text_uk": hint, "text_en": hint})

    # --- ability scores ---
    def ability(self, text: str) -> None:
        match = re.fullmatch(r"\+1 (?:to )?(\w+) and one other ability score(?: of your choice)?", text.lower())
        if not match or match[1] not in ABILITIES:
            raise _Unread
        self.ability_fixed[ABILITIES[match[1]]] = 1
        self.counts["ability_choice"] = 1
        self.notes.append(f"+1 to {match[1].capitalize()} and +1 to one other ability score")

    # --- equipment ---
    _COINS = re.compile(r"(?P<box>.+?) (?:containing|with) (?P<n>\d+) ?(?P<coin>gp|sp|cp|pp|ep|g)", re.IGNORECASE)

    def equipment(self, text: str) -> None:
        if text.lower().startswith("*choose"):  # 2024's «Choose A or B» packages
            raise _Unread
        fixed: list[dict] = []
        choices: list[dict] = []
        for part in _parts(text):
            if isinstance(part, list):
                choices.append(_choice([_entry(option) for option in part]))
                continue
            if coins := self._COINS.fullmatch(part):  # the container stays an item, its coins are money
                coin = "gp" if coins["coin"].lower() == "g" else coins["coin"].lower()  # «a belt pouch containing 10g»
                fixed += [_entry(coins["box"]), {"money": {coin: int(coins["n"])}}]
            elif options := _or_options(part):
                choices.append(_choice(options))
            else:
                fixed.append(_entry(part))
        self.lists["equipment"] += ([{"_": fixed}] if fixed else []) + choices


def _choice(entries: list[dict]) -> dict:
    return {chr(ord("a") + index): [entry] for index, entry in enumerate(entries)}


_COIN_TAIL = re.compile(r"\d+ ?(?:gp|g)\b", re.IGNORECASE)
_LEADS = re.compile(r"(?:a|an|and)\s", re.IGNORECASE)


def _split_top(segment: str) -> list[str]:
    """`segment` split at «, » outside parentheses."""
    depth, start, found = 0, 0, []
    for index, char in enumerate(segment):
        depth += {"(": 1, ")": -1}.get(char, 0)
        if char == "," and depth == 0 and segment[index + 1 : index + 2] == " ":
            found.append(segment[start:index])
            start = index + 2
    return [*found, segment[start:]]


def _parts(text: str) -> list[str | list[str]]:
    """The equipment's list parts; an Oxford «X, Y, or Z» run becomes one part: the list of its options."""
    parts: list[str] = []
    for segment in re.split(r";\s*", _plain(text)):
        for part in _split_top(segment):
            # «a satchel containing X, Y, and Z»: the container takes the list up to its «and» part.
            last = parts[-1] if parts else ""
            if re.search(r"\bcontaining\b", last) and " and " not in f" {last}" and not _COIN_TAIL.search(last):
                parts[-1] += ", " + part
            else:
                parts.append(part)
    out: list[str | list[str]] = []
    for part in parts:
        if not part.lower().startswith("or "):
            out.append(part)
            continue
        start, led = len(out), False
        while start > 0 and isinstance(out[start - 1], str) and not led:
            start -= 1
            led = bool(_LEADS.match(str(out[start])))
        run = [*map(str, out[start:]), part]
        if not led and len(run) > 3:
            # No «a»/«an»/«and» says where the pick starts («Common clothes, dagger, mace, or spear»): the first
            # parts may be given, not options. Not guessed.
            raise _Unread
        del out[start:]
        members = [re.sub(r"^(?:and|or) ", "", member, flags=re.IGNORECASE) for member in run]
        # A choice only of dnd's items or short names («prayer book, prayer wheel, or prayer beads»); «a collection
        # of bones, shells, or other natural objects», «a book collecting all the songs, poems, or stories you
        # know» are one thing each: one verbatim line.
        if part.lower().startswith("or other ") or not all(_known(member) or _short(member) for member in members):
            out.append(", ".join(run))
        else:
            out.append(members)
    return out


def _short(phrase: str) -> bool:
    """At most two words, its article and any parenthetical aside (`shortsword (if proficient)`) not counted."""
    return len(_SPECIAL_ARTICLE.sub("", re.sub(r"\s*\(.*?\)", "", phrase.strip())).split()) <= 2


_LOOKUP_ARTICLE = re.compile(r"^(?:and )?(?:(?:a|an|one) )?(?:(?:set|pair) of )?(?:either )?", re.IGNORECASE)
_SPECIAL_ARTICLE = re.compile(r"^(?:and )?(?:(?:a|an) )?(?:set of )?", re.IGNORECASE)
_ANY_EXCEPT = re.compile(r"any artisan's tools except (.+)")  # «… except alchemist's supplies»
_QUANTITY = re.compile(r"(?P<n>\d+) (?P<what>.+)")
_OR = re.compile(r"\s+or\s+(?![^(]*\))", re.IGNORECASE)  # not inside parentheses: «holy symbol (amulet or reliquary)»


def _or_options(part: str) -> list[dict] | None:
    """«X or Y» inside one part: a choice when every side is dnd's item or kind of equipment; else None."""
    sides = _OR.split(_LOOKUP_ARTICLE.sub("", part.strip()))
    if len(sides) < 2:
        return None
    entries = [_known(side) for side in sides]
    return [entry for entry in entries if entry] if all(entries) else None


def _known(phrase: str) -> dict | None:
    """dnd's item or kind of equipment for one phrase; None when dnd has neither."""
    text = _LOOKUP_ARTICLE.sub("", phrase.strip()).lower()
    text = re.sub(r"\s*\(one of your choice\)$| of your choice$", "", text)
    if text in EQUIPMENT_TYPES:
        return {"equipment_type": EQUIPMENT_TYPES[text], "quantity": 1}
    if (match := _ANY_EXCEPT.fullmatch(text)) and all(name in ARTISAN_TOOLS for name in _LIST.split(match[1])):
        # dnd names no item of an exception in Ukrainian: `text_uk` says the whole line (ruling R8: the English here,
        # the translation step's Ukrainian later).
        shown = _verbatim(_LOOKUP_ARTICLE.sub("", phrase.strip()))
        return {"equipment_type": "toolArtisan", "except": _LIST.split(match[1]), "quantity": 1, "text_uk": shown}
    if text in ITEMS:
        return {"item": ITEMS[text], "quantity": 1}
    if match := _QUANTITY.fullmatch(text):
        what = match["what"]
        for name in (what, what.removesuffix("s"), what.removesuffix("es"), re.sub(r"^(\w+)s\b", r"\1", what)):
            if name in ITEMS:
                return {"item": ITEMS[name], "quantity": int(match["n"])}
    return None


def _verbatim(phrase: str) -> str:
    """A line of the book as dnd shows it: its first letter in lower case."""
    phrase = phrase.strip()
    return phrase[:1].lower() + phrase[1:]


def special(text: str) -> dict:
    """dnd's `special` entry: the book's line, with its `text_uk` (dnd translates no homebrew line, so it is required;
    ruling R8: the English here, as an `.en.json`'s `name_uk` / `text_uk`, the translation step's Ukrainian later)."""
    return {"special": text, "text_uk": text, "quantity": 1}


def _entry(phrase: str) -> dict:
    """One equipment line: dnd's item or kind, «lute or other musical instrument» as a musical instrument of your
    choice, anything else `special` verbatim (its article dropped)."""
    sides = _OR.split(phrase.strip())
    first = _known(sides[0])
    other_instrument = len(sides) == 2 and re.fullmatch(r"other musical instruments?", sides[1], re.IGNORECASE)
    if other_instrument and first and first.get("item") in MUSICAL_INSTRUMENTS:
        return {"equipment_type": "instrumentMusical", "quantity": 1}
    known = _known(phrase)
    if known:
        return known
    return special(_verbatim(_SPECIAL_ARTICLE.sub("", phrase.strip())))


#: Benefit types in the order their fields (and the «by the book» line) are read.
_ORDER = (
    ("skill_proficiency", "skills"),
    ("tool_proficiency", "tools"),
    ("language", "languages"),
    ("ability_score", "ability"),
    ("equipment", "equipment"),
)


def read_benefits(benefits: list[dict], *, a5e: bool = False) -> BackgroundReading:
    """The background fields Open5e's typed `benefits` say. `a5e`: the record is an A5E document's, so its «any
    skill» is a pick of A5E's 20 skills, not dnd's `skill_any` (the PHB's 18)."""
    reader = _Reader(a5e)
    unread: list[str] = []
    for kind, method in _ORDER:
        for benefit in benefits:
            if benefit.get("type") != kind:
                continue
            state = reader.snapshot()
            try:
                getattr(reader, method)(_plain(str(benefit.get("desc") or "")))
            except _Unread:
                reader.restore(state)
                unread.append(str(benefit.get("desc") or ""))
    features = [str(benefit.get("name")) for benefit in benefits if benefit.get("type") == "feature"]
    return BackgroundReading(
        skills=tuple(dict.fromkeys(reader.lists["skills"])),
        tools=tuple(dict.fromkeys(reader.lists["tools"])),
        languages=tuple(dict.fromkeys(reader.lists["languages"])),
        languages_custom_any=tuple(reader.lists["languages_custom_any"]),
        choices=tuple(reader.lists["choices"]),
        ability_fixed=reader.ability_fixed,
        equipment=reader.lists["equipment"],
        feature=features[0] if features else None,
        by_the_book="; ".join(reader.notes) + "." if reader.notes else None,
        unread=tuple(unread),
        **reader.counts,
    )


# --- hand fixes ---------------------------------------------------------------------------


def _item(name: str, quantity: int = 1) -> dict:
    return {"item": name, "quantity": quantity}


#: Hand fixes over the reader: exact book readings dnd can name (each item is dnd's, `dnd_names/names.json` `item`),
#: each checked against the background's own benefit text (Task 4's review). Keyed by the Open5e key; each value
#: replaces the named fields of the reading (`BackgroundReading`), after the reader. A fix covering a benefit the
#: reader leaves unread sets the fields it reads and `unread: ()`.
BACKGROUND_FIXES: dict[str, dict] = {
    # «Holy symbol (amulet or reliquary), common clothes, robe, and a prayer book, prayer wheel, or prayer beads.»
    "a5e-ag_acolyte": {
        "equipment": [
            {"_": [_item("common clothes"), _item("robes")]},
            {"a": [_item("amulet")], "b": [_item("reliquary")]},
            {"a": [special("prayer book")], "b": [special("prayer wheel")], "c": [special("prayer beads")]},
        ]
    },
    # «A donkey or mule with bit and bridle, a set of cold-weather or warm-weather clothes, and a belt pouch
    # containing 5 gp»
    "toh_trophy-hunter": {
        "equipment": [
            {
                "_": [
                    _item("donkey or mule"),
                    _item("bit and bridle"),
                    special("cold-weather or warm-weather clothes"),
                    _item("pouch"),
                    {"money": {"gp": 5}},
                ]
            }
        ]
    },
    # «A staff, hunting gear (a shortbow with 20 arrows, or a hunting trap), a set of traveler's clothes, a belt pouch
    # containing 10 gp.»
    "tdcs_elemental-warden": {
        "equipment": [
            {"_": [_item("staff"), _item("traveler's clothes"), _item("pouch"), {"money": {"gp": 10}}]},
            {"a": [_item("shortbow"), _item("arrows (20)")], "b": [_item("hunting trap")]},
        ]
    },
    # «Common clothes, shovel, mule with saddlebags, 5 Supply (rations).»: dnd has saddlebags, not a mule.
    "a5e-ag_farmer": {
        "equipment": [
            {
                "_": [
                    _item("common clothes"),
                    _item("shovel"),
                    special("mule"),
                    _item("saddlebags"),
                    special("5 Supply (rations)"),
                ]
            }
        ]
    },
}


def apply_fixes(key: str, reading: BackgroundReading) -> BackgroundReading:
    """The reading with the background's `BACKGROUND_FIXES` (by its Open5e key) over the fields they name, each a copy
    (the table is never shared); the reading as it is for a background with none. The mapper and the effects tools
    both read a background through it."""
    return replace(reading, **copy.deepcopy(BACKGROUND_FIXES.get(key, {})))
