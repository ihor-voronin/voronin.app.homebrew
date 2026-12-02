"""R19: the least an entry must say before it is published (homebrew's own rule, not dnd-sheet's)."""

import copy
import json
from pathlib import Path

import pytest

from homebrew.authoring.domain.build import CATEGORIES
from homebrew.authoring.domain.completeness import completeness_problems
from homebrew.authoring.domain.contract import Problem
from homebrew.authoring.domain.draft import Draft

FIXTURES = Path(__file__).parent / "fixtures"


def draft_of(category: str) -> dict:
    return json.loads((FIXTURES / f"{category}.json").read_text(encoding="utf-8"))


def without(raw: dict, *path: str) -> Draft:
    raw = copy.deepcopy(raw)
    target = raw
    for key in path[:-1]:
        target = target[key]
    del target[path[-1]]
    return Draft.from_json(raw)


def with_value(raw: dict, path: tuple[str, ...], value) -> Draft:
    raw = copy.deepcopy(raw)
    target = raw
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return Draft.from_json(raw)


@pytest.mark.parametrize("category", CATEGORIES)
def test_the_complete_fixture_has_no_problems(category):
    assert completeness_problems(category, Draft.from_json(draft_of(category))) == []


REQUIRED = [
    ("spell", ("data", "level")),
    ("spell", ("data", "school")),
    ("item", ("data", "item_type")),
    ("class", ("mechanics", "hit_die")),
    ("class", ("mechanics", "saving_throws")),
    ("species", ("data", "size")),
    ("species", ("data", "speed")),
    ("subclass", ("data", "class")),
    ("subclass", ("data", "level")),
]


NUMBERS = {"level", "hit_die", "speed"}
CASES = [
    (category, path, how)
    for category, path in REQUIRED
    for how in ("missing", "null", "blank")
    if how != "blank" or path[-1] not in NUMBERS  # a number is never blank
]


@pytest.mark.parametrize(("category", "path", "how"), CASES)
def test_missing_field_is_a_problem_at_its_path(category, path, how):
    raw = draft_of(category)
    blank = [] if path[-1] == "saving_throws" else "  "
    draft = {
        "missing": lambda: without(raw, *path),
        "null": lambda: with_value(raw, path, None),
        "blank": lambda: with_value(raw, path, blank),
    }[how]()

    problems = completeness_problems(category, draft)

    assert [problem.path for problem in problems] == [".".join(path)]
    assert problems[0].message_uk.startswith("Заповніть поле")


def test_a_cantrip_has_level_zero_and_a_speed_of_zero_is_a_value():
    assert completeness_problems("spell", with_value(draft_of("spell"), ("data", "level"), 0)) == []
    assert completeness_problems("species", with_value(draft_of("species"), ("data", "speed"), 0)) == []


def test_species_mechanics_size_is_not_what_is_asked():
    raw = draft_of("species")
    raw["mechanics"] = None

    assert completeness_problems("species", Draft.from_json(raw)) == []


def test_every_missing_field_is_listed_in_order():
    spell = Draft.from_json({"name_uk": "Іскра", "data": {}})
    klass = Draft.from_json({"name_uk": "Воїн", "data": {}, "mechanics": None})

    assert completeness_problems("spell", spell) == [
        Problem("data.level", "Заповніть поле «Рівень»"),
        Problem("data.school", "Заповніть поле «Школа»"),
    ]
    assert [problem.path for problem in completeness_problems("class", klass)] == [
        "mechanics.hit_die",
        "mechanics.saving_throws",
    ]


@pytest.mark.parametrize("category", ["feat", "optionalfeature"])
def test_feat_and_optional_feature_need_only_name_and_text(category):
    draft = Draft.from_json({"name_uk": "Чуйка", "data": {}})

    assert completeness_problems(category, draft) == []


def test_every_message_is_ukrainian_and_named():
    for category, path in REQUIRED:
        problems = completeness_problems(category, without(draft_of(category), *path))

        assert problems[0].message_uk.startswith("Заповніть поле «")
        assert problems[0].message_uk.endswith("»")


def test_a_background_may_have_no_feature():
    raw = draft_of("background")
    raw["data"]["feature"] = None
    raw["mechanics"]["feature"] = None

    assert completeness_problems("background", Draft.from_json(raw)) == []
    assert completeness_problems("background", Draft.from_json({"name_uk": "Служка", "data": {}})) == []
