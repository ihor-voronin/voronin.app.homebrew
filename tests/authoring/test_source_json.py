"""`source_json`: the credit as the APIs give it, with the short book label for dnd's chip."""

from dataclasses import replace

import pytest

from homebrew.authoring.domain.entry import DOCUMENT_SHORT, EntrySource, source_json

SOURCE = EntrySource(
    source_key="species/toh/alseid",
    document_key="toh",
    document_title="Tome of Heroes",
    publisher="Kobold Press",
    authors="Kobold Press",
    game_system="5e-2014",
    license="OGL-1.0a",
    url="https://open5e.com/species/toh_alseid",
)


def test_source_json_has_the_short_label() -> None:
    assert source_json(SOURCE)["document_short"] == "Tome of Heroes"
    assert source_json(replace(SOURCE, document_key="a5e-ag"))["document_short"] == "A5E · Adventurer's Guide"
    unknown = replace(SOURCE, document_key="xyz", document_title="Some Other Book")
    assert source_json(unknown)["document_short"] == "Some Other Book"


def test_source_json_key_order() -> None:
    assert list(source_json(SOURCE)) == [
        "document_key",
        "document_title",
        "document_short",
        "publisher",
        "authors",
        "game_system",
        "license",
        "url",
    ]


@pytest.mark.parametrize(
    ("key", "label"),
    [
        ("toh", "Tome of Heroes"),
        ("tdcs", "Tal'dorei"),
        ("vom", "Vault of Magic"),
        ("deepm", "Deep Magic"),
        ("a5e-ag", "A5E · Adventurer's Guide"),
        ("a5e-ddg", "A5E · Dungeon Delver's Guide"),
        ("a5e-gpg", "A5E · Gate Pass Gazette"),
        ("spells-that-dont-suck", "Spells That Don't Suck"),
        ("open5e", "Open5e"),
        # the Kobold wave's books and A5E's magic items (2026-12-04)
        ("deepmx", "Deep Magic Extended"),
        ("wz", "Warlock"),
        ("kp", "Kobold Press"),
        ("a5e-tt", "A5E · Trials & Treasures"),
    ],
)
def test_the_known_labels(key: str, label: str) -> None:
    assert DOCUMENT_SHORT[key] == label
