"""The effect facets of a catalog row (`effect_facets`): from dnd's effects fixture through authoring's
`record_effects`, as the catalog's source makes them."""

import hashlib
import json

import pytest

from homebrew.authoring.domain.effects import effects_slice, record_effects
from homebrew.authoring.infrastructure.json_contract import repo_contract_dir
from homebrew.catalog.domain.catalog import READ_REVISION, CatalogQuery
from homebrew.catalog.domain.effect_facets import (
    ABILITIES,
    CHIP_KEYS,
    COMMON_FILTERS,
    EFFECT_KINDS,
    FILTERS,
    GRANT_TYPES,
    MAX_CHIPS,
    READ_KEYS,
    SKILLS,
    effect_facets,
    spell_key,
)
from homebrew.catalog.infrastructure.memory import contains

LIBRARY = repo_contract_dir() / "fixtures" / "homebrew" / "effects-library.json"


def records() -> dict[str, dict]:
    entries = json.loads(LIBRARY.read_text(encoding="utf-8"))["entries"]
    return {entry["compendium"]["name_en"]: entry["compendium"] for entry in entries}


def facets_of(compendium: dict, item_type: object = None, mechanics: dict | None = None) -> dict:
    """As the catalog's source makes them: from the record's slice (with its mechanics record's, when given)."""
    record = effects_slice(compendium, mechanics)
    data = compendium.get("data", {})
    return effect_facets(
        compendium["category"],
        item_type or data.get("item_type"),
        record["data"],
        record_effects(record),
        record.get("mechanics"),
    )


def test_an_item_with_charges_and_spells() -> None:
    facets = facets_of(records()["Wand of Copper Sparks"])

    assert facets["coverage"] == "full"
    assert facets["effects"] == ["action", "spell"]
    assert facets["spells"] == ["lightning bolt", "thunderwave"]
    assert facets["tags"] == ["charges", "spells"]
    assert (facets["attunement"], facets["charges"], facets["base"]) == (True, True, "other")
    assert "magic_bonus" not in facets
    gives = facets["gives"]
    assert gives["charges"] == {"max": 7, "on": "dawn"}
    assert gives["more"] == 0
    assert [chip["type"] for chip in gives["grants"]] == ["spell", "spell", "action"]
    assert gives["grants"][0] == {"type": "spell", "spell": {"name_en": "Lightning Bolt"}}
    assert set(gives["grants"][2]) <= set(CHIP_KEYS)  # the action's text, damage and range stay on the card
    assert "text" not in gives["grants"][2]


def test_armour_with_a_base_and_a_bonus_is_protection() -> None:
    facets = facets_of(records()["Dawnforged Plate"])

    assert (facets["base"], facets["base_key"], facets["magic_bonus"]) == ("armor", "plate", 1)
    assert (facets["attunement"], facets["charges"]) == (False, False)
    assert facets["tags"] == ["protection"]
    assert facets["effects"] == ["defense"]


def test_a_partial_block_and_a_feature_category() -> None:
    by_name = records()

    cloak = facets_of(by_name["Rivermist Cloak"])
    watch = facets_of(by_name["Silent Watch"])

    assert cloak["coverage"] == "partial"
    assert [chip["type"] for chip in cloak["gives"]["grants"]] == ["bonus"]  # a note is never a chip
    assert watch["coverage"] == "partial"  # its second feature has text and no block (owner's ruling)
    assert watch["effects"] == ["proficiency", "sense"]
    assert watch["tags"] == ["senses"]
    assert "attunement" not in watch and "charges" not in watch  # an item's facets only on an item


def feature(text: str, effects: dict | None = None) -> dict:
    found: dict = {"name": "Уміння", "level": 1, "text": text}
    return found if effects is None else found | {"effects": effects}


def subclass(*features: dict) -> dict:
    return {"category": "subclass", "data": {"class": "wizard", "homebrew": {"format": 2, "features": list(features)}}}


def test_a_feature_kind_is_full_only_when_every_feature_with_text_has_a_full_block() -> None:
    sense = grant(1, "sense", sense="darkvision", range=60)

    full = subclass(feature("Темний зір.", block(sense)), feature("  "))  # a blank text needs no block
    left = subclass(feature("Темний зір.", block(sense)), feature("Лише текст."))
    partial = subclass(feature("Темний зір.", {**block(sense), "coverage": "partial"}))
    text_only = subclass(feature("Лише текст."), feature("Ще текст."))

    assert facets_of(full)["coverage"] == "full"
    assert facets_of(left)["coverage"] == "partial"
    assert facets_of(partial)["coverage"] == "partial"
    assert facets_of(text_only)["coverage"] == "none"
    # The whole record's `text` reads the same as the slice's `has_text`.
    assert effect_facets("subclass", None, left["data"], record_effects(left))["coverage"] == "partial"


