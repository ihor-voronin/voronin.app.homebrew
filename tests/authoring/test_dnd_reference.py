from homebrew.authoring.domain.dnd_reference import (
    dnd_class,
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
    assert ("Bless" in {en for _, en in dnd_spells()})
    assert dnd_class("cleric")
    assert not dnd_class("marshal")


def test_shown_names():
    species = dnd_shown_names("species")
    assert normalise_name("Halfling") in species or normalise_name("Напіврослик") in species
    assert dnd_shown_names("subclass")
    try:
        dnd_shown_names("feat")
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")


def test_ukrainian_names_come_from_translations():
    assert normalise_name("Мінотавр") in dnd_shown_names("species")
    assert ("Благословення", "Bless") in dnd_spells()
    assert normalise_name('Аберантний розум') in dnd_shown_names("subclass")

