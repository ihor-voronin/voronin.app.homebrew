"""`uv run python -m tools.open5e.check FILE.uk.json... [--en FILE.en.json]`: holds a translated batch to the rules.

Compares each translated batch (`content/open5e/<kind>/<document>-NNN.uk.json`) with its English one (the file next to
it, `.en.json`, or `--en`), record by record by `source_key` (never by position), and prints every problem as
`<source_key>: <reason>` (`файл: …` for the file itself). A problem `content/open5e/check-waivers.yml` waives (or
`--waivers`; the reviewed exceptions the gate in `tests/tools/test_check.py` applies too) is printed with «(виняток з
check-waivers.yml)» and fails nothing; a waiver of a checked record that matches no problem is printed as stale and
fails. Exit 0: no problems; 1: problems, a stale waiver (or a file it cannot read); 2: usage (checked for every file
before any is read). A port of dnd-sheet's `scripts/rules_uk_check.py`, stricter, with homebrew's own rules:

- every English record is translated, none added or repeated; every field is there and none is added;
- what is not text stays as in the English: `kind`, `source`, `draft.name_en`, numbers, flags and keys of `data`
  (level, school, classes, item type, rarity, …), `mechanics`, `features`;
- every text (`draft.name_uk`, `draft.text_uk`, the kind's text fields in `data`) is not empty and keeps the
  English dice (`2d6`, `d20`, `d%`; a table's `D6` matches a Ukrainian table's `К6`) and numbers, counted both ways
  (none lost, none added; ordinals compared by their number: `3rd` = `3-го`; a number glued to its unit counts:
  `100gp` = `100 зм`); keeps its Markdown links (targets, counted) and Markdown shape (paragraphs, list items,
  table rows and their cells, headings, `**`, `*`); has no Latin-letter word left (dice and links aside; a Roman
  numeral only where the English field has it, never in `components`); hits no forbidden spelling (the pinned
  glossary's `avoid`; homebrew's `translation/avoid-homebrew.yml`, any case) except inside a multi-word name
  dnd-sheet has, in any case form; uses the typographic apostrophe `’`; keeps each paragraph of `MIN_RATIO_LENGTH`
  characters or more at 60–180% of the English length; and has about as many sentences as the English (`SENTENCES`;
  a Ukrainian abbreviation such as «див.» or «т. д.» never ends one);
- `name_uk` has no parentheses (the site adds the English) and, for a name dnd-sheet has, is dnd-sheet's
  (`translation/names/`, corrected by `translation/names-override.yml`), except the records in `SAME_NAME_AS_DND`;
  an A5E background renamed «<Name> (A5E)» (`A5E_RENAMED_SUFFIX`) keeps the suffix in Ukrainian, and only it;
- a species, subclass, spell, item, feat or background `name_uk` is no `name-clash`: not (normalised: case,
  apostrophes, spaces) a name dnd-sheet shows for its own of the category (the pinned dnd reference), another
  record's of the batch, or one of the other translated batches of the kind (the `*.uk.json` next to the file);
- a feature's name and text are translated (its level and uses stay as in the English), and the features keep the
  English order (M6: the effects overlay addresses a feature by index and level): a feature whose text has the
  numbers, dice, links and Markdown of another feature of its level, not its own, is named as moved;
- a background's equipment stays as in the English but the `text_uk` of its entries (a `special` line, a kind with an
  exception), which is translated like a name (`не перекладено` when still the English or with no Ukrainian
  letter); its feature name (`data.feature`, `mechanics.feature`) is one translated name that heads its paragraph
  of the text as in the English (`**<name>:**`);
- a species' or background's own languages (dnd 528a87b) stay as in the English but `languages_custom[].name_uk`
  and `languages_custom_any[].text_uk`, translated like the equipment's `text_uk` (`name_en`, `text_en`, `count`
  byte for byte);
- `**Choice by the book:** …` is translated as `**Вибір за книгою:** …`, and only where the English has it;
- every number of a species' `mechanics` (speed, darkvision, ability increases and choice) is in the English text
  (its traits and features): the mapper read it from there, so a number the text does not have is a mapper bug.
"""

import argparse
import json
import re
import sys
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

import yaml

from homebrew.authoring.domain.dnd_reference import CLASH_CATEGORIES, dnd_clash_names, normalise_name
from tools.open5e.common import A5E_RENAMED_SUFFIX, OUT_DIR, REPO, SAME_NAME_AS_DND, compact_name

#: The translation kit: dnd-sheet's pinned rules, glossary and names (`SOURCE`), homebrew's avoid list and name
#: overrides, the brief, the licenses.
TRANSLATION = REPO / "translation"
#: Reviewed exceptions for the committed batches (`source_key` and the reason as printed): the command prints a waived
#: problem as waived and does not fail on it; a waiver of a checked record that matches nothing fails (stale).
WAIVERS = OUT_DIR / "check-waivers.yml"

