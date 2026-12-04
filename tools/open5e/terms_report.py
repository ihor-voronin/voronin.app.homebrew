"""`uv run python -m tools.open5e.terms_report [--referenced]`: where the batches still differ from the term table.

Writes `content/open5e/terms-report.md` from `translation/terms-homebrew.yml` and the translated batches
(`content/open5e/*/*.uk.json` with their `*.en.json`); the same files always give the same bytes. Per term (`terms`,
`spells`, `dnd_spells`): how many records count, how often the canon (`uk`) already stands in them, how often each
variant still does, in which word forms and in which batches; then the terms without a difference, then the
hand-written notes (`translation/terms-report-notes.md`, appended verbatim).

- A record counts for a term only if its English text (the fields the checker reads as text, `check.record_texts`)
  has the term: `en` split at `;` and ` / `, a parenthesis dropped (one holding `;` is more alternatives), whole
  words, an English plural or possessive allowed; a capitalised word only capitalised (`Small` the size, `Insight`
  the skill), except in `ANY_CASE_GROUPS` and the spells (the texts write them in lower case).
- A form of a Ukrainian lemma: `check.name_pattern` word by word, each word its stem (the lemma without its
  nominative ending, `LEMMA_ENDINGS`) and a Ukrainian inflection ending (`ENDINGS`), whole words, any case; a noun
  in `-ість` only its own forms (`NOUN_ITY`), a doubled consonant before `-я` also the genitive plural (`заклять`),
  a masculine noun's last-syllable і also as о or е and its fleeting о or е also dropped (`простору`, `мішечка`).
  Where a canon form and a variant (or two variants) match the same text, the longer match wins, and of the same
  span the lemma closer to what is written.
- `context` is honoured the way the checker honours dnd-sheet's names: a variant inside a phrase the context quotes
  as right («Прозріння свічки») is left, in any case form, and counted apart (`лишено за context`). A quoted phrase
  that is only the variant, or one followed by `→` (a wrong example and its fix), allows nothing.

`--referenced` refreshes `dnd_spells[*].referenced` in the table by editing those lines only (the rest of the file
stays byte for byte) and prints what changed and the dnd spells the batches mention that the table lacks. A mention
is the spell's English name (or its SRD name, `common.SRD_SPELL_NAMES`) in an English text written as a spell's name:
in italics or starred (`*magic weapon*`, Open5e's mark), as a link, before «spell»/«cantrip» or «(N charges)»
(`frostbite* (5 charges)` too) or «(DC …», after «cast» or «successful», as a name of «A or B spell» («a true
resurrection or wish spell»; not a school: «a divination or transmutation spell») or «A, B, or similar magic», or as
a whole item of a list of spells to its clause's end: after «cast» («cast cure wounds, lesser restoration, or
protection from poison»), after «spells …:» and «spells like»; a name of two words or more also after «such as» or
«enchanted with», in title case as dnd writes it (`Magic Weapon`; not inside a longer capitalised name: «Mass Faerie
Fire») and in sentence case at a sentence's start before a verb («Remove curse functions …»). Never as a plain phrase
(«this magic weapon», «the plant growth»).
"""

import argparse
import json
import re
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from tools.open5e.check import TRANSLATION, english_path, name_pattern, record_texts
from tools.open5e.common import OUT_DIR, SRD_SPELL_NAMES

TERMS = TRANSLATION / "terms-homebrew.yml"
NOTES = TRANSLATION / "terms-report-notes.md"
REPORT = OUT_DIR / "terms-report.md"
DND_SPELLS = TRANSLATION / "names" / "spells.json"
SECTIONS = ("terms", "spells", "dnd_spells")