def test_text_only_entries_and_spells() -> None:
    plain = {"category": "feat", "data": {"prerequisite": "Сила 13"}}
    potion = {"category": "item", "data": {"item_type": "potion", "rarity": "common"}}

    assert facets_of(plain) == {"coverage": "none", "effects": [], "tags": [], "spells": [], "abilities": []}
    assert facets_of(potion) == {
        "coverage": "none",
        "effects": [],
        "tags": ["consumable"],  # from data: a potion is used up
        "spells": [],
        "attunement": False,
        "charges": False,
    }
    assert facets_of({"category": "spell", "data": {"level": 1}}) == {}


def test_a_base_alone_applies_and_other_does_not() -> None:
    sword = {"category": "item", "data": {"item_base": {"kind": "weapon", "key": "longsword"}, "magic_bonus": 2}}
    trinket = {"category": "item", "data": {"item_base": {"kind": "other"}}}

    found = facets_of(sword)

    assert (found["coverage"], found["magic_bonus"], found["base"]) == ("full", 2, "weapon")
    assert found["gives"] == {"grants": [], "more": 0}
    assert facets_of(trinket)["coverage"] == "none"


def grant(n: int, kind: str = "bonus", **fields: object) -> dict:
    return {"id": f"g{n}", "type": kind, **fields}


def block(*grants: dict, **fields: object) -> dict:
    return {"format": 1, "grants": list(grants), "coverage": "full", **fields}


def test_tags_from_effects() -> None:
    item = {
        "category": "item",
        "data": {
            "effects": block(
                grant(1, "speed", movement="fly", mode="equal_walk"),
                grant(2, "armor_class", mode="bonus", value=1),
                grant(3, "spell_list", **{"class": "wizard", "by_level": {"1": [{"homebrew": "hb-aaaaaaaaaa"}]}}),
                charges={"max": 3, "recharge": {"on": "never"}},
            )
        },
    }

    found = facets_of(item)

    assert found["tags"] == ["movement", "charges", "spells", "protection", "consumable"]
    assert found["spells"] == ["hb-aaaaaaaaaa"]
    assert found["gives"]["charges"] == {"max": 3, "on": "never"}


def test_chips_are_short() -> None:
    grants = [
        grant(n, "proficiency", category="language", keys=["common", "elvish", "dwarvish", "giant"]) for n in range(6)
    ]
    grants.append(grant(9, "spell", choose={"count": 1, "from": [{"name_en": "Shield"}, {"name_en": "Fog Cloud"}]}))
    grants.append(grant(10, "action", name="Н" * 100, text="довгий текст"))
    feat = {"category": "feat", "data": {"effects": block(*grants)}}

    gives = facets_of(feat)["gives"]

    assert len(gives["grants"]) == MAX_CHIPS
    assert gives["more"] == 8 - MAX_CHIPS
    assert gives["grants"][0]["keys"] == ["common", "elvish", "dwarvish"]
    assert facets_of(feat)["spells"] == ["fog cloud", "shield"]  # the choice's spells count too


def test_a_chip_keeps_an_own_language_by_its_ukrainian_name() -> None:
    """dnd 528a87b: a language grant may name an own language (`{"custom": {name_en, name_uk}}`); the chip keeps it as
    the sheet names it (`name_uk`, cut like a name), beside dnd's keys."""
    void = {"custom": {"name_en": "Void Speech", "name_uk": "мова порожнечі"}}
    long = {"custom": {"name_en": "Long", "name_uk": "м" * 100}}
    feat = {
        "category": "feat",
        "data": {"effects": block(grant(1, "proficiency", category="language", keys=["abyssal", void, long, "orc"]))},
    }

    [chip] = facets_of(feat)["gives"]["grants"]

    assert chip["keys"] == ["abyssal", {"custom": {"name_uk": "мова порожнечі"}}, {"custom": {"name_uk": "м" * 60}}]


def test_a_chip_keeps_a_choice_as_its_count_and_drops_texts() -> None:
    feat = {
        "category": "feat",
        "data": {
            "effects": block(
                grant(1, "action", name="Н" * 100, text="т"),
                grant(2, "ability", choose={"count": 2, "from": ["str", "dex"]}, value=1),
            )
        },
    }

    first, second = facets_of(feat)["gives"]["grants"]

    assert first == {"type": "action", "name": "Н" * 60}
    assert second == {"type": "ability", "value": 1, "choose": {"count": 2}}