#: The text fields of `draft.data` per kind (translated); every other field of `data` must stay as in the English.
TEXT_DATA = {
    "spell": ("casting_time", "range", "components", "duration", "at_higher_levels"),
    "item": ("base_item", "group", "cost", "weight", "armor_class", "damage", "properties", "stealth", "strength"),
    "feat": ("prerequisite",),
}
#: A background's equipment (`mechanics.starting_equipment`): its entries' `text_uk` are the only text in it (a
#: `special` line, a kind of equipment with an exception: English in the `.en.json`, Ukrainian in the `.uk.json`).
EQUIPMENT = "draft.mechanics.starting_equipment"
#: A species' or background's own languages (`compendium-format.json` → `homebrew.languages`, dnd 528a87b): the list
#: and the field of its items that is translated (English in the `.en.json`, Ukrainian in the `.uk.json`).
OWN_LANGUAGES = {"draft.mechanics.languages_custom": "name_uk", "draft.mechanics.languages_custom_any": "text_uk"}
#: A background's feature name: in `data` and in the mechanics, one translated name.
FEATURE_PATHS = ("draft.data.feature", "draft.mechanics.feature")
#: The «by the book» line the mapper writes (English) and its translation.
CHOICE_EN, CHOICE_UK = "**Choice by the book:**", "**Вибір за книгою:**"
CYRILLIC = re.compile("[а-яіїєґ]", re.IGNORECASE)
#: The length rule applies to paragraphs at least this long in English (`Instantaneous` → `Миттєва` is fine).
MIN_RATIO_LENGTH = 80
RATIO = (0.6, 1.8)
#: Sentences: the Ukrainian may have this share (at least one) more or fewer than the English (merged, split).
SENTENCES = 0.15
#: Roman numerals: kept in Latin where the English field has the same one (`type II`), except in `components`
#: (`V` there is the verbal component: «В»).
ROMAN = frozenset({"I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"})
#: How many Latin-letter words a problem line names (an untranslated text would list them all).
LATIN_SHOWN = 10

#: A die: `2d6`, `d20`, `d%`, a table header's `D6` (compared as `d6`), and one the source glued to a word (`take1d10`,
#: `a5d8`).
DICE = re.compile(r"(?<!\w)\d*[dD](?:\d+|%)(?!\w)|(?<=[^\W\d_])\d+d(?:\d+|%)(?!\w)")
#: A Ukrainian die in a table row (`| К6 | Ефект |`, `| к20 |`), compared as `d6`, `d20`; elsewhere dice stay `2d6`.
TABLE_DIE = re.compile(r"(?<!\w)[Кк](\d+|%)(?!\w)")
#: Units an English source glues to the number (`100gp`, `5ft.`), and the Ukrainian ones.
UNITS = r"(?:gp|sp|cp|ep|pp|ft|lbs?|mi|зм|ср|мм|ем|пм|фт|фнт)\b"
#: A number, not a piece of a die, a word or a decimal (`1.5`, `1,5`), or one glued to a unit (`100gp`).
NUMBER = re.compile(rf"(?<![\w.,])\d+(?={UNITS}|(?!\w|[.,]\d))")
#: Ordinals, compared by their number: `3rd`, `5th-level` (English), `3-го`, `5-й` (Ukrainian).
ORDINAL_EN = re.compile(r"(\d+)(?:st|nd|rd|th)\b")
ORDINAL_UK = re.compile(r"(\d+)-[а-яіїєґ’]+", re.IGNORECASE)
#: A thousands separator (`1,000`, `1 000` with a space, a no-break or a narrow no-break space), dropped.
THOUSANDS = re.compile(r"(?<=\d)[,\u00a0\u202f ](?=\d{3}(?!\d))")
LINK_TARGET = re.compile(r"\]\(([^)\s]+)\)")
BARE_URL = re.compile(r"https?://[^\s)\]]+")
LATIN_WORD = re.compile(r"[A-Za-z]+")
WRONG_APOSTROPHES = ("'", "ʼ")
#: A sentence's end: `.`, `!`, `?`, `…` (closing marks after it) before the end of the text or a capital letter
#: (`3 lb. of oil` is not an end, `3 lb. You` is, in both languages alike).
SENTENCE_END = re.compile(r"[.!?…]+[*_)»\"”]*(?=\s*$|\s+[«\"“*_(\[]*[A-ZА-ЯІЇЄҐ])")
#: Ukrainian abbreviations whose dot never ends a sentence («див. „Кодекс істот“», «і т. д.», «с. 5», «10 хв.»).
ABBREVIATION = re.compile(r"(?<![^\W\d_])(?:[Дд]ив|[Нн]апр|т\.\s?д|т\.\s?ін|т\.\s?п|с|хв|год)\.")
PARAGRAPH = re.compile(r"\n\s*\n")


def _paragraphs(text: str) -> list[str]:
    return [block for block in PARAGRAPH.split(text) if block.strip()]


def _table_cells(text: str) -> list[int]:
    return [line.count("|") for line in text.splitlines() if line.lstrip().startswith("|")]


def _single_stars(text: str) -> int:
    return re.sub(r"^\s*\*\s", "", _without_links(text).replace("**", ""), flags=re.M).count("*")


#: Markdown shape: what is counted in the English and the Ukrainian (they must agree).
SHAPE: tuple[tuple[str, Callable[[str], object]], ...] = (
    ("абзаців", lambda text: len(_paragraphs(text))),
    ("пунктів списку", lambda text: len(re.findall(r"^\s*(?:[-*+]|\d+[.)])\s", text, re.M))),
    ("рядків таблиці", lambda text: len(_table_cells(text))),
    ("комірок у рядках таблиці (позначок |)", _table_cells),
    ("заголовків", lambda text: len(re.findall(r"^#{1,6}\s", text, re.M))),
    ("позначок **", lambda text: text.count("**")),
    ("позначок * (курсив)", _single_stars),
)


