"""What a catalog store does with authors' handles (plan 2026-12-02-catalog-facets, decision D3 as re-ruled), run on
the in-memory store (`test_catalog_service`) and on PostgreSQL (`integration/test_postgres_catalog`) alike.

`put(entry_id, sub, show)` makes the entry public, published, of author `sub` with `show_author = show` (in
PostgreSQL: in `entries`, which the guarded upsert reads) and upserts its row into the store."""

from collections.abc import Callable

from homebrew.catalog.application.service import PAGE_SIZE
from homebrew.catalog.domain.authors import HANDLE
from homebrew.catalog.domain.catalog import CatalogQuery
from homebrew.catalog.domain.ports import CatalogStore

Put = Callable[[str, str, bool], None]
A, B, C = "hb-aaaaaaaaaa", "hb-bbbbbbbbbb", "hb-cccccccccc"
#: The handle `Fixed` gives first.
SAME = "asameeeeeee"


class Fixed:
    """A `new_handle` that gives `value` every time (a collision on demand); set `value` to change it."""

    def __init__(self, value: str = SAME) -> None:
        self.value = value

    def __call__(self) -> str:
        return self.value


def shown(store: CatalogStore) -> dict[str, str | None]:
    """Entry id → the handle its row carries in a search."""
    return {row.entry_id: row.author_handle for row in store.search(CatalogQuery(), PAGE_SIZE).items}


def found(store: CatalogStore, handle: str) -> list[str]:
    return sorted(row.entry_id for row in store.search(CatalogQuery(author=handle), PAGE_SIZE).items)


def handles_are_made_once_kept_and_shown_only_for_shown_rows(store: CatalogStore, put: Put) -> str:
    """Returns Ann's handle."""
    put(A, "sub-ann", True)
    put(B, "sub-ann", True)
    put(C, "sub-cy", False)
    ann = shown(store)[A]
    assert ann is not None and HANDLE.fullmatch(ann)
    assert shown(store) == {A: ann, B: ann, C: None}  # Cy hides his name: no handle anywhere
    assert found(store, ann) == [A, B]

    put(A, "sub-ann", True)  # written again: the same handle
    assert shown(store)[A] == ann

    put(A, "sub-ann", False)  # Ann hides her name on A: A neither carries the handle nor matches it
    assert shown(store) == {A: None, B: ann, C: None}
    assert found(store, ann) == [B]

    put(B, "sub-ann", False)  # and on B: her handle finds nothing, and no row shows it
    assert found(store, ann) == []
    assert set(shown(store).values()) == {None}

    put(B, "sub-ann", True)  # shown again: her old handle, kept
    assert shown(store)[B] == ann
    assert found(store, ann) == [B]

    put(C, "sub-cy", True)  # Cy shows his: a handle of his own
    cy = shown(store)[C]
    assert cy is not None and HANDLE.fullmatch(cy) and cy != ann
    assert found(store, cy) == [C]
    return ann


def a_merge_keeps_the_targets_handle_or_gives_it_one(store: CatalogStore, put: Put) -> None:
    """`reassign`: the target keeps its own handle, or gets a new one; the source's handle stays, finding nothing (its
    old links go empty, never to someone else)."""
    put(A, "sub-from", True)
    put(B, "sub-to", True)
    put(C, "sub-lone", True)
    before = shown(store)

    store.reassign("sub-from", "sub-to")
    after = shown(store)
    assert after[A] == after[B] == before[B]
    assert found(store, before[B]) == [A, B]
    assert found(store, before[A]) == []

    store.reassign("sub-lone", "sub-fresh")
    fresh = shown(store)[C]
    assert fresh is not None and HANDLE.fullmatch(fresh) and fresh != before[C]
    assert found(store, fresh) == [C]
    assert found(store, before[C]) == []


def a_taken_handle_is_never_given_to_another_author(store: CatalogStore, put: Put, new_handle: Fixed) -> None:
    """A random handle that is already someone's (1 in 2⁵⁰) is dropped, never shared: the second author has none
    until a later write draws a free one."""
    put(A, "sub-first", True)
    put(B, "sub-second", True)
    assert shown(store) == {A: SAME, B: None}
    assert found(store, SAME) == [A]

    new_handle.value = "asecondxxxx"
    put(B, "sub-second", True)
    assert shown(store) == {A: SAME, B: new_handle.value}
    assert found(store, new_handle.value) == [B]
    assert found(store, SAME) == [A]
