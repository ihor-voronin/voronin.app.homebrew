"""The effect facets of a catalog row (`effect_facets`): from dnd's effects fixture through authoring's
`record_effects`, as the catalog's source makes them."""

import hashlib
import json

import pytest

from homebrew.authoring.domain.effects import effects_slice, record_effects
from homebrew.authoring.infrastructure.json_contract import repo_contract_dir
from homebrew.catalog.domain.catalog import READ_REVISION, CatalogQuery
from homebrew.catalog.domain.effect_facets import (
    CHIP_KEYS,
    COMMON_FILTERS,
    EFFECT_KINDS,
    FILTERS,
    GRANT_TYPES,
    MAX_CHIPS,
    effect_facets,
    spell_key,
)
from homebrew.catalog.infrastructure.memory import contains

LIBRARY = repo_contract_dir() / "fixtures" / "homebrew" / "effects-library.json"


def records() -> dict[str, dict]:
    entries = json.loads(LIBRARY.read_text(encoding="utf-8"))["entries"]
    return {entry["compendium"]["name_en"]: entry["compendium"] for entry in entries}


def facets_of(compendium: dict, item_type: object = None) -> dict:
    """As the catalog's source makes them: from the record's slice."""
    record = effects_slice(compendium)
    data = compendium.get("data", {})
    return effect_facets(
        compendium["category"], item_type or data.get("item_type"), record["data"], record_effects(record)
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

    assert facets_of(plain) == {"coverage": "none", "effects": [], "tags": [], "spells": []}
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
PINNED_FACETS = {2: "72052d3e1647236217cac30d60ce05b993f6c9874a9759ab79d7940616deab7b"}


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


def test_a_change_of_the_facets_needs_a_new_read_revision() -> None:
    found = [facets_of(record) for record in pinned_records()]
    digest = hashlib.sha256(json.dumps(found, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    assert digest == PINNED_FACETS.get(READ_REVISION), (
        "effect_facets gives other facets than READ_REVISION was pinned with: bump READ_REVISION in "
        "catalog/domain/catalog.py (the next start reads every row again) and pin the new hash here "
        f"({digest}). A re-pinned dnd fixture alone changes it too: then pin the hash without a bump."
    )