@dataclass(frozen=True)
class Problem:
    key: str
    reason: str

    def line(self) -> str:
        return f"{self.key}: {self.reason}"


@dataclass(frozen=True)
class Forbidden:
    pattern: re.Pattern[str]
    #: What to write instead.
    uk: str
    #: From dnd-sheet's glossary (else homebrew's own list).
    glossary: bool

    def reason(self, found: str) -> str:
        return f"«{found}» — за глосарієм «{self.uk}»" if self.glossary else f"«{found}» — пишіть «{self.uk}»"


Hit = tuple[Forbidden, re.Match[str]]


def _any_ending(word: str) -> str:
    """A word's stem (its last letters may change) and any ending; a word of three letters or fewer as it is."""
    if len(word) <= 3:
        return re.escape(word)
    return re.escape(word[: -2 if len(word) >= 6 else -1]) + r"\w*"


def name_pattern(name: str, word: Callable[[str], str] = _any_ending) -> re.Pattern[str]:
    """A dnd-sheet name in any case form: word by word, each word's stem (its last letters may change) and any
    ending, whole words only (`Бойовий заклинатель` matches «бойового заклинателя»). `word` gives one word's
    pattern (`tools.open5e.terms_report` passes its own, Ukrainian inflections)."""
    words = re.findall(r"\w+(?:[’']\w+)*", name)
    return re.compile(r"\b" + r"\W+".join(word(one) for one in words) + r"\b", re.IGNORECASE)


@dataclass(frozen=True)
class Rules:
    forbidden: tuple[Forbidden, ...]
    #: dnd-sheet's Ukrainian names per kind, by `compact_name` of the English (several when its books differ).
    dnd_names: dict[str, dict[str, frozenset[str]]]
    #: dnd-sheet's multi-word names (lowercase) that a forbidden pattern matches: a hit inside one of them, in any
    #: case form, is allowed.
    exempt_names: tuple[str, ...] = ()

    def forbidden_hits(self, text: str) -> list[Hit]:
        """Every forbidden spelling in `text`. Where homebrew's list and dnd-sheet's glossary both forbid the same text
        (both have «ячейка» and «палочка»; homebrew's also in capitals), the glossary's rule alone reports it."""
        hits: list[Hit] = []
        for rule in self.forbidden:
            for found in rule.pattern.finditer(text):
                if rule.glossary or not any(
                    kept_rule.glossary and found.start() < kept.end() and kept.start() < found.end()
                    for kept_rule, kept in hits
                ):
                    hits.append((rule, found))
        return hits

    def exempt(self, text: str, hit: Hit) -> bool:
        """The hit lies inside a dnd-sheet name written in the text (in any case form)."""
        found = hit[1]
        for name in self.exempt_names:
            for written in _name_pattern(name).finditer(text):
                if written.start() <= found.start() and found.end() <= written.end():
                    return True
        return False


_NAME_PATTERNS: dict[str, re.Pattern[str]] = {}


def _name_pattern(name: str) -> re.Pattern[str]:
    if name not in _NAME_PATTERNS:
        _NAME_PATTERNS[name] = name_pattern(name)
    return _NAME_PATTERNS[name]


def read_source(translation: Path = TRANSLATION) -> tuple[str, dict[str, str]]:
    """`SOURCE`: the dnd-sheet commit and the pinned files (path under `translation/` → path in dnd-sheet)."""
    commit, files = "", {}
    for line in (translation / "SOURCE").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        here, there = line.split()
        if here == "commit":
            commit = there
        else:
            files[here] = there
    return commit, files


def read_overrides(translation: Path = TRANSLATION) -> list[dict[str, str]]:
    """`names-override.yml`: homebrew's corrections to dnd-sheet's names (`file`, `id`, `dnd`, `uk`)."""
    data = yaml.safe_load((translation / "names-override.yml").read_text(encoding="utf-8"))
    return list(data.get("overrides") or [])


def name_rows(translation: Path = TRANSLATION) -> dict[str, list[dict]]:
    """dnd-sheet's name layers (path under `translation/` → rows), with `names-override.yml` applied. An override
    whose `dnd` name is no longer the pinned one is an error (re-pinned: check the override)."""
    names = translation / "names"
    rows = {}
    for path in sorted(names.rglob("*.json")):
        content = json.loads(path.read_text(encoding="utf-8"))
        rows[path.relative_to(translation).as_posix()] = content["items"] if isinstance(content, dict) else content
    for override in read_overrides(translation):
        row = next((row for row in rows[override["file"]] if row["id"] == override["id"]), None)
        if row is None or row["name_uk"] != override["dnd"]:
            raise ValueError(f"names-override.yml: {override['file']} {override['id']} is not «{override['dnd']}»")
        row["name_uk"] = override["uk"]
    return rows