#: Ukrainian inflection endings: a lemma (a nominative, singular or plural) loses one of `LEMMA_ENDINGS`, longest
#: first, and any of `ENDINGS` (nouns, adjectives, the verb forms the variants use) may follow its stem in a text. A
#: lemma's oblique form (`закляттів`, `ваших`) is no nominative: it keeps its letters and takes an ending after them.
LEMMA_ENDINGS = ("ий", "ій", "а", "я", "о", "е", "є", "і", "ї", "и", "й", "ь")
ENDINGS = tuple(
    sorted(
        set(LEMMA_ENDINGS)
        | {
            "ього",
            "ому",
            "ьому",
            "ого",
            "ими",
            "іми",
            "ами",
            "ями",
            "ові",
            "еві",
            "єві",
            "ої",
            "ьої",
            "ею",
            "єю",
            "ою",
        }
        | {"ом", "ем", "єм", "ів", "їв", "ей", "ам", "ям", "ах", "ях", "им", "ім", "их", "іх", "у", "ю"}
        | {"ють", "єте", "ємо", "єш", "ти", "ть", "в", "ла", "ли", "ло"},
        key=lambda ending: (-len(ending), ending),
    )
)
#: A noun in `-ість` (`невразливість`, `Непомітність`) only in its own forms: «невразливості», never the adjective
#: «невразлива» or the adverb «непомітно».
NOUN_ITY = ("ість", "ості", "істю", "остей", "остям", "остями", "остях")
#: A stem is at least this long (`рій` keeps its ending: «р» is no stem).
MIN_STEM = 3
DOUBLED = re.compile(r"([бвгґджзклмнпрстфхцчшщ])\1$", re.IGNORECASE)
ENDING_PATTERN = "(?:" + "|".join(ENDINGS) + ")?"
#: The last syllable of a masculine noun's stem: a vowel that may alternate or drop out, then one consonant.
LAST_SYLLABLE = re.compile(r"(?<![аеєиіїоуюя])([іое])([бвгґджзклмнпрстфхцчшщ])$", re.IGNORECASE)
APOSTROPHES = "['’]"
#: Groups of `terms` whose English the texts write in lower case too (`quarterstaff`, `thieves' tools`); a spell's
#: name likewise.
ANY_CASE_GROUPS = frozenset({"weapons_armor", "srd_items"})
QUOTE = re.compile(r"«([^«»]+)»(\s*→)?")


def _alternating(stem: str) -> str:
    """A masculine noun's stem (its nominative ends in one consonant, or `-ь`) with the vowel of its closed last
    syllable as the other forms write it: і alternates with о and е («простір» — «простору», «попіл» — «попелу»,
    «камінь» — «каменя»), a fleeting о or е drops out («мішечок» — «мішечка», «гаманець» — «гаманця»). A stem
    shorter than `MIN_STEM` before that vowel keeps it («біс», never «босий»)."""
    found = LAST_SYLLABLE.search(stem)
    if found is None or found.start() < MIN_STEM:
        return re.escape(stem)
    head, vowel, consonant = re.escape(stem[: found.start()]), found.group(1), re.escape(found.group(2))
    if vowel.lower() == "і":
        return f"{head}[{vowel}ОоЕе]{consonant}"
    return f"{head}{re.escape(vowel)}?{consonant}"


def _inflected(word: str) -> str:
    """One Ukrainian word in any inflection: its stem and an ending of `ENDINGS` (a word of two letters as it is)."""
    if len(word) <= 2:
        return re.escape(word)
    lower = word.lower()
    if lower.endswith("ість") and len(word) - 4 >= MIN_STEM:
        return re.escape(word[:-4]) + "(?:" + "|".join(NOUN_ITY) + ")"
    stem, stripped = word, ""
    for ending in sorted(LEMMA_ENDINGS, key=len, reverse=True):
        if lower.endswith(ending) and len(word) - len(ending) >= MIN_STEM:
            stem, stripped = word[: -len(ending)], ending
            break
    pattern = _alternating(stem) if stripped in ("", "ь") else re.escape(stem)
    pattern += ENDING_PATTERN
    if lower[-1:] in "яє" and DOUBLED.search(stem):
        pattern = f"(?:{pattern}|{re.escape(stem[:-1])}ь)"
    return pattern


def _clean(lemma: str) -> str:
    """A lemma as matched: without «quotes», `…` and `<placeholders>`."""
    return re.sub(r"<[^>]*>|[«»…]", " ", lemma).strip()


def term_pattern(lemma: str) -> re.Pattern[str]:
    """A Ukrainian lemma (one or more words) in any case form."""
    return name_pattern(_clean(lemma), word=_inflected)


def _split(text: str) -> list[str]:
    """`text` split at `;` and ` / ` outside parentheses."""
    parts, depth, start = [], 0, 0
    for index, char in enumerate(text):
        depth += {"(": 1, ")": -1}.get(char, 0)
        if depth == 0 and (char == ";" or text.startswith(" / ", index)):
            parts.append(text[start:index])
            start = index + (1 if char == ";" else 3)
    return [*parts, text[start:]]


def _english_word(word: str) -> str:
    """An English word as matched: any apostrophe for `'` or `’`."""
    return "".join(APOSTROPHES if char in "'’" else re.escape(char) for char in word)


