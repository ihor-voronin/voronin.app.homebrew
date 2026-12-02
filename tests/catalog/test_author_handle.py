"""An author's public handle (plan 2026-12-02-catalog-facets, decision D3 as re-ruled): a random token, never derived
from the `sub`. What the stores do with it: `author_handle_scenarios` (both stores)."""

import pytest

from homebrew.catalog.domain.authors import ALPHABET, HANDLE, new_handle


def test_a_new_handle_has_the_shape_the_api_takes() -> None:
    for _ in range(200):
        assert HANDLE.fullmatch(new_handle())


def test_handles_are_random() -> None:
    made = [new_handle() for _ in range(1000)]
    assert len(set(made)) == len(made)
    assert set("".join(handle[1:] for handle in made)) == set(ALPHABET)  # every letter turns up


@pytest.mark.parametrize(
    "value",
    [
        "",
        "a",
        "aqwwsjyrio",
        "aqwwsjyrioaa",
        "Aqwwsjyrioa",
        "aQWWSJYRIOA",
        "bqwwsjyrioa",
        "aqwwsjyrio1",
        "aqwwsjyrio8",
        "aqwwsjyrio=",
        " aqwwsjyrioa",
        "aqwwsjyrioa\n",
    ],
)
def test_the_shape_refuses_anything_else(value: str) -> None:
    assert HANDLE.fullmatch(value) is None