def load_rules(translation: Path = TRANSLATION) -> Rules:
    forbidden: list[Forbidden] = []
    for file, glossary in (("glossary.uk.yml", True), ("avoid-homebrew.yml", False)):
        data = yaml.safe_load((translation / file).read_text(encoding="utf-8"))
        flags = 0 if glossary else re.IGNORECASE
        for term in data.get("terms", []):
            forbidden += [Forbidden(re.compile(raw, flags), term["uk"], glossary) for raw in term.get("avoid") or []]
    rows = name_rows(translation)
    dnd_names: dict[str, dict[str, set[str]]] = {"spell": {}, "feat": {}, "item": {}}
    for kind, file in (("spell", "names/spells.json"), ("feat", "names/feats.json")):
        for row in rows[file]:
            dnd_names[kind].setdefault(compact_name(row["en"]), set()).add(row["name_uk"])
    for file, found in rows.items():
        if file.startswith("names/items/"):
            for row in found:
                slug = row["id"].rsplit("/", 1)[-1]
                dnd_names["item"].setdefault(compact_name(slug.replace("-", " ")), set()).add(row["name_uk"])
    rules = Rules(tuple(forbidden), {})
    all_names = {row["name_uk"].lower() for found in rows.values() for row in found}
    exempt = sorted(name for name in all_names if len(name.split()) > 1 and rules.forbidden_hits(name))
    frozen = {kind: {key: frozenset(found) for key, found in by.items()} for kind, by in dnd_names.items()}
    return Rules(tuple(forbidden), frozen, tuple(exempt))


# --- one text -----------------------------------------------------------------


def _without_links(text: str) -> str:
    return BARE_URL.sub(" ", LINK_TARGET.sub("] ", text))


def _links(text: str) -> Counter[str]:
    return Counter(LINK_TARGET.findall(text)) + Counter(BARE_URL.findall(LINK_TARGET.sub("]", text)))


def _dice(text: str) -> Counter[str]:
    """The dice of a text (links already dropped), lowercase (`D6` → `d6`), with a table row's `К6` as `d6`."""
    found = Counter(die.lower() for die in DICE.findall(text))
    for line in text.splitlines():
        if line.lstrip().startswith("|"):
            found.update(f"d{size}" for size in TABLE_DIE.findall(line))
    return found


def _numbers(text: str) -> Counter[str]:
    plain = DICE.sub(" ", _without_links(text))
    plain = ORDINAL_UK.sub(r"\1", ORDINAL_EN.sub(r"\1", plain))
    return Counter(str(int(number)) for number in NUMBER.findall(THOUSANDS.sub("", plain)))


def _counted(what: str, lost: Counter[str], added: Counter[str], key=None) -> Iterator[str]:
    """`загублено <what> X` / `зайве <what> X` per value, `(×N)` when more than one."""
    lost_word, added_word = {"кістку": ("загублено кістку", "зайва кістка")}.get(
        what, (f"загублено {what}", f"зайве {what}")
    )
    for word, counts in ((lost_word, lost), (added_word, added)):
        for value in sorted(counts, key=key):
            times = f" (×{counts[value]})" if counts[value] > 1 else ""
            yield f"{word} {value}{times}"


def _sentences(text: str) -> int:
    plain = ABBREVIATION.sub(lambda found: found.group(0)[:-1], _without_links(text))
    return len(SENTENCE_END.findall(plain))


def _ratio(en: str, uk: str) -> str | None:
    ratio = len(uk) / len(en)
    if RATIO[0] <= ratio <= RATIO[1]:
        return None
    low, high = round(RATIO[0] * 100), round(RATIO[1] * 100)
    return f"довжина {round(ratio * 100)}% від англійського (норма {low}–{high}%)"


def _length(en: str, uk: str) -> Iterator[str]:
    """The length rule per paragraph (the whole text when the paragraphs do not pair up), and the sentence count."""
    en_parts, uk_parts = _paragraphs(en), _paragraphs(uk)
    pairs = list(zip(en_parts, uk_parts, strict=True)) if len(en_parts) == len(uk_parts) else [(en, uk)]
    for index, (one_en, one_uk) in enumerate(pairs, start=1):
        if len(one_en) >= MIN_RATIO_LENGTH and (reason := _ratio(one_en, one_uk)):
            yield reason if len(pairs) == 1 else f"абзац {index}: {reason}"
    en_count, uk_count = _sentences(en), _sentences(uk)
    if en_count >= 2 and abs(uk_count - en_count) > max(1, int(en_count * SENTENCES)):
        side = "менше" if uk_count < en_count else "більше"
        yield f"речень {side}, ніж в англійському: {en_count} → {uk_count} (пропущено чи додано речення?)"


def _check_text(en: str, uk: object, rules: Rules, *, prose: bool, roman: bool = True) -> Iterator[str]:
    """The problems of one translated text (`prose`: Markdown shape, length and sentences are checked too; `roman`:
    a Roman numeral the English has may stay in Latin)."""
    if not isinstance(uk, str) or not uk.strip():
        yield "порожній текст"
        return
    en_plain, uk_plain = _without_links(en), _without_links(uk)
    en_dice, uk_dice = _dice(en_plain), _dice(uk_plain)
    yield from _counted("кістку", en_dice - uk_dice, uk_dice - en_dice)
    en_numbers, uk_numbers = _numbers(en), _numbers(uk)
    yield from _counted("число", en_numbers - uk_numbers, uk_numbers - en_numbers, key=int)
    en_links, uk_links = _links(en), _links(uk)
    yield from _counted("посилання", en_links - uk_links, uk_links - en_links)
    if prose:
        for label, count in SHAPE:
            if count(en) != count(uk):
                yield f"markdown змінено: {label} {count(en)} → {count(uk)}"
    allowed = ROMAN & set(LATIN_WORD.findall(DICE.sub(" ", en_plain))) if roman else frozenset()
    latin = [word for word in LATIN_WORD.findall(DICE.sub(" ", uk_plain)) if word not in allowed]
    if latin:
        words = list(dict.fromkeys(latin))
        more = f" і ще {len(words) - LATIN_SHOWN}" if len(words) > LATIN_SHOWN else ""
        yield "латиницею " + ", ".join(f"«{word}»" for word in words[:LATIN_SHOWN]) + more
    reasons = [
        rule.reason(found.group(0)) for rule, found in rules.forbidden_hits(uk) if not rules.exempt(uk, (rule, found))
    ]
    yield from dict.fromkeys(reasons)
    yield from (f"апостроф {mark} — пишіть ’" for mark in WRONG_APOSTROPHES if mark in uk_plain)
    if prose:
        yield from _length(en, uk)