def _alternatives(text: str) -> list[str]:
    """`en` or `uk` split into the forms it lists: at `;` and ` / `; a parenthesis dropped, except one holding `;`
    (more alternatives: «Plane of Shadow (Shadow Realm; …)») or a whole form («(Lawful)»), a plural or singular
    note kept as a form («(мн. очки кі)»); a dash note («— in Ideal tables») dropped."""
    found: list[str] = []
    for raw in _split(re.sub(r"\s—\s.*$", "", text)):
        part = raw.strip()
        whole = re.fullmatch(r"\((.*)\)", part)
        if whole:
            part = whole.group(1)
        for inner in re.findall(r"\(([^()]*)\)", part):
            note = re.match(r"(?:мн\.|одн\.)\s*(.+)", inner)
            if note:
                found.append(note.group(1).strip(" «»"))
        nested = re.search(r"\(([^()]*;[^()]*)\)", part)
        form = re.sub(r"\s+", " ", re.sub(r"\([^()]*\)", " ", part)).strip(" .,")
        if form:
            found.append(form)
        if nested:
            found += [one.strip() for one in nested.group(1).split(";") if one.strip()]
    return found


def english_pattern(en: str, any_case: bool = False) -> re.Pattern[str]:
    """The English term (any of its alternatives) as whole words, an English plural or possessive allowed. A
    capitalised word only capitalised (`Small`, `Insight`: the size and the skill, not small and insight), unless
    `any_case` (equipment and spell names, which the texts write in lower case); any other word in any case."""

    def word_pattern(word: str) -> str:
        pattern = _english_word(word)
        if word.endswith("y"):
            pattern = pattern[:-1] + "(?:y|ie)"  # monstrosity, monstrosities
        return pattern if word[:1].isupper() and not any_case else f"(?i:{pattern})"

    alternatives = [r"[\s-]+".join(word_pattern(word) for word in words) for words in _english_words(en)]
    body = "|".join(alternatives) or r"(?!)"
    return re.compile(rf"(?<!\w)(?:{body})(?:e?s|{APOSTROPHES}s|s{APOSTROPHES})?(?!\w)")


def _english_words(en: str) -> list[list[str]]:
    """The words of each English alternative, as `english_pattern` matches them (`<placeholders>` and `…` out)."""
    found = []
    for one in _alternatives(en):
        words = re.findall(r"\w+(?:['’]\w+)*", re.sub(r"<[^>]*>|…", " ", one))
        if words:
            found.append(words)
    return found


def english_prefilter(en: str) -> list[str]:
    """Lowercase text one of which any English text `english_pattern(en)` matches holds: each alternative's first
    word up to its first apostrophe, a final `y` dropped (`monstrosit` is in «monstrosities»). Cheaper than the
    pattern, never stricter."""
    found = []
    for words in _english_words(en):
        first = re.split(r"['’]", words[0].lower())[0]
        found.append(first[:-1] if first.endswith("y") else first)
    return found


# --- the table and the batches ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Term:
    #: What the report names it by (`creature_types.fiend`, `spells: deepm_slither`, `dnd_spells: Grease`).
    key: str
    #: The heading (`fiend`, `Slither (закляття)`).
    title: str
    en: str
    uk: str
    variants: tuple[str, ...]
    context: str
    section: str
    group: str = ""


def load_terms(path: Path = TERMS, section: str | None = None) -> list[Term]:
    """The table's entries in its order (`terms`, `spells`, `dnd_spells`), or one section's."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    terms = []
    for name in SECTIONS if section is None else (section,):
        for entry in data.get(name) or []:
            if name == "terms":
                key, title = entry["id"], entry["en"]
            elif name == "spells":
                key, title = f"spells: {entry['source_key']}", f"{entry['en']} (закляття)"
            else:
                key, title = f"dnd_spells: {entry['en']}", f"{entry['en']} (закляття)"
            variants = tuple(str(variant) for variant in entry.get("variants") or [])
            context, group = entry.get("context") or "", entry.get("group") or ""
            terms.append(Term(key, title, str(entry["en"]), str(entry["uk"]), variants, context, name, group))
    return terms


@dataclass(frozen=True)
class Record:
    source_key: str
    english: tuple[str, ...]
    ukrainian: tuple[str, ...]


@dataclass(frozen=True)
class Batch:
    #: `spell/deepm-001`.
    label: str
    records: tuple[Record, ...]


def read_batches(content: Path = OUT_DIR) -> list[Batch]:
    """Every translated batch `<kind>/<document>-NNN.uk.json` with its English, record by record (`source_key`),
    each record's texts as the checker reads them."""
    batches = []
    for path in sorted(content.glob("*/*.uk.json"), key=lambda one: one.relative_to(content).as_posix()):
        en_path = english_path(path)
        if en_path is None or not en_path.exists():
            continue
        english = {
            record["source_key"]: record for record in json.loads(en_path.read_text(encoding="utf-8"))["records"]
        }
        records = []
        for uk in json.loads(path.read_text(encoding="utf-8"))["records"]:
            en = english.get(uk.get("source_key"))
            if en is None:
                continue
            texts = record_texts(en, uk)
            records.append(
                Record(
                    en["source_key"],
                    tuple(text for _, text, _ in texts if isinstance(text, str)),
                    tuple(text for _, _, text in texts if isinstance(text, str)),
                )
            )
        label = f"{path.parent.name}/{path.name[: -len('.uk.json')]}"
        batches.append(Batch(label, tuple(records)))
    return batches


