"""The reference keys of effects: from the pinned schema, each with a Ukrainian label that agrees with the glossary."""

import json

import yaml

from homebrew.authoring.domain.effect_labels import _labels, reference_keys, target_label, unlabelled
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
    assert len(keys["skills"]) == 18


def test_a_key_without_a_label_is_listed_and_shown_by_its_key() -> None:
    keys = CONTRACT.effect_keys()
    keys["senses"] = [*keys["senses"], "echolocation"]
    keys["item_base"]["weapon"] = [*keys["item_base"]["weapon"], "bola"]
    keys["bonus_targets"] = [*keys["bonus_targets"], "skill:basketweaving"]

    assert unlabelled(keys) == ["senses:echolocation", "item_base.weapon:bola", "bonus_targets:skill:basketweaving"]
    assert {"key": "echolocation", "label": "echolocation"} in reference_keys(keys)["senses"]


def test_labels_agree_with_the_glossary_where_it_has_the_term() -> None:
    labels = _labels()
    found = 0
    for name, group, section in (
        ("glossary.uk.yml", "ability", "abilities"),
        ("glossary.uk.yml", "condition", "conditions"),
        ("glossary.uk.yml", "senses", "senses"),
        ("glossary.uk.yml", "skill", "skills"),
        ("terms-homebrew.yml", "skills", "skills"),
        ("terms-homebrew.yml", "conditions", "conditions"),
        ("terms-homebrew.yml", "languages", "languages"),
    ):
        terms = yaml.safe_load((ROOT / "translation" / name).read_text(encoding="utf-8"))["terms"]
        for term in terms:
            prefix, _, key = term["id"].partition(".")
            key = key.replace("-", "_") if section == "skills" else key.replace("-", " ")
            if prefix != group or key not in labels[section]:
                continue
            found += 1
            assert labels[section][key].casefold() == term["uk"].casefold(), term["id"]
    assert found > 40


def test_targets_are_composed_from_the_labels() -> None:
    assert target_label("saving_throws:str") == "Рятівні кидки: Сила"
    assert target_label("skill:stealth") == "Навичка: Скритність"
    assert target_label("passive:perception") == "Пасивна навичка: Спостережливість"
    assert target_label("hp_max") == "Максимум здоровʼя"
    assert target_label("skill:nothing") is None