# --- one record ---------------------------------------------------------------


def _shown(value: object) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _compare(path: str, en: object, uk: object, prose: dict[str, bool], texts: list) -> Iterator[str]:
    """What is not text must equal the English (objects field by field); the text fields (`prose`: path → whether
    it is prose) are collected in `texts` for `_check_pair`."""
    if path in prose:
        texts.append((path, en, uk, prose[path]))
    elif (
        (path.startswith(EQUIPMENT) or path in OWN_LANGUAGES)
        and isinstance(en, list)
        and isinstance(uk, list)
        and len(en) == len(uk)
    ):
        for index, (one_en, one_uk) in enumerate(zip(en, uk, strict=True)):
            yield from _compare(f"{path}.{index}", one_en, one_uk, prose, texts)
    elif path == "draft.features" and isinstance(en, list) and isinstance(uk, list):
        if len(en) != len(uk):
            yield f"змінено {path}: вмінь було {len(en)}, стало {len(uk)}"
            return
        for index, (one_en, one_uk) in enumerate(zip(en, uk, strict=True)):
            yield from _compare(f"{path}.{index}", one_en, one_uk, prose, texts)
    elif isinstance(en, dict) and isinstance(uk, dict):
        prefix = f"{path}." if path else ""
        yield from (f"немає поля {prefix}{name}" for name in en if name not in uk)
        yield from (f"зайве поле {prefix}{name}" for name in uk if name not in en)
        for name, value in en.items():
            if name in uk:
                yield from _compare(f"{prefix}{name}", value, uk[name], prose, texts)
    elif uk != en:
        yield f"змінено {path} (було «{_shown(en)}»)"


def _text_paths(en: dict) -> tuple[dict[str, bool], set[str]]:
    """The translated fields of an English record (path → whether it is prose) and those of them translated like a
    name (a background's equipment and own-language lines, its feature)."""
    prose = {"draft.name_uk": False, "draft.text_uk": True}
    prose |= {f"draft.data.{field}": True for field in TEXT_DATA.get(en["kind"], ())}
    for index, _ in enumerate(en["draft"].get("features") or []):
        prose |= {f"draft.features.{index}.name": False, f"draft.features.{index}.text_uk": True}
    names = set(_equipment_texts(en)) | set(_own_language_texts(en))
    if en["kind"] == "background":
        names |= set(FEATURE_PATHS)
    prose |= dict.fromkeys(names, False)
    return prose, names


def record_texts(en: dict, uk: dict) -> list[tuple[str, object, object]]:
    """Every translated field of a record as the checker reads it: `(path, English, Ukrainian)`."""
    texts: list[tuple[str, object, object, bool]] = []
    for _ in _compare("", en, uk, _text_paths(en)[0], texts):
        pass
    return [(path, english, translated) for path, english, translated, _ in texts]


def _check_record(en: dict, uk: dict, rules: Rules) -> Iterator[str]:
    yield from _mechanics_in_text(en)
    prose, names = _text_paths(en)
    texts: list[tuple[str, object, object, bool]] = []
    yield from _compare("", en, uk, prose, texts)
    yield from _feature_order(en["draft"], uk.get("draft"))
    for path, english, translated, is_prose in texts:
        if path in names and isinstance(english, str) and _untranslated(english, translated):
            yield f"{path}: не перекладено"
            continue
        pair = (english, translated)
        if path == "draft.name_uk" and _renamed(en) and str(translated).endswith(A5E_RENAMED_SUFFIX):
            # The suffix is the mark, not a word to translate: the name is checked without it.
            pair = (str(english).removesuffix(A5E_RENAMED_SUFFIX), str(translated)[: -len(A5E_RENAMED_SUFFIX)])
        roman = path != "draft.data.components"
        reasons = _check_pair(*pair, rules, prose=is_prose, roman=roman)
        yield from (f"{path}: {reason}" for reason in reasons)
    draft = uk.get("draft")
    name_uk = draft.get("name_uk") if isinstance(draft, dict) else None
    if isinstance(name_uk, str) and name_uk.strip():
        yield from (f"draft.name_uk: {reason}" for reason in _check_name(en, name_uk, rules))
    if isinstance(draft, dict):
        if en["kind"] == "background":
            yield from _feature_name(en["draft"], draft)
        yield from _choice_by_the_book(str(en["draft"].get("text_uk") or ""), draft.get("text_uk"))