# --- counting -------------------------------------------------------------------------------------------------------


@dataclass
class VariantCount:
    lemma: str
    forms: Counter[str] = field(default_factory=Counter)
    batches: Counter[str] = field(default_factory=Counter)

    @property
    def total(self) -> int:
        return sum(self.forms.values())


@dataclass
class TermCount:
    term: Term
    records: int = 0
    canon: int = 0
    #: Variant matches inside a phrase the context allows.
    left: int = 0
    variants: list[VariantCount] = field(default_factory=list)

    @property
    def replace(self) -> int:
        return sum(variant.total for variant in self.variants)


def _closeness(written: str, lemma: str) -> int:
    """How far the written words agree with the lemma's, letter by letter from the start."""
    score = 0
    for one, other in zip(
        re.findall(r"\w+", written.lower()), re.findall(r"\w+", _clean(lemma).lower()), strict=False
    ):
        for left, right in zip(one, other, strict=False):
            if left != right:
                break
            score += 1
    return score


def _allowed_phrases(term: Term, variants: list[re.Pattern[str]]) -> list[re.Pattern[str]]:
    """The phrases the term's context quotes as right: a quote holding a variant, more than the variant alone, not
    followed by `→`."""
    allowed = []
    for quote, arrow in QUOTE.findall(term.context):
        if arrow:
            continue
        for pattern in variants:
            found = pattern.search(quote)
            if found and found.group(0).strip() != quote.strip():
                allowed.append(term_pattern(quote))
                break
    return allowed


class _Matcher:
    def __init__(self, term: Term) -> None:
        self.term = term
        self.english = english_pattern(term.en, any_case=term.section != "terms" or term.group in ANY_CASE_GROUPS)
        self.english_words = english_prefilter(term.en)
        #: (lemma, its pattern, index: -1 the canon, else the variant's).
        self.lemmas = [(lemma, term_pattern(lemma), -1) for lemma in _alternatives(term.uk) if _clean(lemma)]
        self.lemmas += [(variant, term_pattern(variant), index) for index, variant in enumerate(term.variants)]
        self.allowed = _allowed_phrases(term, [pattern for _, pattern, index in self.lemmas if index >= 0])

    def counts_for(self, record: Record) -> bool:
        english = "\n".join(record.english)
        lower = english.lower()
        return any(word in lower for word in self.english_words) and bool(self.english.search(english))

    def hits(self, text: str) -> list[tuple[int, int, int]]:
        """`(start, end, index)` of every canon (-1) and variant match, overlaps settled."""
        best: dict[tuple[int, int], tuple[tuple[int, int], int]] = {}
        for order, (lemma, pattern, index) in enumerate(self.lemmas):
            for found in pattern.finditer(text):
                rank = (_closeness(found.group(0), lemma), -order)
                if found.span() not in best or rank > best[found.span()][0]:
                    best[found.span()] = (rank, index)
        taken: list[tuple[int, int, int]] = []
        for (start, end), (_, index) in sorted(best.items(), key=lambda item: (item[0][0] - item[0][1], item[0][0])):
            if all(end <= other_start or other_end <= start for other_start, other_end, _ in taken):
                taken.append((start, end, index))
        return sorted(taken)

    def allowed_at(self, text: str, start: int, end: int) -> bool:
        return any(
            phrase.start() <= start and end <= phrase.end()
            for pattern in self.allowed
            for phrase in pattern.finditer(text)
        )