def test_a_chip_of_a_bonus_choice_keeps_its_targets() -> None:
    """dnd e78fb62: a bonus's `choose` stands for its `target`, so its chip keeps the targets to name the choice (cut
    like a list); a chip of any other choice keeps only its count."""
    targets = ["passive:perception", "passive:investigation", "passive:insight", "initiative"]
    aid = grant(1, "bonus", value=2, choose={"count": 1, "from": targets})

    [chip] = facets_of({"category": "feat", "data": {"effects": block(aid)}})["gives"]["grants"]

    assert chip == {"type": "bonus", "value": 2, "choose": {"count": 1, "from": targets[:3]}}


@pytest.mark.parametrize("ref", [{"name_en": "  Tasha's  Hideous Laughter "}, {"homebrew": "hb-aaaaaaaaaa"}])
def test_spell_key(ref: dict) -> None:
    assert spell_key(ref) in {"tasha's hideous laughter", "hb-aaaaaaaaaa"}
    assert spell_key({}) is None
    assert spell_key("Fireball") is None


# --- derived facets (plan 2026-12-02-catalog-facets, Task 2) ---------------------------------------------------------


def test_a_backgrounds_skills_are_its_fixed_ones_and_every_skill_it_offers_to_choose() -> None:
    """Decision D5: the mechanics' `skill_proficiencies` and every skill of a skill proficiency's `choose.from` (and
    its `keys`); a choice of «any» names no skill; other proficiencies and unknown words are not skills."""
    record = {
        "category": "background",
        "data": {
            "effects": block(
                grant(1, "proficiency", category="skill", choose={"count": 1, "from": ["history", "insight"]}),
                grant(2, "proficiency", category="skill", keys=["culture"]),
                grant(3, "proficiency", category="skill", choose={"count": 2, "from": "any"}),
                grant(4, "proficiency", category="tool", choose={"count": 1, "from": ["stealth"]}),
                grant(5, "proficiency", category="skill", choose={"count": 1, "from": ["juggling", 7]}),
            )
        },
    }

    facets = facets_of(record, mechanics={"skill_proficiencies": ["religion", "insight", "Sleight_of_Hand"]})

    assert facets["skills"] == ["culture", "history", "insight", "religion"]
    assert facets_of({"category": "background", "data": {}})["skills"] == []
    assert (
        facets_of({"category": "background", "data": {}}, mechanics={"skill_proficiencies": "stealth"})["skills"] == []
    )  # not a list
    assert "skills" not in facets_of(record | {"category": "feat"})  # a background's facet only


def test_a_feats_abilities_are_its_ability_grants_and_their_choices() -> None:
    """Decision D6: an `ability` grant's `ability` and its `choose.from`; «any» is all six."""
    one = {"category": "feat", "data": {"effects": block(grant(1, "ability", ability="str", mode="bonus", value=1))}}
    choice = {
        "category": "feat",
        "data": {
            "effects": block(
                grant(1, "ability", choose={"count": 1, "from": ["int", "wis"]}, mode="bonus", value=1),
                grant(2, "ability", ability="int", mode="max", value=22),
                grant(3, "bonus", target="saving_throws:con", value=1),
            )
        },
    }
    any_ = {"category": "feat", "data": {"effects": block(grant(1, "ability", choose={"count": 1, "from": "any"}))}}

    assert facets_of(one)["abilities"] == ["str"]
    assert facets_of(choice)["abilities"] == ["int", "wis"]
    assert facets_of(any_)["abilities"] == ["cha", "con", "dex", "int", "str", "wis"]
    assert sorted(ABILITIES) == facets_of(any_)["abilities"]


def test_a_species_has_darkvision_from_its_mechanics_or_a_sense_grant() -> None:
    """Decision D7: `mechanics.darkvision > 0` or a darkvision `sense` grant (its own or a feature's)."""
    plain = {"category": "species", "data": {"homebrew": {"features": [feature("Текст.")]}}}
    seeing = {
        "category": "species",
        "data": {
            "homebrew": {"features": [feature("Бачить.", block(grant(1, "sense", sense="darkvision", range=60)))]}
        },
    }
    feeling = {
        "category": "species",
        "data": {"effects": block(grant(1, "sense", sense="tremorsense", range=30))},
    }

    assert facets_of(plain, mechanics={"darkvision": 60})["darkvision"] is True
    assert facets_of(plain, mechanics={"darkvision": 0})["darkvision"] is False
    assert facets_of(plain, mechanics={"darkvision": True})["darkvision"] is False  # not a number
    assert facets_of(plain)["darkvision"] is False
    assert facets_of(seeing, mechanics={"darkvision": 0})["darkvision"] is True
    assert facets_of(feeling)["darkvision"] is False
    assert "darkvision" not in facets_of(seeing | {"category": "subclass"})


