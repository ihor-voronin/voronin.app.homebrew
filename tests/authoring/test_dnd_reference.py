import pytest

from homebrew.authoring.domain import dnd_reference
from homebrew.authoring.domain.dnd_reference import (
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