def count_terms(terms: list[Term], batches: list[Batch]) -> list[TermCount]:
    """Every term's counts over the batches, in the table's order."""
    found = []
    for term in terms:
        matcher = _Matcher(term)
        counted = TermCount(term, variants=[VariantCount(variant) for variant in term.variants])
        for batch in batches:
            for record in batch.records:
                if not matcher.counts_for(record):
                    continue
                counted.records += 1
                for text in record.ukrainian:
                    for start, end, index in matcher.hits(text):
                        if index < 0:
                            counted.canon += 1
                        elif matcher.allowed_at(text, start, end):
                            counted.left += 1
                        else:
                            written = re.sub(r"\s+", " ", text[start:end]).lower()
                            counted.variants[index].forms[written] += 1
                            counted.variants[index].batches[batch.label] += 1
        found.append(counted)
    return found


# --- the report -----------------------------------------------------------------------------------------------------

HEADER = """# Терміни: де пакети розходяться з translation/terms-homebrew.yml

Згенеровано `uv run python -m tools.open5e.terms_report` з пакетів `content/open5e/*/*.uk.json` і їхніх `*.en.json`.
Для кожного терміна — написання, які треба замінити, скільки разів вони трапляються і в яких пакетах. Рахуються лише
записи, чий англійський текст містить термін; форма — як у тексті (будь-який відмінок). «Канон» — скільки разів у тих
самих записах уже стоїть канонічне написання. Варіант усередині фрази, яку `context` терміна називає правильною,
не рахується до заміни («лишено за context»). Розділи після «Без розбіжностей» написано вручну
(`translation/terms-report-notes.md`) і описують стан на час написання; лічильники вище — поточні."""


def _sorted(counts: list[TermCount]) -> list[TermCount]:
    order = {id(counted): position for position, counted in enumerate(counts)}
    return sorted((one for one in counts if one.replace), key=lambda one: (-one.replace, order[id(one)]))


def _forms(variant: VariantCount) -> str:
    return ", ".join(
        f"«{form}» {n}" for form, n in sorted(variant.forms.items(), key=lambda item: (-item[1], item[0]))
    )


def render(counts: list[TermCount], notes: str) -> str:
    """The report: header, the top table, a section per term with a difference, the terms without one, the notes."""
    differing = _sorted(counts)
    lines = [
        HEADER,
        "",
        "## Найбільші розбіжності",
        "",
    ]
    if differing:
        lines += ["| # | Термін | Канон | Замінити (разів) |", "|---:|---|---|---|"]
    else:
        lines.append("Розбіжностей немає: кожен термін стоїть у каноні.")
    for number, counted in enumerate(differing, 1):
        variants = ", ".join(f"«{one.lemma}» {one.total}" for one in counted.variants if one.total)
        lines.append(f"| {number} | {counted.term.title} | «{counted.term.uk}» | {variants} |")
    lines.append("")
    if differing:
        lines += ["## За термінами", ""]
    for counted in differing:
        term = counted.term
        left = f"; лишено за context: {counted.left}×" if counted.left else ""
        lines += [
            f"### {term.title} → «{term.uk}» (`{term.key}`)",
            "",
            f"Записів із терміном: {counted.records}; канон уже стоїть: {counted.canon}×; "
            f"замінити: {counted.replace}×{left}.",
            "",
        ]
        for variant in counted.variants:
            if variant.total:
                batches = ", ".join(f"`{label}` {n}" for label, n in sorted(variant.batches.items()))
                lines += [f"- «{variant.lemma}» — {variant.total}× ({_forms(variant)})", f"  - {batches}"]
        lines.append("")
    same = [one for one in counts if one.term.section == "terms" and not one.replace]
    lines += [
        "## Без розбіжностей",
        "",
        "Терміни таблиці, що в пакетах уже пишуться канонічно (або не трапляються):",
        "",
        ", ".join(f"{one.term.en} — «{one.term.uk}»" for one in same) + ".",
        "",
    ]
    kept = [one for one in counts if one.left and not one.replace]
    if kept:
        lines += [
            "Варіант лишено за context (слово в іншому значенні): "
            + ", ".join(f"{one.term.title} — {one.left}×" for one in kept)
            + ".",
            "",
        ]
    for section, what in (("spells", "Закляття пакетів"), ("dnd_spells", "Закляття dnd-sheet")):
        of = [one for one in counts if one.term.section == section]
        if of:
            clean = sum(1 for one in of if not one.replace)
            lines += [f"{what} (`{section}`) без розбіжностей: {clean} із {len(of)}.", ""]
    return "\n".join(lines) + "\n" + notes