def test_the_derived_facets_are_read_keys_and_their_values_the_contracts() -> None:
    """A batch keeps them (`READ_KEYS`); the skills and abilities are the mechanics contract's."""
    rules = json.loads((repo_contract_dir() / "mechanics-format.json").read_text(encoding="utf-8"))["rules"]

    assert {"skills", "abilities", "darkvision"} <= set(READ_KEYS)
    assert list(SKILLS) == rules["skills"]
    assert list(ABILITIES) == rules["abilities"]
    assert contains({"skills": ["history", "insight"]}, CatalogQuery(skill="insight").facets())
    assert contains({"abilities": ["str"], "darkvision": True}, CatalogQuery(ability="str", darkvision=True).facets())
    assert not contains({"darkvision": False}, CatalogQuery(darkvision=True).facets())


def test_the_filter_lists() -> None:
    assert set(FILTERS) == set(EFFECT_KINDS)
    assert "spell" not in FILTERS
    assert all(set(COMMON_FILTERS) <= set(filters) for filters in FILTERS.values())
    assert "attunement" in FILTERS["item"] and "attunement" not in FILTERS["feat"]
    assert len(GRANT_TYPES) == 13


def test_query_facets_are_contained_like_jsonb() -> None:
    row = facets_of(records()["Wand of Copper Sparks"])

    assert contains(row, CatalogQuery(effect="spell", tag="charges", attunement=True).facets())
    assert contains(row, CatalogQuery(spell="thunderwave", coverage="full").facets())
    assert not contains(row, CatalogQuery(effect="sense").facets())
    assert not contains(row, CatalogQuery(attunement=False).facets())
    assert not contains({"magic_bonus": 1}, CatalogQuery(attunement=True).facets())
    assert not contains({"charges": 1}, {"charges": True})  # a bool is not a number, as in jsonb
    assert CatalogQuery(level=0, rarity="rare", magic_bonus=1, base="armor").facets() == {
        "level": 0,
        "rarity": "rare",
        "magic_bonus": 1,
        "base": "armor",
    }


#: `READ_REVISION` → the hash of `effect_facets` over `PINNED`. Rows keep their facets until a reconcile reads them
#: again, and it reads them again only when the revision changes: a change of the output without a new revision would
#: leave every stored row with the old facets.
PINNED_FACETS = {
    2: "72052d3e1647236217cac30d60ce05b993f6c9874a9759ab79d7940616deab7b",
    3: "5b55ef6c741eba11e9e77553850773529a6a6d7e4f1488a7b3de5539dfb60f0b",
}


def pinned_records() -> list[dict]:
    """dnd's effects fixture and records that reach every tag, a base alone, text only and a spell."""
    return [
        *records().values(),
        {"category": "item", "data": {"item_type": "potion"}},
        {"category": "item", "data": {"item_base": {"kind": "weapon", "key": "longsword"}, "magic_bonus": 2}},
        {"category": "feat", "data": {"prerequisite": "Сила 13"}},
        {"category": "spell", "data": {"level": 1}},
        subclass(feature("Темний зір.", block(grant(1, "sense", sense="darkvision", range=60))), feature("Текст.")),
        {
            "category": "item",
            "data": {
                "attunement": True,
                "effects": block(
                    grant(1, "speed", movement="fly", mode="equal_walk"),
                    grant(2, "armor_class", mode="bonus", value=1),
                    grant(3, "spell_list", **{"class": "wizard", "by_level": {"1": [{"homebrew": "hb-aaaaaaaaaa"}]}}),
                    grant(4, "note", place="speed", text="т"),
                    grant(5, "spell", choose={"count": 1, "from": [{"name_en": "Shield"}]}),
                    charges={"max": 3, "recharge": {"on": "never"}},
                ),
            },
        },
    ]


#: Mechanics records for `pinned_records` (Task 2's derived facets): a background's skills, a species' darkvision.
PINNED_MECHANICS = [
    ({"category": "background", "data": {}}, {"skill_proficiencies": ["history"]}),
    ({"category": "species", "data": {}}, {"darkvision": 60}),
    ({"category": "species", "data": {}}, {"darkvision": 0}),
]


def test_a_change_of_the_facets_needs_a_new_read_revision() -> None:
    found = [facets_of(record) for record in pinned_records()]
    found += [facets_of(record, mechanics=mechanics) for record, mechanics in PINNED_MECHANICS]
    digest = hashlib.sha256(json.dumps(found, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    assert digest == PINNED_FACETS.get(READ_REVISION), (
        "effect_facets gives other facets than READ_REVISION was pinned with: bump READ_REVISION in "
        "catalog/domain/catalog.py (the next start reads every row again) and pin the new hash here "
        f"({digest}). A re-pinned dnd fixture alone changes it too: then pin the hash without a bump."
    )
