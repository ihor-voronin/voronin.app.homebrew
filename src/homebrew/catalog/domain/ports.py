"""What the catalog needs from outside: its own store and the source of public entries."""

from collections.abc import Iterator
from datetime import datetime
from typing import Protocol

from homebrew.catalog.domain.catalog import CatalogEntry, CatalogPage, CatalogQuery


class CatalogStore(Protocol):
    def upsert(self, entry: CatalogEntry) -> None:
        """Replaces the whole row, facets included (a spell that lost a facet key must lose it in the row).
        The Postgres store is guarded by the entries table: it writes only while the entry is public, published at
        this very version and not archived (else it drops the row), so a stale upsert never lists a non-public entry
        nor rolls a row back to an older version.
        The description is searched as `entry.text_uk` says; without one (`None`) the row keeps the one it has for
        this same version, and for another version has none until `without_text` hands it to a refresh. The row's
        `library_count` is counted from the library, never taken from `entry`."""
        ...

    def recount(self, entry_id: str) -> None:
        """Sets the row's `library_count` to the players other than its author who hold the entry now. Idempotent;
        no row is fine."""
        ...

    def recount_all(self) -> None:
        """`recount` of every row (the reconcile, an account merge)."""
        ...

    def without_text(self) -> set[str]:
        """The ids of the rows whose description is not searchable yet (see `upsert`)."""
        ...

    def delete(self, entry_id: str) -> None:
        """Idempotent: no row is fine. The Postgres store is guarded like `upsert`: it keeps the row of an entry that
        is public, published and not archived, so a reconcile in another process (the import command), working from
        a snapshot taken before a user listed an entry, cannot drop it."""
        ...

    def ids(self) -> set[str]:
        """The ids of every row (for reconcile; a catalog is small)."""
        ...

    def reassign(self, from_sub: str, to_sub: str) -> None:
        """Gives the rows of `from_sub` to `to_sub` (an account merged into another); other fields, `show_author`
        included, stay."""
        ...

    def is_empty(self) -> bool: ...

    def search(self, query: CatalogQuery, page_size: int) -> CatalogPage:
        """Order (`sort`): `new` is `published_at` DESC, then `entry_id` DESC, and with `q` relevance may come first
        (Postgres: word-form hits, then word similarity); `name` is the Ukrainian alphabet, then `entry_id`;
        `popular` is `library_count` DESC with every number below `ADDED_SHOWN_FROM` as 0, then as `new` without
        relevance. With `in_text` and `q` a description match counts too, every name match before it whatever the
        sort (`in_text` without `q` changes nothing). `kind`, `level`, `rarity` match exactly. `total`
        counts every match (a store may stop counting at `MAX_PAGE` pages: Postgres does), `pages` = max(1,
        ceil(total / page_size)); a page past the last has empty `items` and the real `total`. `page` is already
        validated (1..MAX_PAGE) by the service."""
        ...

    def sitemap(self, offset: int, limit: int) -> list[tuple[str, datetime]]:
        """`(entry id, published at)`, newest first, a window of `limit` rows from `offset`."""
        ...


class PublicEntrySource(Protocol):
    """The truth about what is public: authoring, seen through an adapter."""

    def entry(self, entry_id: str) -> CatalogEntry | None:
        """The row for one entry, its description included; `None` if it is not public, unpublished, archived or
        unknown."""
        ...

    def batches(self, size: int) -> Iterator[list[CatalogEntry]]:
        """Every row, `size` at a time (one read each, nothing kept between them); descriptions may be left out
        (`text_uk` `None`)."""
        ...