# --- referenced -----------------------------------------------------------------------------------------------------

SRD_NAME = {dnd: srd for srd, dnd in SRD_SPELL_NAMES.items()}


#: Where a list of spell names starts: after «cast(s, ing) (the)» (not «is cast»), after «spells …:» (the colon), after
#: «spells like». It runs to its clause's end (`CLAUSE_END`): «cast cure wounds, lesser restoration, or protection
#: from poison on one creature», «the following spells: daylight, bless, …».
LIST_START = re.compile(
    r"(?<!\bis\s)(?<!\bbe\s)(?<!\bwas\s)(?<!\bare\s)(?<!\bbeen\s)\bcast(?:s|ing)?\s+(?:the\s+)?"
    r"|\b(?:spells?|cantrips?)\b[^.;:\n]*:\s*"
    r"|\bspells?\s+like\s+",
    re.IGNORECASE,
)
#: A weaker start, for a name of two words or more only: «such as invisibility or major image», «enchanted with
#: continual flame» (but «such as rain or darkness» is no spell).
NAMED_LIST_START = re.compile(r"\b(?:such\s+as|enchanted\s+with)\s+", re.IGNORECASE)
CLAUSE_END = re.compile(r"[.;:\n]")
#: What stands before a list's item that is not its first: «, », « or », «, and ».
ITEM_BEFORE = re.compile(r"(?:,|\s(?:or|and))\s+$", re.IGNORECASE)
#: What ends a list's item (a one-word name, `light`, counts in a list only as a whole item): a star, a parenthesis
#: («(2 charges)»), then a comma, «or»/«and» or the clause's end.
ITEM_AFTER = re.compile(r"\*?(?:\s*\([^)]*\))?(?:\s*(?:[,.;:\n]|$)|\s+(?:or|and)\b)", re.IGNORECASE)
#: A sentence's start, where a name of two words or more counts in sentence case («Remove curse functions …») when a
#: verb follows (`SENTENCE_VERB`; «Magic weapon or not» is no mention).
SENTENCE_START = r"(?:^|(?<=[.!?]\s)|(?<=\n)|(?<=\|\s)|(?<=\*\*))"
SENTENCE_VERB = (
    r"(?:may|might|can|cannot|could|will|would|does|is|has|ends|functions|works|removes|cast|and\s+comparable)"
)
#: The end of «A, B, or similar magic» («removed by dispel magic, greater restoration, or more powerful magic»).
SIMILAR_MAGIC = r"\s+or\s+(?:similar|comparable|more\s+powerful|other)\s+magic\b"
#: Words that make «A or <word> spell» a generic spell, not a second name («the magic weapon or any spell», «a
#: divination or transmutation spell»: the schools).
NOT_A_NAME = (
    r"(?:any|another|other|this|that|its|your|their|a|an|the"
    r"|abjuration|conjuration|divination|enchantment|evocation|illusion|necromancy|transmutation)\b"
)
#: What stands before the first name of «A or B spell» or «A, B, or similar magic»: the text's start, a comma, an
#: article, a preposition, «or», «and» («by means of a true resurrection or wish spell»; not «true» before
#: «resurrection»).
COORDINATION_BEFORE = (
    "(?:^|"
    + "|".join(rf"(?<=\b{word}\s)" for word in ("a", "an", "the", "by", "of", "with", "until", "or", "and", "like"))
    + r"|(?<=,\s))"
)
NAME_WORD = r"[\w’'/-]+"


def _names(name: str) -> list[str]:
    """The dnd spell's English name and its SRD name (`common.SRD_SPELL_NAMES`), if it has one."""
    plain = name.replace("’", "'")
    return [name] + ([SRD_NAME[plain]] if plain in SRD_NAME else [])


def _words(name: str, case: Callable[[int, str], str] = lambda _, word: word) -> str:
    return r"\s+".join(_english_word(case(index, word)) for index, word in enumerate(name.split()))


