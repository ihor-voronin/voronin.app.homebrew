"""The reference keys of effects: from the pinned schema, each with a Ukrainian label that agrees with the glossary."""

import json

import yaml

from homebrew.authoring.domain.dnd_reference import dnd_labels
from homebrew.authoring.domain.effect_labels import (
    ITEM_SLUGS,
    SIMPLE,
    _hand,
    reference_keys,
    target_label,
    unlabelled,
)
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir

CONTRACT = JsonFormatContract.load(repo_contract_dir())
ROOT = repo_contract_dir().parent


def test_every_key_of_the_pinned_schema_has_a_label() -> None:
    assert unlabelled(CONTRACT.effect_keys()) == []


def test_keys_come_from_the_schema_not_from_a_copy() -> None:
    defs = json.loads((repo_contract_dir() / "effects.schema.json").read_text(encoding="utf-8"))["$defs"]
    keys = CONTRACT.effect_keys()

    assert keys["damage_types"] == defs["damage"]["enum"]
    assert keys["bonus_targets"] == defs["grant_bonus"]["properties"]["target"]["enum"]
    assert keys["item_base"]["ammunition"] == ["arrow", "bolt", "sling bullet", "blowgun needle"]
    assert keys["item_base"]["shield"] == ["shield"]
    assert {"simple", "martial", "longsword"} <= set(keys["weapons"])
    assert keys["armor"] == ["light", "medium", "heavy", "shield"]
    assert len(keys["skills"]) == 20


def test_a_key_without_a_label_is_listed_and_shown_by_its_key() -> None:
    keys = CONTRACT.effect_keys()
    keys["senses"] = [*keys["senses"], "echolocation"]
    keys["item_base"]["weapon"] = [*keys["item_base"]["weapon"], "bola"]
    keys["bonus_targets"] = [*keys["bonus_targets"], "skill:basketweaving"]

    assert unlabelled(keys) == ["senses:echolocation", "item_base.weapon:bola", "bonus_targets:skill:basketweaving"]
    assert {"key": "echolocation", "label": "echolocation"} in reference_keys(keys)["senses"]


def test_labels_are_what_dnd_shows_where_dnd_has_one() -> None:
    keys = CONTRACT.effect_keys()
    rows = reference_keys(keys)
    label = {name: {row["key"]: row["label"] for row in rows[name]} for name in SIMPLE}
    items = dnd_labels("items")

    for section, name in (
        ("abilities", "abilities"),
        ("skills", "skills"),
        ("damage_types", "damage_types"),
        ("tools", "tools"),
        ("languages", "languages"),
    ):
        assert label[name] == {key: dnd_labels(section)[key] for key in keys[name]}
    for key in keys["armor"]:
        assert label["armor"][key] == dnd_labels("proficiency")[key]
    assert label["weapons"]["simple"] == dnd_labels("proficiency")["simple"]
    for kind in ("armor", "weapon"):
        for row in rows["item_base"][kind]:
            slug = ITEM_SLUGS.get(row["key"], row["key"].replace(" ", "-"))
            assert row["label"] == items[slug], row
    ammunition = {row["key"]: row["label"] for row in rows["item_base"]["ammunition"]}
    assert ammunition["arrow"] == "Стріли"
    assert items["arrows-20"] == "Стріли (20)"


def test_the_words_dnd_has_no_label_for_follow_the_glossary() -> None:
    labels = _hand()
    found = 0
    for name, group, section in (
        ("glossary.uk.yml", "condition", "conditions"),
        ("glossary.uk.yml", "senses", "senses"),
        ("terms-homebrew.yml", "conditions", "conditions"),
    ):
        terms = yaml.safe_load((ROOT / "translation" / name).read_text(encoding="utf-8"))["terms"]
        for term in terms:
            prefix, _, key = term["id"].partition(".")
            if prefix != group or key not in labels[section]:
                continue
            found += 1
            assert labels[section][key].casefold() == term["uk"].casefold(), term["id"]
    assert found > 15


def test_the_hand_table_holds_only_what_dnd_has_no_label_for() -> None:
    assert set(_hand()) == {"conditions", "senses", "movements", "note_places", "targets", "target_prefixes"}
    assert "’" in "".join(_hand()["conditions"].values()) and "ʼ" not in json.dumps(_hand(), ensure_ascii=False)


def test_targets_are_composed_from_the_labels() -> None:
    assert target_label("saving_throws:str") == "Рятівні кидки: Сила"
    assert target_label("skill:stealth") == "Навичка: Скритність"
    assert target_label("passive:perception") == "Пасивна навичка: Спостережливість"
    assert target_label("hp_max") == "Максимум здоров’я"
    assert target_label("skill:nothing") is None


def test_culture_engineering_and_thieves_cant_have_dnds_labels() -> None:
    rows = reference_keys(CONTRACT.effect_keys())
    skills = {row["key"]: row["label"] for row in rows["skills"]}
    languages = {row["key"]: row["label"] for row in rows["languages"]}

    assert (skills["culture"], skills["engineering"]) == ("Культура", "Інженерія")
    assert languages["thieves' cant"] == "злодійський жаргон"
    assert target_label("skill:culture") == "Навичка: Культура"