def _feature_order(en: dict, uk: object) -> Iterator[str]:
    """M6: the translation keeps the English order of features of one level. The effects overlay (and the import)
    address a feature by its index and level, so two features of one level swapped would take each other's effects.
    Levels and counts by index are `_compare`'s (`змінено draft.features.N.level`); here a Ukrainian feature whose
    text is not its English one's by `_fingerprint` but is exactly another same-level feature's (that one's own,
    unique in the level) is named. Features nothing tells apart are taken in order: the order is the contract."""
    features = en.get("features") or []
    theirs = uk.get("features") if isinstance(uk, dict) else None
    if not isinstance(theirs, list) or len(theirs) != len(features):
        return
    by_level: dict[object, list[int]] = {}
    for index, feature in enumerate(features):
        by_level.setdefault(feature.get("level"), []).append(index)
    for level, indexes in by_level.items():
        if len(indexes) < 2:
            continue
        prints = {index: _fingerprint(features[index].get("text_uk")) for index in indexes}
        for index in indexes:
            translated = theirs[index].get("text_uk") if isinstance(theirs[index], dict) else None
            found = _fingerprint(translated)
            if found == prints[index]:
                continue
            same = [other for other in indexes if prints[other] == found]
            if len(same) == 1:
                [other] = same
                was, now = features[index].get("name"), features[other].get("name")
                yield (
                    f"draft.features.{index}: порядок вмінь рівня {level} змінено: тут переклад «{now}» (вміння "
                    f"{other}), а не «{was}» — тримайте порядок англійського"
                )


def _fingerprint(text: object) -> tuple:
    """What a text keeps through translation (`_check_text` holds it to it): its numbers, dice, links and Markdown
    shape."""
    if not isinstance(text, str):
        return ()
    plain = _without_links(text)
    shape = tuple(json.dumps(count(text)) for _, count in SHAPE)
    return (sorted(_numbers(text).items()), sorted(_dice(plain).items()), sorted(_links(text).items()), shape)


def _equipment_texts(en: dict) -> Iterator[str]:
    """The paths of the `text_uk` of a background's equipment entries (`draft.mechanics.starting_equipment.0._.3`)."""
    mechanics = en["draft"].get("mechanics")
    groups = mechanics.get("starting_equipment") if isinstance(mechanics, dict) else None
    for index, group in enumerate(groups if isinstance(groups, list) else []):
        for option, entries in group.items() if isinstance(group, dict) else ():
            for position, entry in enumerate(entries if isinstance(entries, list) else []):
                if isinstance(entry, dict) and "text_uk" in entry:
                    yield f"{EQUIPMENT}.{index}.{option}.{position}.text_uk"


def _own_language_texts(en: dict) -> Iterator[str]:
    """The paths of the translated field of every own language and hinted pick
    (`draft.mechanics.languages_custom.0.name_uk`, `draft.mechanics.languages_custom_any.1.text_uk`)."""
    mechanics = en["draft"].get("mechanics")
    for path, field in OWN_LANGUAGES.items():
        items = mechanics.get(path.rsplit(".", 1)[1]) if isinstance(mechanics, dict) else None
        for index, item in enumerate(items if isinstance(items, list) else []):
            if isinstance(item, dict) and field in item:
                yield f"{path}.{index}.{field}"


def _untranslated(english: str, translated: object) -> bool:
    """A name or line still the English one, or with no Ukrainian letter."""
    return (
        isinstance(translated, str)
        and bool(translated.strip())
        and (translated.strip() == english.strip() or not CYRILLIC.search(translated))
    )


def _feature_name(en: dict, uk: dict) -> Iterator[str]:
    """A background's feature name: one translation in `data.feature` and `mechanics.feature`, heading its paragraph
    of the text as the English one heads it (`**<name>:**`)."""
    data, mechanics = uk.get("data"), uk.get("mechanics")
    name = data.get("feature") if isinstance(data, dict) else None
    other = mechanics.get("feature") if isinstance(mechanics, dict) else None
    if isinstance(mechanics, dict) and other != name:
        yield f"draft.mechanics.feature: має збігатися з draft.data.feature («{_shown(name)}»)"
    english = (en.get("data") or {}).get("feature")
    text = uk.get("text_uk")
    if (
        isinstance(english, str)
        and f"**{english}:**" in str(en.get("text_uk") or "")
        and isinstance(name, str)
        and name.strip()
        and isinstance(text, str)
        and f"**{name}:**" not in text
    ):
        yield f"draft.text_uk: немає заголовка «**{name}:**» — назва особливості з draft.data.feature"


def _choice_by_the_book(en: str, uk: object) -> Iterator[str]:
    """`**Choice by the book:** …` is translated as `**Вибір за книгою:** …`, and only where the English has it."""
    if not isinstance(uk, str):
        return
    has_en = any(block.lstrip().startswith(CHOICE_EN) for block in _paragraphs(en))
    has_uk = any(block.lstrip().startswith(CHOICE_UK) for block in _paragraphs(uk))
    if CHOICE_EN in uk:
        yield f"draft.text_uk: «{CHOICE_EN}» — пишіть «{CHOICE_UK}»"
    elif has_en and not has_uk:
        yield f"draft.text_uk: немає рядка «{CHOICE_UK} …»: в англійському він є"
    if has_uk and not has_en:
        yield f"draft.text_uk: зайвий рядок «{CHOICE_UK}»: в англійському його немає"


def _check_pair(en: object, uk: object, rules: Rules, *, prose: bool, roman: bool) -> Iterator[str]:
    if en is None:
        if uk is not None:
            yield "в англійському null, у перекладі теж має бути null"
        return
    if isinstance(en, list):
        if not isinstance(uk, list) or len(uk) != len(en):
            yield f"має бути список із {len(en)} текстів, як в англійському"
            return
        for index, (one_en, one_uk) in enumerate(zip(en, uk, strict=True)):
            reasons = _check_pair(one_en, one_uk, rules, prose=prose, roman=roman)
            yield from (f"[{index}] {reason}" for reason in reasons)
        return
    yield from _check_text(str(en), uk, rules, prose=prose, roman=roman)


