"""An author's public handle (plan 2026-12-02-catalog-facets, decision D3): opaque, stable, never the raw `sub`."""

import base64
import hashlib

import pytest

from homebrew.catalog.domain.authors import HANDLE, author_handle
from homebrew.shared.system_authors import OPEN_MATERIALS_SUB

SUBS = ["sub-alice", "sub-bob", OPEN_MATERIALS_SUB, "Тест", "a'b\\c%_", "x" * 300]


def test_the_handle_is_d3s_formula() -> None:
    for sub in SUBS:
        digest = hashlib.sha256(("homebrew-author:" + sub).encode("utf-8")).digest()
        assert author_handle(sub) == "a" + base64.b32encode(digest).decode()[:10].lower()


def test_pinned_handles() -> None:
    """A changed formula would break every link the page has given out."""
    assert author_handle("sub-alice") == "aqwwsjyrioa"
    assert author_handle(OPEN_MATERIALS_SUB) == "alqpuwftjkd"


@pytest.mark.parametrize("sub", SUBS)
def test_a_handle_has_the_shape_the_api_takes_and_tells_nothing_of_the_sub(sub: str) -> None:
    handle = author_handle(sub)
    assert HANDLE.fullmatch(handle)
    assert len(handle) == 11
    assert sub not in handle
    assert author_handle(sub) == handle  # stable


def test_different_authors_have_different_handles() -> None:
    assert len({author_handle(sub) for sub in SUBS}) == len(SUBS)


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
