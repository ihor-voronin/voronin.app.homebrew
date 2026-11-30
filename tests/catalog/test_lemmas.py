"""Ukrainian lemmas in the app (pymorphy3 with the Ukrainian dictionary): what the catalog's search is built on."""

import pytest

from homebrew.catalog.infrastructure.lemmas import lemmas, normalize


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("іскри", ["іскра"]),
        ("іскрою", ["іскра"]),
        ("вогняною", ["вогняний"]),
        ("Вогняною іскрою", ["вогняний", "іскра"]),
        ("в’язнями", ["в'язень"]),
        ("вʼязнями", ["в'язень"]),
        ("в'язнями", ["в'язень"]),
        ("В’ЯЗНЯМИ", ["в'язень"]),
    ],
)
def test_word_forms_become_their_lemma(text: str, expected: list[str]) -> None:
    assert lemmas(text) == expected


def test_latin_words_are_kept_lowercased() -> None:
    assert lemmas("Fire Bolt") == ["fire", "bolt"]


def test_punctuation_and_wildcards_are_not_words() -> None:
    assert lemmas("Плащ — тіней!") == ["плащ", "тінь"]
    assert lemmas("% _ \\ '") == []
    assert lemmas("") == []


def test_normalize_lowercases_and_unifies_apostrophes() -> None:
    assert normalize("Крижаний ВʼЯзень") == "крижаний в'язень"
    assert normalize("В’язень") == "в'язень"
    assert normalize("  plain  ") == "  plain  "