def _renamed(en: dict) -> bool:
    """An A5E background the mapper renamed «<Name> (A5E)»: dnd-sheet has a background of its English name."""
    return str(en["draft"].get("name_en") or "").endswith(A5E_RENAMED_SUFFIX)


def _check_name(en: dict, name_uk: str, rules: Rules) -> Iterator[str]:
    core = name_uk
    if _renamed(en):
        if name_uk.endswith(A5E_RENAMED_SUFFIX):
            core = name_uk[: -len(A5E_RENAMED_SUFFIX)]
        else:
            yield f"англійська назва закінчується «{A5E_RENAMED_SUFFIX}» — українська теж має: «…{A5E_RENAMED_SUFFIX}»"
    if "(" in core or ")" in core:
        yield "без дужок — англійську назву сайт додає сам"
    name_en = en["draft"]["name_en"]
    known = rules.dnd_names.get(en["kind"], {}).get(compact_name(name_en))
    if known and name_uk not in known and en["source_key"] not in SAME_NAME_AS_DND:
        yield (
            f"dnd-sheet називає «{name_en}» "
            + " або ".join(f"«{name}»" for name in sorted(known))
            + " — пишіть так само"
        )


def _mechanics_in_text(en: dict) -> Iterator[str]:
    """A species' mechanics number the English text (and its features' texts) does not have."""
    mechanics = en["draft"].get("mechanics")
    if en["kind"] != "species" or not isinstance(mechanics, dict):
        return
    features = en["draft"].get("features") or []
    numbers = _numbers("\n\n".join([en["draft"]["text_uk"], *(f.get("text_uk") or "" for f in features)]))
    found: list[tuple[str, object]] = [("speed", mechanics.get("speed"))]
    if mechanics.get("darkvision"):
        found.append(("darkvision", mechanics["darkvision"]))
    found += [(f"ability_fixed.{key}", value) for key, value in (mechanics.get("ability_fixed") or {}).items()]
    if isinstance(mechanics.get("ability_choice"), dict):
        found.append(("ability_choice.amount", mechanics["ability_choice"].get("amount")))
    for path, value in found:
        if isinstance(value, int) and str(value) not in numbers:
            yield f"mechanics.{path}: числа {value} немає в англійському тексті"


# --- a batch ------------------------------------------------------------------


def _records(batch: object) -> list | None:
    records = batch.get("records") if isinstance(batch, dict) else None
    return records if isinstance(records, list) else None


def check_batch(en: object, uk: object, rules: Rules, taken: dict[str, str] | None = None) -> list[Problem]:
    """Every problem of the translated batch `uk` against the English batch `en` (both as read from JSON). `taken`:
    the Ukrainian names of species and subclasses in the other batches of the kind (`taken_names`)."""
    english, translated = _records(en), _records(uk)
    if english is None:
        return [Problem("файл", "англійський файл не є пакетом (немає списку records)")]
    if translated is None:
        return [Problem("файл", "немає списку records")]
    problems: list[Problem] = []
    by_key: dict[str, dict] = {}
    for index, record in enumerate(translated):
        key = record.get("source_key") if isinstance(record, dict) else None
        if not isinstance(key, str) or not key:
            problems.append(Problem(f"#{index + 1}", "запис без source_key"))
        elif key in by_key:
            problems.append(Problem(key, "запис повторюється"))
        else:
            by_key[key] = record
    english_keys = set()
    for record in english:
        key = record["source_key"]
        english_keys.add(key)
        if key not in by_key:
            problems.append(Problem(key, "немає запису в перекладі"))
            continue
        problems += [Problem(key, reason) for reason in _check_record(record, by_key[key], rules)]
    problems += _name_clashes(english, by_key, taken or {})
    problems += [
        Problem(key, "зайвий запис: в англійському файлі його немає") for key in by_key if key not in english_keys
    ]
    return problems


#: What a `name-clash` says the dnd entry is.
CLASH_WHAT = {
    "species": "вид",
    "subclass": "підклас",
    "spell": "закляття",
    "item": "предмет",
    "feat": "риса",
    "background": "передісторія",
}


def _name_clashes(english: list, by_key: dict[str, dict], taken: dict[str, str]) -> list[Problem]:
    """`name-clash`: a species, subclass, spell, item, feat or background whose Ukrainian name (normalised) dnd-sheet
    shows for its own of the category, an earlier record of the batch has, or another batch of the kind has
    (`taken`)."""
    found: list[Problem] = []
    seen: dict[str, str] = {}
    for record in english:
        kind, translated = record["kind"], by_key.get(record["source_key"])
        draft = translated.get("draft") if isinstance(translated, dict) else None
        name = draft.get("name_uk") if isinstance(draft, dict) else None
        if kind not in CLASH_CATEGORIES or not isinstance(name, str) or not name.strip():
            continue
        key, shown = record["source_key"], normalise_name(name.strip())
        what = CLASH_WHAT[kind]
        english = normalise_name(str(record["draft"].get("name_en") or ""))
        dnd_english = dnd_clash_names(kind).get(shown)
        if dnd_english is not None and english not in dnd_english and key not in SAME_NAME_AS_DND:
            found.append(Problem(key, f"draft.name_uk: name-clash: «{name}» — так називається {what} у dnd-sheet"))
        elif clash := seen.get(shown) or taken.get(shown):
            found.append(Problem(key, f"draft.name_uk: name-clash: «{name}» уже має {clash}"))
        seen.setdefault(shown, key)
    return found


