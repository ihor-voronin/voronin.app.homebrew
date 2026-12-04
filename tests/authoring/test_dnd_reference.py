import json
from pathlib import Path

import pytest

from homebrew.authoring.domain import dnd_reference
from homebrew.authoring.domain.dnd_reference import (
    CLASH_CATEGORIES,
    dnd_clash_names,
    dnd_class,
    dnd_names,
    dnd_shown_names,
    dnd_species,
    dnd_spell,
    dnd_spells,
    normalise_name,
)


def test_species_record():
    halfling = dnd_species("halfling")
    assert halfling is not None
    assert halfling["speed"] == 25
    assert halfling["size"] == ["small"]
    assert dnd_species("no-such-species") is None


def test_normalise_name():
    assert normalise_name("Посох  Павука") == normalise_name("посох павука")
    assert normalise_name("В’язень") == normalise_name("Вʼязень")
    assert normalise_name("a`b‘c") == "a'b'c"


def test_spells_and_classes():
    assert dnd_spell("Bless")
    assert not dnd_spell("Not A Spell")
    assert "Bless" in {en for _, en in dnd_spells()}
    assert dnd_class("cleric")
    assert not dnd_class("marshal")


def test_shown_names():
    species = dnd_shown_names("species")
    assert normalise_name("Напіврослик") in species  # shown in Ukrainian, not as "Halfling"
    assert normalise_name("Halfling") not in species
    assert dnd_shown_names("subclass")
    with pytest.raises(ValueError):
        dnd_shown_names("feat")


def test_english_names_of_species_and_subclasses():
    assert "Halfling" in {en for _, en in dnd_names("species")}
    assert "Tempest Domain" in {en for _, en in dnd_names("subclass")}
    with pytest.raises(ValueError):
        dnd_names("spell")


def test_ukrainian_names_come_from_translations():
    assert normalise_name("Мінотавр") in dnd_shown_names("species")
    assert ("Благословення", "Bless") in dnd_spells()
    assert normalise_name("Аберантний розум") in dnd_shown_names("subclass")


def test_subclass_names_come_from_the_subclass_layer():
    names = {en: uk for uk, en in dnd_reference._reference()["names"]["subclass"]}
    assert names["Arcane Trickster"] == "Містичний шахрай"
    assert all(uk is not None for uk in names.values())


def test_the_pin_names_its_dnd_commit():
    assert dnd_reference._reference()["dnd_sheet_commit"] == "f767edbc9f2a0b71a158cdd27803521d4ef2bafd"


def test_the_mappers_names_are_pinned_at_the_same_commit():
    path = Path(__file__).parents[2] / "tools" / "open5e" / "dnd_names" / "names.json"
    names = json.loads(path.read_text(encoding="utf-8"))

    assert names["dnd_sheet_commit"] == "f767edbc9f2a0b71a158cdd27803521d4ef2bafd"


def test_background_names_come_from_the_background_layer():
    """dnd's backgrounds: the compendium's and the origin mechanics' (the wizard's), Ukrainian by the sha1 of the
    English name (`content/translations/backgrounds/names.json`)."""
    names = {en: uk for uk, en in dnd_reference._reference()["names"]["background"]}
    assert names["Acolyte"] == "Послушник"
    assert names["Gambler"] == "Картяр"  # in the origin mechanics only
    assert "background" in CLASH_CATEGORIES
    assert dnd_clash_names("background")[normalise_name("Послушник")] == frozenset({"acolyte"})