@dataclass(frozen=True)
class _Mention:
    """How a dnd spell's name is found in an English text (see the module's doc)."""

    #: The name anywhere, in any case (an underscore is no letter: `_mass heal_`).
    anywhere: re.Pattern[str]
    #: Where it reads as the spell by itself: italics, a link, before «spell», «(N» or «(DC», after «cast» or
    #: «successful», «A or B spell», «A or similar magic».
    spoken: re.Pattern[str]
    #: Title case and sentence case at a sentence's start before a verb (a name of two words or more), else `None`.
    title: re.Pattern[str] | None
    one_word: bool
    #: What a text holds (lowercase, `'` for `’`, one space) when the name is in it.
    needles: tuple[str, ...]

    @classmethod
    def of(cls, name: str) -> "_Mention":
        names = _names(name)
        spell = "(?:" + "|".join(_words(one) for one in names) + ")"
        anywhere = re.compile(rf"(?<![^\W_]){spell}(?![^\W_])", re.IGNORECASE)
        listed = rf"(?:,\s+{NAME_WORD}(?:\s+{NAME_WORD}){{0,3}})*,?"
        spoken = re.compile(
            rf"[*_]{spell}[*_]"
            rf"|\[{spell}\]\("
            rf"|(?<!\w){spell}\*?(?=\s+(?:spells?|cantrips?)\b|\s+\((?:\d|DC\b))"
            rf"|(?<=\bsuccessful\s){spell}(?!\w)"
            rf"|(?<=\bcast\s){spell}(?!\w)|(?<=\bcasts\s){spell}(?!\w)|(?<=\bcasting\s){spell}(?!\w)"
            rf"|(?<=\bcast\sthe\s){spell}(?!\w)|(?<=\bcasts\sthe\s){spell}(?!\w)"
            rf"|{COORDINATION_BEFORE}{spell}(?={listed}\s+(?:or|and)\s+(?:an?\s+|the\s+)?(?!{NOT_A_NAME})"
            rf"{NAME_WORD}(?:\s+{NAME_WORD}){{0,3}}?\s+(?:spells?|cantrips?)\b)"
            rf"|{COORDINATION_BEFORE}{spell}(?={listed}{SIMILAR_MAGIC})",
            re.IGNORECASE,
        )
        one_word = len(re.findall(r"\w+", name)) == 1
        title = None
        if not one_word:
            sentence = "|".join(_words(one, lambda index, word: word if index == 0 else word.lower()) for one in names)
            title = re.compile(
                rf"(?<![^\W_])(?:{spell})(?![^\W_])"
                rf"|{SENTENCE_START}(?:{sentence})(?=\s+{SENTENCE_VERB}\b)"
            )
        needles = tuple(dict.fromkeys(_needle(one) for one in names))
        return cls(anywhere, spoken, title, one_word, needles)

    def count(self, text: str, plain: str, lists: list[tuple[tuple[int, int], bool]]) -> int:
        """How many times `text` (`plain`: `_needle` of it; `lists`: its `spell_lists`) mentions the spell."""
        if not any(needle in plain for needle in self.needles):
            return 0
        spans = [span for span, named in lists if not (named and self.one_word)]
        spoken = [found.span() for found in self.spoken.finditer(text)]
        titled = set()
        for found in self.title.finditer(text) if self.title else ():
            if not _inside_a_name(text, *found.span()):
                titled.add(found.span())
        found = 0
        for written in self.anywhere.finditer(text):
            start, end = written.span()
            if (
                any(left < end and start < right for left, right in spoken)
                or (start, end) in titled
                or self._listed(text, start, end, spans)
            ):
                found += 1
        return found

    def _listed(self, text: str, start: int, end: int, lists: list[tuple[int, int]]) -> bool:
        """The name is a whole item of a list of spells (a name of two words or more: it starts one)."""
        for first, last in lists:
            if first <= start and end <= last:
                before = text[first:start]
                if (not before or ITEM_BEFORE.search(before)) and (not self.one_word or ITEM_AFTER.match(text, end)):
                    return True
        return False


#: A capitalised word right before or after a title-case name, on its line: the name is part of a longer one
#: («Conjure Fey Hound», «Mass Faerie Fire», «Red Dragon’s Breath»).
CAPITAL_BEFORE = re.compile(r"[A-Z][\w’'-]*[ \t]+$")
CAPITAL_AFTER = re.compile(r"[ \t]+[A-Z]")


def _inside_a_name(text: str, start: int, end: int) -> bool:
    return bool(CAPITAL_BEFORE.search(text, max(0, start - 40), start) or CAPITAL_AFTER.match(text, end))


def _needle(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("’", "'"))


def spell_lists(text: str) -> list[tuple[tuple[int, int], bool]]:
    """The spans of `text` that list spells (`LIST_START` or `NAMED_LIST_START` to `CLAUSE_END`), each with whether
    it lists names of two words or more only (`NAMED_LIST_START`)."""
    found = []
    for pattern, named in ((LIST_START, False), (NAMED_LIST_START, True)):
        for start in pattern.finditer(text):
            end = CLAUSE_END.search(text, start.end())
            found.append(((start.end(), end.start() if end else len(text)), named))
    return sorted(found)


