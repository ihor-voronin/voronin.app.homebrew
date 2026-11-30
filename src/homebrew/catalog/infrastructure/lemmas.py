"""Ukrainian lemmas in the app: every word of a name or a query becomes its dictionary form («іскрою» → «іскра»), so
the catalog's `simple` tsvector matches word forms without a dictionary on the database server (owner's choice).

One `pymorphy3.MorphAnalyzer(lang="uk")` per process (~25 MB, ~0.1-0.2 s to load), created by `load()` at startup and
shared by every thread: parsing only reads its dictionaries. A Latin word is kept as it is (lowercased).
"""

import re
import threading
import unicodedata

import pymorphy3

#: `ʼ` (U+02BC, the Ukrainian apostrophe) and `’` become ASCII `'`, the spelling the Ukrainian dictionary uses.
_APOSTROPHES = str.maketrans({"ʼ": "'", "’": "'"})
#: A word: letters or digits, with apostrophes only inside it («в'язень»). Punctuation, `%`, `_`, `\` split words.
_WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)*")
_CYRILLIC = re.compile(r"[Ѐ-ӿ]")

_analyzer: pymorphy3.MorphAnalyzer | None = None
_loading = threading.Lock()


def normalize(text: str) -> str:
    """Composed (NFC: a decomposed «й»/«ї» is one letter again), apostrophes unified, lowercased: how names are stored
    for trigram search and how queries are compared."""
    return unicodedata.normalize("NFC", text).translate(_APOSTROPHES).lower()


def load() -> pymorphy3.MorphAnalyzer:
    """The process's analyzer, created on the first call (`homebrew.main` calls it at startup)."""
    global _analyzer  # noqa: PLW0603 - one analyzer per process, by design
    if _analyzer is None:
        with _loading:
            if _analyzer is None:
                _analyzer = pymorphy3.MorphAnalyzer(lang="uk")
    return _analyzer


def lemmas(text: str) -> list[str]:
    """The lemma of every word of `text`, in order: the first parse's normal form for a Cyrillic word, the word
    itself (lowercased) otherwise."""
    words = _WORD.findall(normalize(text))
    if not words:
        return []
    analyzer = load()
    return [_lemma(analyzer, word) if _CYRILLIC.search(word) else word for word in words]


def _lemma(analyzer: pymorphy3.MorphAnalyzer, word: str) -> str:
    parses = analyzer.parse(word)
    return normalize(parses[0].normal_form) if parses else word