def taken_names(path: Path) -> dict[str, str]:
    """The Ukrainian names of species and subclasses in the other translated batches next to `path` (normalised →
    `<file>, <source_key>`)."""
    found: dict[str, str] = {}
    for other in sorted(path.parent.glob("*.uk.json")):
        if other.resolve() == path.resolve():
            continue
        content, error = _read(other)
        for record in (_records(content) or []) if error is None else []:
            draft = record.get("draft") if isinstance(record, dict) else None
            name = draft.get("name_uk") if isinstance(draft, dict) else None
            if record.get("kind") in CLASH_CATEGORIES and isinstance(name, str) and name.strip():
                found.setdefault(normalise_name(name.strip()), f"{other.name}, {record.get('source_key')}")
    return found


def english_path(path: Path) -> Path | None:
    """The English batch next to a `<document>-NNN.uk.json`."""
    return path.with_name(path.name[: -len(".uk.json")] + ".en.json") if path.name.endswith(".uk.json") else None


def _read(path: Path) -> tuple[object, str | None]:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig")), None
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        return None, str(exc)


@dataclass(frozen=True)
class Waiver:
    """A reviewed exception (`check-waivers.yml`): the checker is wrong about one problem of one record."""

    source_key: str
    #: The reason exactly as the checker prints it after «<source_key>: ».
    problem: str

    def waives(self, problem: Problem) -> bool:
        return (problem.key, problem.reason) == (self.source_key, self.problem)


def read_waivers(path: Path = WAIVERS) -> list[Waiver]:
    """The waivers of `path` (`waivers: [{source_key, problem, reason}]`); no file, none. An entry without its
    `source_key` or `problem` is a `ValueError`."""
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    waivers = []
    for index, one in enumerate(data.get("waivers") or [], start=1):
        if not isinstance(one, dict) or not all(one.get(field) for field in ("source_key", "problem")):
            raise ValueError(f"{path.name}: waiver {index} needs a source_key and a problem: {one!r}")
        waivers.append(Waiver(str(one["source_key"]), str(one["problem"])))
    return waivers


def split_waived(problems: list[Problem], waivers: Sequence[Waiver]) -> tuple[list[Problem], list[Problem]]:
    """`problems` as (still problems, waived)."""
    kept: list[Problem] = []
    waived: list[Problem] = []
    for problem in problems:
        (waived if any(waiver.waives(problem) for waiver in waivers) else kept).append(problem)
    return kept, waived


def _waivers_of(parser: argparse.ArgumentParser, given: Path | None) -> tuple[Path, list[Waiver]]:
    """`--waivers` (a usage error when the file is missing or an entry malformed), else the committed file."""
    if given is not None and not given.is_file():
        parser.error(f"--waivers {given}: no such file")
    path = given or WAIVERS
    try:
        return path, read_waivers(path)
    except ValueError as error:
        parser.error(str(error))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.open5e.check", description=__doc__.split("\n")[0])
    parser.add_argument("files", nargs="+", type=Path, help="translated batches (<document>-NNN.uk.json)")
    parser.add_argument("--en", type=Path, help="the English batch (default: the .en.json next to the file)")
    parser.add_argument("--waivers", type=Path, help="reviewed exceptions (default: content/open5e/check-waivers.yml)")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if args.en and len(args.files) > 1:
        parser.error("--en goes with one file only")
    pairs = [(path, args.en or english_path(path)) for path in args.files]
    for path, en_path in pairs:
        if en_path is None or not en_path.exists():
            parser.error(f"{path}: no English batch (name it <document>-NNN.uk.json next to the .en.json, or --en)")
    rules = load_rules()
    args.waivers, waivers = _waivers_of(parser, args.waivers)
    failed = False
    checked: set[str] = set()
    used: set[Waiver] = set()
    for path, en_path in pairs:
        en, en_error = _read(en_path)
        uk, uk_error = _read(path)
        waived: list[Problem] = []
        if en_error or uk_error:
            problems = [Problem("файл", f"невалідний JSON — {en_error or uk_error}")]
        else:
            problems, waived = split_waived(check_batch(en, uk, rules, taken_names(path)), waivers)
            checked |= {str(record.get("source_key")) for record in _records(en) or [] if isinstance(record, dict)}
        used |= {waiver for waiver in waivers for problem in waived if waiver.waives(problem)}
        for problem in problems:
            sys.stdout.write(problem.line() + "\n")
        for problem in waived:
            sys.stdout.write(f"{problem.line()} (виняток з {args.waivers.name})\n")
        count = len(_records(uk) or [])
        summary = f"зауважень {len(problems)}" if problems else "зауважень немає"
        summary += f", винятків {len(waived)}" if waived else ""
        sys.stdout.write(f"{path.name}: записів {count}, {summary}\n")
        failed = failed or bool(problems)
    # A waiver of a record checked here that nothing matched is stale; one of a record not checked here is left alone.
    for waiver in waivers:
        if waiver.source_key in checked and waiver not in used:
            sys.stdout.write(
                f"{args.waivers.name}: виняток нічого не знаходить (приберіть його): "
                f"{waiver.source_key}: {waiver.problem}\n"
            )
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