def referenced_counts(spells: list[Term] | list[str], batches: list[Batch]) -> dict[str, int]:
    """How many times the English texts mention each dnd spell (by its English name)."""
    names = [one.en if isinstance(one, Term) else one for one in spells]
    texts = ["\n".join(record.english) for batch in batches for record in batch.records]
    read = [(text, _needle(text), spell_lists(text)) for text in texts]
    found = {}
    for name in names:
        mention = _Mention.of(name)
        found[name] = sum(mention.count(text, plain, lists) for text, plain, lists in read)
    return found


def refresh_referenced(text: str, counts: dict[str, int]) -> str:
    """The table with each `dnd_spells` entry's `referenced:` line set to its count, every other byte kept. An
    entry without that line is an error (it is not added: the line's place in the entry would be a guess)."""
    entries = yaml.safe_load(text).get("dnd_spells") or []
    lines = text.splitlines(keepends=True)
    start = next(index for index, line in enumerate(lines) if line.rstrip("\r\n") == "dnd_spells:")
    entry, seen = -1, set()
    for index in range(start + 1, len(lines)):
        line = lines[index]
        if line.startswith("- "):
            entry += 1
        elif re.match(r"[^\s#]", line):
            break
        found = re.match(r"(\s+referenced: )(\d+)(\s*)$", line) if not line.startswith("- ") else None
        if found and entry >= 0:
            seen.add(entry)
            name = entries[entry]["en"]
            if name in counts:
                lines[index] = f"{found.group(1)}{counts[name]}{found.group(3)}"
    if entry + 1 != len(entries):
        raise ValueError(f"dnd_spells: read {entry + 1} entries by line, YAML has {len(entries)}")
    without = [str(one["en"]) for index, one in enumerate(entries) if index not in seen]
    if without:
        raise ValueError(f"dnd_spells: no «referenced:» line in {', '.join(without)}")
    return "".join(lines)


def _dnd_spell_names(path: Path) -> list[str]:
    if not path.exists():
        return []
    rows = json.loads(path.read_text(encoding="utf-8"))
    return [row["en"] for row in (rows["items"] if isinstance(rows, dict) else rows)]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.open5e.terms_report", description=__doc__.split("\n")[0])
    parser.add_argument("--terms", type=Path, default=TERMS, help="the term table (translation/terms-homebrew.yml)")
    parser.add_argument("--notes", type=Path, default=NOTES, help="the hand-written notes appended to the report")
    parser.add_argument("--content", type=Path, default=OUT_DIR, help="the batches (content/open5e)")
    parser.add_argument("--out", type=Path, default=REPORT, help="the report (content/open5e/terms-report.md)")
    parser.add_argument("--dnd-spells", type=Path, default=DND_SPELLS, help="dnd-sheet's spell names")
    parser.add_argument(
        "--referenced", action="store_true", help="refresh dnd_spells[*].referenced in the table instead"
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    batches = read_batches(args.content)
    if args.referenced:
        spells = load_terms(args.terms, section="dnd_spells")
        counts = referenced_counts(spells, batches)
        text = args.terms.read_bytes().decode("utf-8")
        old = {entry["en"]: entry.get("referenced") for entry in yaml.safe_load(text).get("dnd_spells") or []}
        refreshed = refresh_referenced(text, counts)
        if refreshed != text:
            args.terms.write_bytes(refreshed.encode("utf-8"))
        changed = [f"{name}: {old[name]} → {n}" for name, n in counts.items() if old.get(name) != n]
        sys.stdout.write("".join(f"{line}\n" for line in changed) or "referenced: без змін\n")
        known = {spell.en.replace("’", "'") for spell in spells}
        missing = [name for name in _dnd_spell_names(args.dnd_spells) if name.replace("’", "'") not in known]
        for name, n in referenced_counts(missing, batches).items():
            if n:
                sys.stdout.write(f"немає в dnd_spells: {name} ({n})\n")
        return 0
    report = render(count_terms(load_terms(args.terms), batches), args.notes.read_text(encoding="utf-8"))
    with args.out.open("w", encoding="utf-8", newline="") as out:
        out.write(report)
    sys.stdout.write(f"{args.out}: термінів із розбіжностями {report.count(chr(10) + '### ')}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
