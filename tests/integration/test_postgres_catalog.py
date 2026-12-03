"""`PostgresCatalogStore` against a real PostgreSQL 18 (`pytest -m integration`): migration 0004 as the owner role
(pg_trgm included), the store as the app role, Ukrainian word forms through the app's lemmas, typos through
trigrams, apostrophes and case, SQL wildcards in the query, filters, order, and two queries per search."""

from __future__ import annotations

import json
import shutil
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from catalog import author_handle_scenarios as scenarios
from catalog.kind_facet_cases import CASES, author_handles, resolved, seeded_rows
from conftest import Postgres
from psycopg.types.json import Jsonb

from homebrew.authoring.application.service import AuthoringService
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.effects import effects_slice
from homebrew.authoring.domain.entry import EntrySource, EntryVersion, HomebrewEntry, Visibility
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.authoring.infrastructure.postgres_entries import PostgresEntryStore
from homebrew.catalog.application.service import PAGE_SIZE, CatalogService, subscribe
from homebrew.catalog.domain.catalog import CatalogEntry, CatalogQuery
from homebrew.catalog.infrastructure.authoring_source import AuthoringCatalogSource
from homebrew.catalog.infrastructure.lemmas import lemmas
from homebrew.catalog.infrastructure.memory import InMemoryCatalogStore
from homebrew.catalog.infrastructure.postgres_catalog import PostgresCatalogStore, search_sql
from homebrew.db import migrate as migrations
from homebrew.library.application.service import LibraryService
from homebrew.library.infrastructure.authoring_catalog import AuthoringCatalog
from homebrew.library.infrastructure.postgres_library import PostgresLibraryStore
from homebrew.shared.clock import SystemClock
from homebrew.shared.events import AccountsMerged, EventBus

pytestmark = pytest.mark.integration

ALICE, BOB = "sub-alice", "sub-bob"
SPARK, PRISONER, CLOAK = "hb-aaaaaaaaaa", "hb-bbbbbbbbbb", "hb-cccccccccc"
DAY = datetime(2026, 11, 1, tzinfo=UTC)
SPELL = Path(__file__).resolve().parents[1] / "authoring" / "fixtures" / "spell.json"


def row(entry_id: str, name_uk: str, category: str = "spell", *, day: int = 1, **facets: str | int) -> CatalogEntry:
    return CatalogEntry(
        entry_id=entry_id,
        category=category,
        name_uk=name_uk,
        name_en=None,
        facets=dict(facets),
        author_sub=ALICE,
        show_author=True,
        latest_version=1,
        published_at=DAY + timedelta(days=day),
    )


ROWS = [
    row(SPARK, "Вогняна іскра", day=1, level=1, school="evocation"),
    row(PRISONER, "Крижаний вʼязень", day=2, level=3, school="abjuration"),
    row(CLOAK, "Плащ тіней", "item", day=3, rarity="rare", type="wondrous"),
]


class Counting:
    """`psycopg.connect(app_url)` that records every statement run on the connections it hands out."""

    def __init__(self, url: str) -> None:
        self.url = url
        self.statements: list[str] = []

    @contextmanager
    def __call__(self) -> Iterator[psycopg.Connection]:
        with psycopg.connect(self.url) as connection:
            execute = connection.execute

            def recorded(query, params=None, **kwargs):
                self.statements.append(str(query))
                return execute(query, params, **kwargs)

            connection.execute = recorded  # type: ignore[method-assign]
            yield connection


def public_entry(  # noqa: PLR0917 (an entry's every choice)
    entries: PostgresEntryStore,
    entry_id: str,
    category: str = "spell",
    n: int = 1,
    author: str = ALICE,
    show_author: bool = True,
) -> None:
    """An entry the guarded upsert accepts: published (`latest_version = n`) and public."""
    draft = Draft.from_json(json.loads(SPELL.read_text(encoding="utf-8")))
    entries.create(HomebrewEntry(id=entry_id, author_sub=author, category=category, draft=draft, created_at=DAY))
    for k in range(1, n + 1):
        entries.add_version(EntryVersion(entry_id, k, {"name_uk": "Назва"}, None, f"h{k}", DAY))
    entries.set_sharing(entry_id, Visibility.PUBLIC, show_author)


def pending_from(label: str) -> list[str]:
    """What a database migrated up to just before `label` has pending: `label` and every later migration (so a new
    migration does not break the tests of an older one); `label` must exist."""
    labels = [migration.label for migration in migrations.load()]
    assert label in labels
    return labels[labels.index(label) :]


def migrated(pg: Postgres) -> None:
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        migrations.migrate(connection)
        for sub in (ALICE, BOB):
            connection.execute("INSERT INTO users (sub, name) VALUES (%s, %s)", (sub, sub))


@pytest.fixture
def entries(pg: Postgres) -> PostgresEntryStore:
    migrated(pg)
    return PostgresEntryStore(lambda: psycopg.connect(pg.app_url))


@pytest.fixture
def store(pg: Postgres, entries: PostgresEntryStore) -> PostgresCatalogStore:
    catalog = PostgresCatalogStore(lambda: psycopg.connect(pg.app_url), lemmas)
    for entry in ROWS:
        public_entry(entries, entry.entry_id, entry.category)
        catalog.upsert(entry)
    return catalog


def names(store: PostgresCatalogStore, **query) -> list[str]:
    return [item.name_uk for item in store.search(CatalogQuery(**query), PAGE_SIZE).items]


# --- migration 0004 -------------------------------------------------------------------


def test_0004_as_the_owner_creates_pg_trgm_and_the_table(pg: Postgres) -> None:
    migrated(pg)
    with psycopg.connect(pg.owner_url) as connection:
        assert connection.execute("SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm'").fetchone()
        indexes = dict(
            connection.execute("SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'catalog_entries'")
        )
    assert any("gin (search_lemmas)" in d for d in indexes.values()), indexes
    assert any("gin (search_text gin_trgm_ops)" in d for d in indexes.values()), indexes
    assert any("(category, published_at DESC" in d for d in indexes.values()), indexes


def test_0004_on_a_live_0003_database(pg: Postgres, tmp_path: Path) -> None:
    """The release migrates a database that already has entries (0001..0003 applied, a public entry in it)."""
    for file in sorted(migrations.default_directory().glob("000[123]_*.sql")):
        shutil.copy(file, tmp_path / file.name)
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        assert migrations.migrate(connection, tmp_path) == [
            "0001_initial",
            "0002_entries_draft_hash",
            "0003_visibility_public",
        ]
        connection.execute("INSERT INTO users (sub, name) VALUES (%s, %s)", (ALICE, ALICE))
    public_entry(PostgresEntryStore(lambda: psycopg.connect(pg.app_url)), SPARK)
    shutil.copy(migrations.default_directory() / "0004_catalog.sql", tmp_path)  # the release that brought 0004
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        assert migrations.pending(connection, tmp_path) == ["0004_catalog"]
        assert migrations.migrate(connection, tmp_path) == ["0004_catalog"]
        assert migrations.pending(connection, tmp_path) == []


# --- the store as the app role ---------------------------------------------------------------


def test_app_role_writes_reads_and_deletes(store: PostgresCatalogStore, entries: PostgresEntryStore) -> None:
    assert store.ids() == {SPARK, PRISONER, CLOAK}
    assert not store.is_empty()
    for entry_id in (SPARK, PRISONER, CLOAK):  # a row goes once its entry is no longer public
        entries.set_sharing(entry_id, Visibility.LINK, True)

    store.delete(PRISONER)
    store.delete(PRISONER)  # idempotent

    assert store.ids() == {SPARK, CLOAK}
    for entry_id in (SPARK, CLOAK):
        store.delete(entry_id)
    assert store.is_empty()


def test_upsert_replaces_the_whole_row(store: PostgresCatalogStore) -> None:
    store.upsert(replace(ROWS[0], name_uk="Іскра без школи", facets={"level": 2}))

    [item] = store.search(CatalogQuery(q="без школи"), PAGE_SIZE).items

    assert (item.name_uk, item.facets) == ("Іскра без школи", {"level": 2})
    assert names(store, q="вогняна") == []  # the old name is gone from the search columns too


def test_upsert_is_guarded_by_the_entries_table(pg: Postgres, store: PostgresCatalogStore) -> None:
    entries = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))

    entries.set_sharing(PRISONER, Visibility.LINK, True)  # a stale upsert after the entry stopped being public
    store.upsert(ROWS[1])
    assert PRISONER not in store.ids()  # not written, and an existing row is dropped

    entries.set_sharing(PRISONER, Visibility.PUBLIC, True)
    entries.archive(PRISONER, DAY)
    store.upsert(ROWS[1])
    assert PRISONER not in store.ids()

    store.upsert(row("hb-dddddddddd", "Невідомий запис"))  # no such entry
    assert "hb-dddddddddd" not in store.ids()


def test_upsert_never_goes_back_to_an_older_version(pg: Postgres, store: PostgresCatalogStore) -> None:
    entries = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))
    entries.add_version(EntryVersion(SPARK, 2, {"name_uk": "Назва"}, None, "h2", DAY))
    store.upsert(replace(ROWS[0], name_uk="Вогняна іскра II", latest_version=2))

    store.upsert(ROWS[0])  # a stale read of version 1

    [item] = store.search(CatalogQuery(q="іскра"), PAGE_SIZE).items
    assert (item.name_uk, item.latest_version) == ("Вогняна іскра II", 2)


def test_author_and_show_author_come_from_the_entry_not_the_caller(pg: Postgres, store: PostgresCatalogStore) -> None:
    """A stale read (another process, e.g. a rebuild) cannot bring back a hidden name or a merged-away author."""
    entries = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))
    entries.set_sharing(SPARK, Visibility.PUBLIC, False)  # the author hid their name

    store.upsert(replace(ROWS[0], author_sub=BOB, show_author=True, category="feat"))

    [item] = store.search(CatalogQuery(q="іскра"), PAGE_SIZE).items
    assert (item.author_sub, item.show_author, item.category) == (ALICE, False, "spell")


def test_reassign_moves_rows_to_the_merged_account(store: PostgresCatalogStore) -> None:
    store.reassign(ALICE, BOB)

    page = store.search(CatalogQuery(), PAGE_SIZE)

    assert {item.author_sub for item in page.items} == {BOB}
    assert all(item.show_author for item in page.items)


def test_sitemap_newest_first(store: PostgresCatalogStore) -> None:
    assert store.sitemap(0, 10) == [(CLOAK, ROWS[2].published_at), (PRISONER, ROWS[1].published_at),
                                     (SPARK, ROWS[0].published_at)]  # fmt: skip
    assert store.sitemap(1, 1) == [(PRISONER, ROWS[1].published_at)]


# --- search ----------------------------------------------------------------------------


@pytest.mark.parametrize("q", ["іскри", "іскрою", "вогняною", "Вогняною іскрою", "іскра"])
def test_word_forms_find_the_entry_first(store: PostgresCatalogStore, q: str) -> None:
    assert names(store, q=q)[0] == "Вогняна іскра"


@pytest.mark.parametrize(
    ("q", "found"),
    [
        ("іскрою", {SPARK}),
        ("вогняною іскрою", {SPARK}),
        ("крижаного в'язня", {PRISONER}),
        ("В’ЯЗНЯМИ", {PRISONER}),
        ("тінню", {CLOAK}),
        ("плащем ті", {CLOAK}),
        ("іскрою тінню", set()),  # every word must match
    ],
)
def test_the_lemma_match_alone(pg: Postgres, store: PostgresCatalogStore, q: str, found: set[str]) -> None:
    """Word forms match by lemmas, not only by trigram luck: the tsvector condition on its own."""
    _, _, params = search_sql(CatalogQuery(q=q), PAGE_SIZE, lemmas)
    with psycopg.connect(pg.app_url) as connection:
        rows = connection.execute(
            "SELECT entry_id FROM catalog_entries WHERE search_lemmas @@ to_tsquery('simple', %s)",
            (params["tsquery"],),
        ).fetchall()
    assert {r[0] for r in rows} == found, params["tsquery"]


@pytest.mark.parametrize("q", ["іскар", "вогнянна", "вгняна"])
def test_typos_still_find_the_entry(store: PostgresCatalogStore, q: str) -> None:
    assert "Вогняна іскра" in names(store, q=q)


@pytest.mark.parametrize("q", ["в'язень", "В’ЯЗЕНЬ", "вʼязень", "вʼязнями", "крижаного в'язня"])
def test_apostrophes_and_case(store: PostgresCatalogStore, q: str) -> None:
    assert names(store, q=q)[0] == "Крижаний вʼязень"


@pytest.mark.parametrize("q", ["%", "_", "\\", "%%", "_%_", "''", "&", "!", ":*", "|", "("])
def test_wildcards_and_query_syntax_match_nothing(store: PostgresCatalogStore, q: str) -> None:
    page = store.search(CatalogQuery(q=q), PAGE_SIZE)
    assert (page.items, page.total, page.pages) == ([], 0, 1)


def test_a_lone_apostrophe_is_a_literal_substring(store: PostgresCatalogStore) -> None:
    assert names(store, q="ʼ") == names(store, q="'") == ["Крижаний вʼязень"]


def test_a_name_with_a_wildcard_is_found_literally(pg: Postgres, store: PostgresCatalogStore) -> None:
    public_entry(PostgresEntryStore(lambda: psycopg.connect(pg.app_url)), "hb-dddddddddd")
    store.upsert(row("hb-dddddddddd", "Знижка 100% на_зілля", day=4))

    assert names(store, q="100%") == ["Знижка 100% на_зілля"]
    assert names(store, q="на_з") == ["Знижка 100% на_зілля"]


def test_decomposed_letters_in_names_and_queries(pg: Postgres, store: PostgresCatalogStore) -> None:
    """«й»/«ї» typed or pasted decomposed (NFD) find and are found like the composed letters."""
    nfd = unicodedata.normalize("NFD", "Їжачий хвіст")
    public_entry(PostgresEntryStore(lambda: psycopg.connect(pg.app_url)), "hb-dddddddddd")
    store.upsert(row("hb-dddddddddd", nfd, day=4))

    assert names(store, q="їжачий") == [nfd]
    assert names(store, q=unicodedata.normalize("NFD", "Крижаний"))[0] == "Крижаний вʼязень"
    assert names(store, q=unicodedata.normalize("NFD", "крижаного"))[0] == "Крижаний вʼязень"


def test_prefix_of_the_last_word_while_typing(store: PostgresCatalogStore) -> None:
    assert names(store, q="плащ ті")[0] == "Плащ тіней"
    assert names(store, q="крижан")[0] == "Крижаний вʼязень"


def test_blank_query_is_no_query(store: PostgresCatalogStore) -> None:
    assert names(store, q="   ") == ["Плащ тіней", "Крижаний вʼязень", "Вогняна іскра"]


def test_filters(store: PostgresCatalogStore) -> None:
    assert names(store, kind="spell", level=3) == ["Крижаний вʼязень"]
    assert names(store, kind="spell", level=1) == ["Вогняна іскра"]
    assert names(store, kind="item", rarity="rare") == ["Плащ тіней"]
    assert names(store, kind="item", rarity="common") == []
    assert names(store, kind="spell") == ["Крижаний вʼязень", "Вогняна іскра"]
    assert names(store, kind="spell", q="іскри") == ["Вогняна іскра"]
    assert names(store, kind="item", q="іскри") == []


def test_no_query_newest_first_with_total_and_pages(pg: Postgres, store: PostgresCatalogStore) -> None:
    entries = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))
    extra = [row(f"hb-{chr(ord('d') + n) * 10}", f"Запис {n}", day=10 + n) for n in range(4)]
    for entry in extra:
        public_entry(entries, entry.entry_id)
        store.upsert(entry)

    first = store.search(CatalogQuery(page=1), 3)
    second = store.search(CatalogQuery(page=3), 3)
    past = store.search(CatalogQuery(page=4), 3)

    assert [i.name_uk for i in first.items] == ["Запис 3", "Запис 2", "Запис 1"]
    assert (first.total, first.pages, first.page) == (7, 3, 1)
    assert [i.name_uk for i in second.items] == ["Вогняна іскра"]
    assert (past.items, past.total, past.pages, past.page) == ([], 7, 3, 4)


def test_same_day_ties_break_by_id_descending(pg: Postgres, store: PostgresCatalogStore) -> None:
    entries = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))
    for entry_id in ("hb-dddddddddd", "hb-eeeeeeeeee"):
        public_entry(entries, entry_id)
        store.upsert(row(entry_id, "Близнюк", day=9))

    assert [i.entry_id for i in store.search(CatalogQuery(q="близнюк"), PAGE_SIZE).items] == [
        "hb-eeeeeeeeee",
        "hb-dddddddddd",
    ]


def test_two_queries_per_search_under_a_statement_timeout(pg: Postgres, store: PostgresCatalogStore) -> None:
    counting = Counting(pg.app_url)
    catalog = PostgresCatalogStore(counting, lemmas)

    for query in (CatalogQuery(), CatalogQuery(q="іскри", kind="spell", level=1), CatalogQuery(q="%", page=2)):
        counting.statements.clear()
        catalog.search(query, PAGE_SIZE)
        assert counting.statements[0].startswith("SET LOCAL statement_timeout = '2s';"), counting.statements
        assert len(counting.statements) == 3, counting.statements  # the timeout, the page, the capped count


def test_text_search_uses_the_gin_indexes(pg: Postgres, store: PostgresCatalogStore) -> None:
    sql, _, params = search_sql(CatalogQuery(q="іскрою"), PAGE_SIZE, lemmas)
    with psycopg.connect(pg.app_url) as connection:
        connection.execute("SET LOCAL enable_seqscan = off")  # 3 rows: force the plan a big table would get
        plan = "\n".join(r[0] for r in connection.execute("EXPLAIN " + sql, params).fetchall())

    assert "catalog_entries_lemmas_idx" in plan, plan
    assert "catalog_entries_text_trgm_idx" in plan, plan


# --- through the real events ----------------------------------------------------------------


def test_published_public_entry_reaches_the_search_through_events(pg: Postgres) -> None:
    migrated(pg)
    entries = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))
    catalog_store = PostgresCatalogStore(lambda: psycopg.connect(pg.app_url), lemmas)
    bus = EventBus()
    authoring = AuthoringService(entries, JsonFormatContract.load(repo_contract_dir()), SystemClock(), bus)
    subscribe(bus, CatalogService(catalog_store, AuthoringCatalogSource(authoring)))
    draft = Draft.from_json(json.loads(SPELL.read_text(encoding="utf-8")))

    created = authoring.create(ALICE, "spell", replace(draft, name_uk="Вогняна іскра", name_en="Fire Spark"))
    authoring.publish(ALICE, created.id)
    assert catalog_store.is_empty()  # link by default

    authoring.set_sharing(ALICE, created.id, Visibility.PUBLIC, True)
    [item] = catalog_store.search(CatalogQuery(q="іскрою"), PAGE_SIZE).items
    assert (item.entry_id, item.name_uk, item.name_en, item.latest_version) == (
        created.id,
        "Вогняна іскра",
        "Fire Spark",
        1,
    )
    assert catalog_store.search(CatalogQuery(q="sparks"), PAGE_SIZE).total == 1  # English, via trigrams

    authoring.set_sharing(ALICE, created.id, Visibility.PRIVATE, True)
    assert catalog_store.is_empty()


def test_kinds_count_only_what_the_catalog_lists(pg: Postgres) -> None:
    """«Що є в каталозі» on PostgreSQL: each count is the anonymous search's `total`; a private, a link-only, an
    unpublished and an archived entry count nowhere."""
    migrated(pg)
    entries = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))
    catalog_store = PostgresCatalogStore(lambda: psycopg.connect(pg.app_url), lemmas)
    bus = EventBus()
    authoring = AuthoringService(entries, JsonFormatContract.load(repo_contract_dir()), SystemClock(), bus)
    catalog = CatalogService(catalog_store, AuthoringCatalogSource(authoring))
    subscribe(bus, catalog)
    draft = Draft.from_json(json.loads(SPELL.read_text(encoding="utf-8")))

    def spell(name: str, visibility: Visibility | None, *, publish: bool = True) -> str:
        created = authoring.create(ALICE, "spell", replace(draft, name_uk=name, name_en=None))
        if publish:
            authoring.publish(ALICE, created.id)
        if visibility is not None:
            authoring.set_sharing(ALICE, created.id, visibility, True)
        return created.id

    spell("Перша іскра", Visibility.PUBLIC)
    spell("Друга іскра", Visibility.PUBLIC)
    spell("Приватна іскра", Visibility.PRIVATE)
    spell("Іскра за посиланням", None)  # link by default
    spell("Неопублікована іскра", None, publish=False)
    authoring.archive(ALICE, spell("Архівна іскра", Visibility.PUBLIC))

    counts = dict(catalog.kinds())

    assert counts == {kind: 2 if kind == "spell" else 0 for kind in counts}
    for kind, count in counts.items():
        assert count == catalog.search(CatalogQuery(kind=kind), signed_in=False).total


# --- migration 0006 and the game system ------------------------------------------------------


def test_0006_on_a_live_0005_database_adds_a_nullable_game_system(pg: Postgres, tmp_path: Path) -> None:
    """The release migrates a database whose catalog has rows already: they get `NULL` until the startup reconcile."""
    for file in sorted(migrations.default_directory().glob("000[12345]_*.sql")):
        shutil.copy(file, tmp_path / file.name)
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        assert len(migrations.migrate(connection, tmp_path)) == 5
        connection.execute("INSERT INTO users (sub, name) VALUES (%s, %s)", (ALICE, ALICE))
    entries = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))
    public_entry(entries, SPARK)
    catalog = PostgresCatalogStore(lambda: psycopg.connect(pg.app_url), lemmas)
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        assert migrations.pending(connection, tmp_path) == []
        later = pending_from("0006_catalog_game_system")
        assert later[:4] == [
            "0006_catalog_game_system",
            "0007_catalog_search_popular",
            "0008_catalog_effect_facets",
            "0009_catalog_author_handle",
        ]
        assert migrations.pending(connection) == later
        connection.execute(
            "INSERT INTO catalog_entries (entry_id, category, name_uk, facets, author_sub, show_author, "
            "latest_version, published_at, search_text, search_lemmas) "
            "VALUES (%s, 'spell', 'Іскра', '{}', %s, true, 1, now(), 'іскра', to_tsvector('simple', 'іскра'))",
            (SPARK, ALICE),
        )
        assert migrations.migrate(connection) == later
    [item] = catalog.search(CatalogQuery(), PAGE_SIZE).items
    assert (item.entry_id, item.game_system) == (SPARK, None)
    catalog.upsert(replace(ROWS[0], game_system="a5e"))  # the app role writes the new column
    assert catalog.search(CatalogQuery(), PAGE_SIZE).items[0].game_system == "a5e"
    with psycopg.connect(pg.owner_url, autocommit=True) as connection, pytest.raises(psycopg.errors.CheckViolation):
        connection.execute("UPDATE catalog_entries SET game_system = ''")


def test_an_imported_entry_is_listed_with_its_game_system_and_reconcile_backfills_it(pg: Postgres) -> None:
    migrated(pg)
    entries = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))
    catalog_store = PostgresCatalogStore(lambda: psycopg.connect(pg.app_url), lemmas)
    bus = EventBus()
    authoring = AuthoringService(entries, JsonFormatContract.load(repo_contract_dir()), SystemClock(), bus)
    catalog = CatalogService(catalog_store, AuthoringCatalogSource(authoring))
    subscribe(bus, catalog)
    draft = Draft.from_json(json.loads(SPELL.read_text(encoding="utf-8")))
    source = EntrySource(
        source_key="spells/a5e-ag/spark",
        document_key="a5e-ag",
        document_title="Adventurer’s Guide",
        publisher="EN Publishing",
        authors="EN Publishing",
        game_system="a5e",
        license="CC-BY-4.0",
        url="https://a5esrd.com/a5esrd",
    )

    authoring.import_entry(source, "spell", replace(draft, name_uk="Іскра A5E"))
    own = authoring.create(ALICE, "spell", replace(draft, name_uk="Моя іскра"))
    authoring.publish(ALICE, own.id)
    authoring.set_sharing(ALICE, own.id, Visibility.PUBLIC, True)

    systems = {item.name_uk: item.game_system for item in catalog_store.search(CatalogQuery(), PAGE_SIZE).items}
    assert systems == {"Іскра A5E": "a5e", "Моя іскра": None}

    with psycopg.connect(pg.owner_url, autocommit=True) as connection:  # rows as they were before the column
        connection.execute("UPDATE catalog_entries SET game_system = NULL")
    assert catalog.reconcile() == 2
    systems = {item.name_uk: item.game_system for item in catalog_store.search(CatalogQuery(), PAGE_SIZE).items}
    assert systems == {"Іскра A5E": "a5e", "Моя іскра": None}


class Snapshot:
    """A catalog source read before the app listed anything: what another process's reconcile works from."""

    def entry(self, entry_id: str) -> None:
        return None

    def batches(self, size: int) -> Iterator[list]:
        yield from ()


def test_a_reconcile_from_an_older_snapshot_keeps_the_rows_of_public_entries(
    store: PostgresCatalogStore, entries: PostgresEntryStore
) -> None:
    """The import reconciles in its own process: an entry a user made public after its snapshot keeps its row,
    because the delete itself checks the entry (as the upsert does). A row of an entry that is no longer public
    still goes."""
    entries.set_sharing(PRISONER, Visibility.LINK, True)

    CatalogService(store, Snapshot()).reconcile()

    assert store.ids() == {SPARK, CLOAK}
    store.delete(SPARK)  # a direct delete is guarded too
    assert store.ids() == {SPARK, CLOAK}


# --- migration 0007: description search and «Найчастіше додають» -----------------------------------------------------

CAROL = "sub-carol"


def users(pg: Postgres, *subs: str) -> None:
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        for sub in subs:
            connection.execute("INSERT INTO users (sub, name) VALUES (%s, %s) ON CONFLICT DO NOTHING", (sub, sub))


def library(pg: Postgres) -> PostgresLibraryStore:
    return PostgresLibraryStore(lambda: psycopg.connect(pg.app_url))


def counts(store: PostgresCatalogStore) -> dict[str, int]:
    return {item.entry_id: item.library_count for item in store.search(CatalogQuery(), PAGE_SIZE).items}


def test_0007_on_a_live_0006_database(pg: Postgres, tmp_path: Path) -> None:
    """The release migrates a database whose catalog has rows and whose players have saves: the rows get no
    description lemmas (NULL: the startup reconcile reads them) and a zero count (the reconcile counts)."""
    for file in sorted(migrations.default_directory().glob("000[123456]_*.sql")):
        shutil.copy(file, tmp_path / file.name)
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        assert len(migrations.migrate(connection, tmp_path)) == 6
    users(pg, ALICE, BOB)
    entries = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))
    public_entry(entries, SPARK)
    library(pg).save(BOB, SPARK, DAY)
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO catalog_entries (entry_id, category, name_uk, facets, author_sub, show_author, "
            "latest_version, published_at, search_text, search_lemmas) "
            "VALUES (%s, 'spell', 'Іскра', '{}', %s, true, 1, now(), 'іскра', to_tsvector('simple', 'іскра'))",
            (SPARK, ALICE),
        )
        later = pending_from("0007_catalog_search_popular")
        assert migrations.pending(connection) == later
        assert migrations.migrate(connection) == later
        indexes = dict(connection.execute("SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'public'"))
    assert "gin (text_lemmas)" in indexes["catalog_entries_text_lemmas_idx"]
    assert (  # PostgreSQL 18 prints the CASE over several lines
        "THEN library_count ELSE 0 END) DESC, published_at DESC, entry_id DESC"
        in " ".join(indexes["catalog_entries_popular_idx"].split())
    )
    assert "(entry_id)" in indexes["library_saves_entry_id_idx"]

    catalog = PostgresCatalogStore(lambda: psycopg.connect(pg.app_url), lemmas)  # the app role
    assert counts(catalog) == {SPARK: 0}
    assert catalog.unread() == {SPARK}
    catalog.recount_all()
    assert counts(catalog) == {SPARK: 1}
    with psycopg.connect(pg.owner_url, autocommit=True) as connection, pytest.raises(psycopg.errors.CheckViolation):
        connection.execute("UPDATE catalog_entries SET library_count = -1")


def test_counts_follow_the_saves_of_players_but_not_the_author(pg: Postgres, store: PostgresCatalogStore) -> None:
    users(pg, CAROL)
    saves = library(pg)
    saves.save(BOB, SPARK, DAY)
    saves.save(ALICE, SPARK, DAY)  # the author (after a merge, say): never counted
    store.recount(SPARK)
    assert counts(store) == {SPARK: 1, PRISONER: 0, CLOAK: 0}

    saves.save(CAROL, SPARK, DAY)
    saves.save(CAROL, CLOAK, DAY)
    store.recount_all()
    assert counts(store) == {SPARK: 2, PRISONER: 0, CLOAK: 1}

    store.upsert(ROWS[0])  # a refresh keeps the count: counted again, not taken from the caller
    assert counts(store)[SPARK] == 2
    saves.unsave(BOB, SPARK)
    store.recount(SPARK)
    store.recount("hb-unknown000")  # no row: nothing happens
    assert counts(store) == {SPARK: 1, PRISONER: 0, CLOAK: 1}


def test_popular_sort_most_held_first_and_below_five_as_none(pg: Postgres, store: PostgresCatalogStore) -> None:
    players = [f"sub-p{n}" for n in range(5)]
    users(pg, *players)
    for sub in players[:4]:
        library(pg).save(sub, SPARK, DAY)  # the oldest, held by four
    library(pg).save(players[0], PRISONER, DAY)  # held by one
    store.recount_all()
    # Four and one both sort as none (the order must not tell one player's save): newest first.
    assert names(store, sort="popular") == ["Плащ тіней", "Крижаний вʼязень", "Вогняна іскра"]

    library(pg).save(players[4], SPARK, DAY)  # five: it counts
    store.recount(SPARK)
    assert names(store, sort="popular") == ["Вогняна іскра", "Плащ тіней", "Крижаний вʼязень"]
    assert names(store, sort="popular", kind="spell") == ["Вогняна іскра", "Крижаний вʼязень"]


def test_popular_sort_uses_its_index(pg: Postgres, store: PostgresCatalogStore) -> None:
    sql, _, params = search_sql(CatalogQuery(sort="popular"), PAGE_SIZE, lemmas)
    with psycopg.connect(pg.app_url) as connection:
        connection.execute("SET LOCAL enable_seqscan = off; SET LOCAL enable_sort = off")
        plan = "\n".join(r[0] for r in connection.execute("EXPLAIN " + sql, params).fetchall())

    assert "catalog_entries_popular_idx" in plan, plan


def test_name_sort_follows_the_ukrainian_alphabet(pg: Postgres, entries: PostgresEntryStore) -> None:
    catalog = PostgresCatalogStore(lambda: psycopg.connect(pg.app_url), lemmas)
    shuffled = ["Йод", "Їжак", "Іній", "Єва", "Ешка", "Дуб", "Ґава", "Гуска", "Вʼязень", "абетка", "Ящір"]
    for n, name in enumerate(shuffled):
        entry_id = "hb-" + chr(ord("a") + n) * 10
        public_entry(entries, entry_id)
        catalog.upsert(row(entry_id, name, day=n))

    expected = ["абетка", "Вʼязень", "Гуска", "Ґава", "Дуб", "Ешка", "Єва", "Іній", "Їжак", "Йод", "Ящір"]
    assert names(catalog, sort="name") == expected


def test_descriptions_are_searched_only_when_asked_and_after_every_name_match(
    pg: Postgres, store: PostgresCatalogStore, entries: PostgresEntryStore
) -> None:
    newer = row("hb-dddddddddd", "Агатовий щит", day=9)  # newer than every name match, and first by name
    public_entry(entries, newer.entry_id)
    store.upsert(replace(newer, text_uk="Щит гасить вогняні іскри, що летять у вас."))

    assert names(store, q="іскрами") == ["Вогняна іскра"]  # names only
    assert names(store, q="іскрами", in_text=True) == ["Вогняна іскра", "Агатовий щит"]
    assert names(store, q="іскрами", in_text=True, sort="name") == ["Вогняна іскра", "Агатовий щит"]
    assert names(store, q="летіти", in_text=True) == ["Агатовий щит"]  # a word form of the description
    assert names(store, q="летіти") == []
    assert store.search(CatalogQuery(q="іскрами", in_text=True), PAGE_SIZE).total == 2


def test_a_description_stays_for_its_version_only(pg: Postgres, store: PostgresCatalogStore) -> None:
    assert store.unread() == {SPARK, PRISONER, CLOAK}  # upserted without a text
    store.upsert(replace(ROWS[0], text_uk="Отруйна хмара."))
    assert store.unread() == {PRISONER, CLOAK}

    store.upsert(ROWS[0])  # the bulk list (no text) at the same version: the lemmas stay
    assert names(store, q="хмари", in_text=True) == ["Вогняна іскра"]
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:  # the entry got a version 2
        connection.execute("UPDATE entries SET latest_version = 2 WHERE id = %s", (SPARK,))
        connection.execute(
            "INSERT INTO entry_versions (entry_id, n, compendium, hash) VALUES (%s, 2, '{}', 'h2')", (SPARK,)
        )
    store.upsert(replace(ROWS[0], latest_version=2))  # the bulk list moved it: not searchable until a refresh
    assert SPARK in store.unread()
    assert names(store, q="хмари", in_text=True) == []


def test_description_search_uses_its_gin_index(pg: Postgres, store: PostgresCatalogStore) -> None:
    sql, _, params = search_sql(CatalogQuery(q="хмара", in_text=True), PAGE_SIZE, lemmas)
    with psycopg.connect(pg.app_url) as connection:
        connection.execute("SET LOCAL enable_seqscan = off")
        plan = "\n".join(r[0] for r in connection.execute("EXPLAIN " + sql, params).fetchall())

    assert "catalog_entries_text_lemmas_idx" in plan, plan


def test_saves_reach_the_count_and_the_text_is_searchable_through_the_services(pg: Postgres) -> None:
    """Authoring, the library and the catalog on one bus, as `homebrew.main` wires them: a published public entry is
    searchable by its description; a save and an unsave by another player move its count, a merge counts again; the
    reconcile fills the description of a row from before 0007."""
    migrated(pg)
    users(pg, CAROL)
    entries = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))
    catalog_store = PostgresCatalogStore(lambda: psycopg.connect(pg.app_url), lemmas)
    bus = EventBus()
    authoring = AuthoringService(entries, JsonFormatContract.load(repo_contract_dir()), SystemClock(), bus)
    saves = library(pg)
    service = LibraryService(saves, AuthoringCatalog(authoring, lambda subs: {}), bus)
    bus.subscribe(AccountsMerged, lambda event: authoring.reassign(event.from_sub, event.to_sub))
    bus.subscribe(AccountsMerged, service.on_accounts_merged)
    catalog = CatalogService(catalog_store, AuthoringCatalogSource(authoring))
    subscribe(bus, catalog)
    draft = Draft.from_json(json.loads(SPELL.read_text(encoding="utf-8")))
    created = authoring.create(ALICE, "spell", replace(draft, name_uk="Блискавиця", text_uk="Розряд блискавки."))
    authoring.publish(ALICE, created.id)
    authoring.set_sharing(ALICE, created.id, Visibility.PUBLIC, True)

    assert names(catalog_store, q="розряду", in_text=True) == ["Блискавиця"]
    service.save(BOB, created.id)
    service.save(CAROL, created.id)
    service.save(ALICE, created.id)  # one's own: a no-op
    assert counts(catalog_store) == {created.id: 2}
    service.unsave(CAROL, created.id)
    assert counts(catalog_store) == {created.id: 1}
    bus.publish(AccountsMerged(from_sub=BOB, to_sub=ALICE))  # Bob's save becomes the author's own
    assert counts(catalog_store) == {created.id: 0}

    with psycopg.connect(pg.owner_url, autocommit=True) as connection:  # as a row from before 0007
        connection.execute("UPDATE catalog_entries SET text_lemmas = NULL, library_count = 5")
    assert catalog.reconcile() == 1
    assert catalog_store.unread() == set()
    assert counts(catalog_store) == {created.id: 0}
    assert names(catalog_store, q="розряду", in_text=True) == ["Блискавиця"]


def test_public_entry_reads_the_description_and_the_list_does_not(pg: Postgres, entries: PostgresEntryStore) -> None:
    public_entry(entries, SPARK)
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        connection.execute(
            'UPDATE entry_versions SET compendium = compendium || \'{"text_uk": "Опис."}\' WHERE entry_id = %s',
            (SPARK,),
        )
    [listed] = entries.public_entries()
    assert listed.text_uk is None
    assert entries.public_entry(SPARK).text_uk == "Опис."
    public_entry(entries, PRISONER)  # a record without `text_uk`: read, and empty
    assert entries.public_entry(PRISONER).text_uk == ""


def test_public_entries_after_pages_by_id(entries: PostgresEntryStore) -> None:
    """The reconcile's batches: by id, `limit` at a time, after the last id of the page before; no description."""
    for entry_id in (CLOAK, SPARK, PRISONER):
        public_entry(entries, entry_id)
    entries.set_sharing(PRISONER, Visibility.LINK, True)  # not public: never listed

    first = entries.public_entries_after(None, 1)
    rest = entries.public_entries_after(first[-1].id, 5)

    assert [e.id for e in first + rest] == [SPARK, CLOAK]
    assert entries.public_entries_after(CLOAK, 5) == []
    assert all(e.text_uk is None for e in first + rest)


# --- migration 0008: effect facets (spec 2026-12-02-granted-effects §5.1, §5.5) ------------------------------------

EFFECTS_LIBRARY = repo_contract_dir() / "fixtures" / "homebrew" / "effects-library.json"
WAND_FACETS = {
    "coverage": "full",
    "effects": ["action", "spell"],
    "tags": ["charges", "spells"],
    "spells": ["lightning bolt", "thunderwave"],
    "attunement": True,
    "charges": True,
    "base": "other",
}
PLATE_FACETS = {
    "coverage": "partial",
    "effects": ["defense"],
    "tags": ["protection"],
    "spells": [],
    "attunement": False,
    "charges": False,
    "magic_bonus": 1,
    "base": "armor",
}


def effects_records() -> dict[str, dict]:
    entries = json.loads(EFFECTS_LIBRARY.read_text(encoding="utf-8"))["entries"]
    return {entry["compendium"]["name_en"]: entry["compendium"] for entry in entries}


def test_0008_on_a_live_0007_database(pg: Postgres, tmp_path: Path) -> None:
    """The release migrates a database whose rows were read by 0007's app (lemmas set): they get no read revision,
    so the startup reconcile reads them whole again, and the facets get their GIN index."""
    for file in sorted(migrations.default_directory().glob("000[1234567]_*.sql")):
        shutil.copy(file, tmp_path / file.name)
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        assert len(migrations.migrate(connection, tmp_path)) == 7
    users(pg, ALICE, BOB)
    entries = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))
    public_entry(entries, SPARK)
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO catalog_entries (entry_id, category, name_uk, facets, author_sub, show_author, "
            "latest_version, published_at, search_text, search_lemmas, text_lemmas) "
            "VALUES (%s, 'spell', 'Іскра', '{}', %s, true, 1, now(), 'іскра', to_tsvector('simple', 'іскра'), "
            "to_tsvector('simple', 'опис'))",
            (SPARK, ALICE),
        )
        later = pending_from("0008_catalog_effect_facets")
        assert migrations.pending(connection) == later
        assert migrations.migrate(connection) == later
        indexes = dict(connection.execute("SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'public'"))
    assert "gin (facets jsonb_path_ops)" in indexes["catalog_entries_facets_idx"]

    catalog = PostgresCatalogStore(lambda: psycopg.connect(pg.app_url), lemmas)  # the app role
    assert catalog.unread() == {SPARK}
    catalog.upsert(replace(ROWS[0], text_uk="Опис."))  # read whole: the app role writes `read_rev`
    assert catalog.unread() == set()


def test_public_entry_reads_the_effects_slice_as_the_domain_cuts_it(pg: Postgres, entries: PostgresEntryStore) -> None:
    """`EFFECTS_SLICE` in SQL is `effects_slice` in Python: the record's block, base, bonus, attunement and every
    feature's block, never a feature's text."""
    by_name = effects_records()
    for entry_id, name in ((SPARK, "Wand of Copper Sparks"), (PRISONER, "Silent Watch"), (CLOAK, "Dawnforged Plate")):
        public_entry(entries, entry_id)
        with psycopg.connect(pg.owner_url, autocommit=True) as connection:
            connection.execute(
                "UPDATE entry_versions SET compendium = %s WHERE entry_id = %s", (Jsonb(by_name[name]), entry_id)
            )
        found = entries.public_entry(entry_id)
        assert found.effects_record == effects_slice(by_name[name]), name
    assert entries.public_entries()[0].effects_record is None  # the list loads no bodies


def test_effect_facets_are_written_on_refresh_and_kept_by_a_batch_of_the_same_version(
    pg: Postgres, store: PostgresCatalogStore
) -> None:
    cloak = ROWS[2]
    store.upsert(replace(cloak, facets=cloak.facets | WAND_FACETS, text_uk="Опис."))  # read whole
    assert names(store, effect="spell") == ["Плащ тіней"]

    batch = {"rarity": "very rare", "type": "wondrous", "base": "weapon"}  # `base` overlaps a read key
    store.upsert(replace(cloak, facets=batch))  # a batch, the same version
    [kept] = store.search(CatalogQuery(effect="spell"), PAGE_SIZE).items
    assert kept.facets == WAND_FACETS | batch  # the batch's own keys win
    assert store.unread() == {SPARK, PRISONER}  # upserted by the fixture without a text

    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        connection.execute("UPDATE entries SET latest_version = 2 WHERE id = %s", (CLOAK,))
        connection.execute(
            "INSERT INTO entry_versions (entry_id, n, compendium, hash) VALUES (%s, 2, '{}', 'h2')", (CLOAK,)
        )
    store.upsert(replace(cloak, latest_version=2))  # a batch moved it: no effect facets until it is read whole
    assert names(store, effect="spell") == []
    assert CLOAK in store.unread()


def test_effect_filters_in_sql(store: PostgresCatalogStore) -> None:
    store.upsert(replace(ROWS[2], facets=ROWS[2].facets | WAND_FACETS))
    store.upsert(replace(ROWS[0], facets=PLATE_FACETS))  # a spell's row with an item's facets: SQL alone
    store.upsert(replace(ROWS[1], facets={"coverage": "none", "effects": [], "tags": [], "spells": []}))

    assert names(store, effect="spell") == ["Плащ тіней"]
    assert names(store, tag="protection") == ["Вогняна іскра"]
    assert names(store, spell="thunderwave", coverage="full") == ["Плащ тіней"]
    assert names(store, coverage="none") == ["Крижаний вʼязень"]
    assert names(store, kind="item", attunement=True) == ["Плащ тіней"]
    assert names(store, attunement=False, magic_bonus=1, base="armor") == ["Вогняна іскра"]
    assert names(store, kind="item", attunement=False) == []
    assert names(store, kind="item", charges=True, rarity="rare", q="плащ") == ["Плащ тіней"]
    assert names(store, magic_bonus=2) == []
    assert names(store, effect="sense") == []


def test_effect_filters_use_the_facets_index(pg: Postgres, store: PostgresCatalogStore) -> None:
    sql, _, params = search_sql(CatalogQuery(effect="spell", tag="charges"), PAGE_SIZE, lemmas)
    with psycopg.connect(pg.app_url) as connection:
        connection.execute("SET LOCAL enable_seqscan = off")  # 3 rows: force the plan a big table would get
        plan = "\n".join(r[0] for r in connection.execute("EXPLAIN " + sql, params).fetchall())

    assert "catalog_entries_facets_idx" in plan, plan


def test_a_published_item_is_filtered_by_what_it_gives_through_the_services(pg: Postgres) -> None:
    """Authoring and the catalog on one bus: a published public item's effect facets are made from its record
    (`public_entry`'s slice, `record_effects`), and the reconcile reads a row from before 0008 whole again."""
    migrated(pg)
    entries = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))
    catalog_store = PostgresCatalogStore(lambda: psycopg.connect(pg.app_url), lemmas)
    bus = EventBus()
    authoring = AuthoringService(entries, JsonFormatContract.load(repo_contract_dir()), SystemClock(), bus)
    catalog = CatalogService(catalog_store, AuthoringCatalogSource(authoring))
    subscribe(bus, catalog)
    item = json.loads((SPELL.parent / "item.json").read_text(encoding="utf-8"))
    goggles = {
        "format": 1,
        "grants": [{"id": "dark", "type": "sense", "sense": "darkvision", "range": 60}],
        "coverage": "full",
    }
    item["data"] |= {"effects": goggles}
    created = authoring.create(ALICE, "item", Draft.from_json(item))
    authoring.publish(ALICE, created.id)
    authoring.set_sharing(ALICE, created.id, Visibility.PUBLIC, True)

    [row_] = catalog_store.search(CatalogQuery(kind="item", effect="sense", attunement=False), PAGE_SIZE).items
    assert row_.facets["tags"] == ["senses"]
    assert row_.facets["gives"]["grants"] == [{"type": "sense", "sense": "darkvision", "range": 60}]

    with psycopg.connect(pg.owner_url, autocommit=True) as connection:  # as a row from before 0008
        connection.execute('UPDATE catalog_entries SET read_rev = NULL, facets = \'{"rarity": "uncommon"}\'')
    assert names(catalog_store, effect="sense") == []
    assert catalog.reconcile() == 1
    assert catalog_store.unread() == set()
    assert names(catalog_store, effect="sense", tag="senses") == [row_.name_uk]


# --- the kind filters, source and system (plan 2026-12-02-catalog-facets, Task 1) ------------------------------------


def test_kind_filters_find_what_the_in_memory_store_finds(entries: PostgresEntryStore, pg: Postgres) -> None:
    """The cases `test_catalog_service` runs on the in-memory store: the same rows, the same answers (the open
    materials' author is the system author migration 0005 adds)."""
    catalog = PostgresCatalogStore(lambda: psycopg.connect(pg.app_url), lemmas)
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        connection.execute("INSERT INTO users (sub, name) VALUES (%s, %s)", (CAROL, CAROL))
    for seeded in seeded_rows():
        public_entry(
            entries, seeded.entry_id, seeded.category, author=seeded.author_sub, show_author=seeded.show_author
        )
        catalog.upsert(seeded)

    handles = author_handles(catalog.search(CatalogQuery(), PAGE_SIZE).items)
    for query, expected in CASES:
        page = catalog.search(CatalogQuery(**resolved(query, handles)), PAGE_SIZE)
        assert ([item.name_uk for item in page.items], page.total) == (expected, len(expected)), query


def test_kind_facets_reach_the_filters_through_the_services(pg: Postgres) -> None:
    """Authoring picks a record's kind keys in SQL (`PUBLIC`), the catalog makes them its facets: a published spell
    is found by its class, its flags, its source and its system; an imported one by its own."""
    migrated(pg)
    entries = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))
    catalog_store = PostgresCatalogStore(lambda: psycopg.connect(pg.app_url), lemmas)
    bus = EventBus()
    authoring = AuthoringService(entries, JsonFormatContract.load(repo_contract_dir()), SystemClock(), bus)
    catalog = CatalogService(catalog_store, AuthoringCatalogSource(authoring))
    subscribe(bus, catalog)
    draft = Draft.from_json(json.loads(SPELL.read_text(encoding="utf-8")))  # evocation; sorcerer, wizard
    own = authoring.create(ALICE, "spell", draft)
    authoring.publish(ALICE, own.id)
    authoring.set_sharing(ALICE, own.id, Visibility.PUBLIC, True)
    source = EntrySource(
        source_key="spells/a5e-ag/ritual",
        document_key="a5e-ag",
        document_title="Adventurer’s Guide",
        publisher="EN Publishing",
        authors="EN Publishing",
        game_system="a5e",
        license="CC-BY-4.0",
        url="https://a5esrd.com/a5esrd",
    )
    ritual = replace(draft, name_uk="Ритуальна іскра", data=draft.data | {"ritual": True, "classes": ["bard"]})
    authoring.import_entry(source, "spell", ritual)

    def found(**query: object) -> list[str]:
        return names(catalog_store, kind="spell", **query)

    assert found(classes="wizard", school="evocation", ritual=False, concentration=False) == [draft.name_uk]
    assert found(classes="bard", ritual=True) == ["Ритуальна іскра"]
    assert found(source="players", system="5e-2014") == [draft.name_uk]
    assert found(source="open", system="a5e") == ["Ритуальна іскра"]

    with psycopg.connect(pg.owner_url, autocommit=True) as connection:  # rows from before the kind keys
        connection.execute("UPDATE catalog_entries SET facets = '{}'")
    assert found(classes="wizard") == []
    catalog.reconcile()  # a batch writes them: no read revision needed
    assert found(classes="wizard", ritual=False) == [draft.name_uk]


# --- the derived facets (plan 2026-12-02-catalog-facets, Task 2) -----------------------------------------------------


def test_derived_facets_reach_the_filters_through_the_services(pg: Postgres) -> None:
    """A spell's casting time is picked in SQL (`PUBLIC`: a batch writes it); a background's skills, a feat's
    abilities and a species' darkvision are read whole (`effect_facets` of the slice, with the mechanics' keys): rows
    an older `READ_REVISION` wrote are read again by the reconcile."""
    migrated(pg)
    entries = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))
    catalog_store = PostgresCatalogStore(lambda: psycopg.connect(pg.app_url), lemmas)
    bus = EventBus()
    authoring = AuthoringService(entries, JsonFormatContract.load(repo_contract_dir()), SystemClock(), bus)
    catalog = CatalogService(catalog_store, AuthoringCatalogSource(authoring))
    subscribe(bus, catalog)
    fixtures = SPELL.parent

    def draft(category: str) -> Draft:
        return Draft.from_json(json.loads((fixtures / f"{category}.json").read_text(encoding="utf-8")))

    spell = replace(draft("spell"), data=draft("spell").data | {"casting_time": "10 хвилин"})
    ability = {"id": "ability-1", "type": "ability", "ability": "con", "mode": "bonus", "value": 1}
    feat = replace(
        draft("feat"), data={"prerequisite": None, "effects": {"format": 1, "grants": [ability], "coverage": "full"}}
    )
    for category, made in (("spell", spell), ("background", draft("background")), ("feat", feat)):
        own = authoring.create(ALICE, category, made)
        authoring.publish(ALICE, own.id)
        authoring.set_sharing(ALICE, own.id, Visibility.PUBLIC, True)
    species = authoring.create(ALICE, "species", draft("species"))  # mechanics: darkvision 60
    authoring.publish(ALICE, species.id)
    authoring.set_sharing(ALICE, species.id, Visibility.PUBLIC, True)

    def found() -> list[str]:
        queries = [
            {"kind": "spell", "cast": "longer"},
            {"kind": "background", "skill": "insight"},
            {"kind": "feat", "ability": "con"},
            {"kind": "species", "darkvision": True},
        ]
        return [name for query in queries for name in names(catalog_store, **query)]

    every = ["Іскристий ланцюг", "Нічний перевізник", "Чуйний сон", "Інеєрод"]
    assert found() == every
    assert names(catalog_store, kind="species", darkvision=False) == []
    assert names(catalog_store, kind="background", skill="history") == []

    with psycopg.connect(pg.owner_url, autocommit=True) as connection:  # rows an older read revision wrote
        connection.execute("UPDATE catalog_entries SET facets = '{}', read_rev = 2")
    catalog.reconcile()  # a batch writes the casting time; the read revision reads the rest again
    assert found() == every


# --- the author's handle (plan 2026-12-02-catalog-facets, Task 3, decision D3 as re-ruled) ---------------------------


def pg_put(pg: Postgres, store: PostgresCatalogStore) -> scenarios.Put:
    """`author_handle_scenarios.Put` on PostgreSQL: the entry (and its author) in `entries`, then the row."""
    entries = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))

    def put(entry_id: str, sub: str, show: bool) -> None:
        users(pg, sub)
        if entries.get(entry_id) is None:
            public_entry(entries, entry_id, author=sub, show_author=show)
        else:
            entries.set_sharing(entry_id, Visibility.PUBLIC, show)
        store.upsert(row(entry_id, f"Назва {entry_id}", day=1))

    return put


def handle_rows(pg: Postgres) -> dict[str, str]:
    with psycopg.connect(pg.app_url) as connection:
        return dict(connection.execute("SELECT sub, handle FROM catalog_author_handles").fetchall())


def test_handles_are_made_once_kept_and_shown_only_for_shown_rows(pg: Postgres) -> None:
    migrated(pg)
    store = PostgresCatalogStore(lambda: psycopg.connect(pg.app_url), lemmas)
    put = pg_put(pg, store)
    put(scenarios.C, "sub-cy", False)
    assert handle_rows(pg) == {}  # an author who hides their name gets no handle at all

    ann = scenarios.handles_are_made_once_kept_and_shown_only_for_shown_rows(store, put)
    assert handle_rows(pg)["sub-ann"] == ann


def test_a_merge_keeps_the_targets_handle_or_gives_it_one(pg: Postgres) -> None:
    migrated(pg)
    store = PostgresCatalogStore(lambda: psycopg.connect(pg.app_url), lemmas)
    scenarios.a_merge_keeps_the_targets_handle_or_gives_it_one(store, pg_put(pg, store))
    assert set(handle_rows(pg)) == {"sub-from", "sub-to", "sub-lone", "sub-fresh"}  # the sources' stay


def test_a_taken_handle_is_never_given_to_another_author(pg: Postgres) -> None:
    migrated(pg)
    new_handle = scenarios.Fixed()
    store = PostgresCatalogStore(lambda: psycopg.connect(pg.app_url), lemmas, new_handle)
    scenarios.a_taken_handle_is_never_given_to_another_author(store, pg_put(pg, store), new_handle)


def test_the_handle_follows_entries_not_the_caller(pg: Postgres, entries: PostgresEntryStore) -> None:
    """The upsert takes the author and their choice from `entries`: a caller's `author_sub`, `show_author` or
    `author_handle` makes no handle."""
    store = PostgresCatalogStore(lambda: psycopg.connect(pg.app_url), lemmas)
    public_entry(entries, SPARK, show_author=False)
    store.upsert(replace(ROWS[0], show_author=True, author_sub="sub-caller-says", author_handle="aforgedxxxx"))

    assert handle_rows(pg) == {}
    assert store.search(CatalogQuery(), PAGE_SIZE).items[0].author_handle is None
    assert store.search(CatalogQuery(author="aforgedxxxx"), PAGE_SIZE).total == 0


def test_handles_are_random_not_derived_from_the_sub(pg: Postgres, store: PostgresCatalogStore) -> None:
    """The same author in another store (or database) has another handle: nothing to compute from a sub."""
    other = InMemoryCatalogStore()
    other.upsert(ROWS[0])

    [mine] = set(handle_rows(pg).values())
    assert mine != other.search(CatalogQuery(), PAGE_SIZE).items[0].author_handle
    assert ALICE not in mine


def test_0009_on_a_live_0008_database(pg: Postgres, tmp_path: Path) -> None:
    """The release migrates a database whose rows were written by 0008's app: the table is empty until the startup
    reconcile's batches upsert the rows, which gives every shown author a handle (a hidden one none)."""
    for file in sorted(migrations.default_directory().glob("000[12345678]_*.sql")):
        shutil.copy(file, tmp_path / file.name)
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        assert len(migrations.migrate(connection, tmp_path)) == 8
    users(pg, ALICE, BOB)
    entries = PostgresEntryStore(lambda: psycopg.connect(pg.app_url))
    public_entry(entries, SPARK)
    public_entry(entries, PRISONER, author=BOB, show_author=False)
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        for entry_id, author, show in ((SPARK, ALICE, True), (PRISONER, BOB, False)):
            connection.execute(
                "INSERT INTO catalog_entries (entry_id, category, name_uk, facets, author_sub, show_author, "
                "latest_version, published_at, search_text, search_lemmas, text_lemmas, read_rev) "
                "VALUES (%s, 'spell', 'Іскра', '{}', %s, %s, 1, now(), 'іскра', to_tsvector('simple', 'іскра'), "
                "to_tsvector('simple', 'опис'), 3)",
                (entry_id, author, show),
            )
        later = pending_from("0009_catalog_author_handle")
        assert migrations.pending(connection) == later
        assert migrations.migrate(connection) == later
        indexes = dict(connection.execute("SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'public'"))
    assert "UNIQUE INDEX" in indexes["catalog_author_handles_handle_key"]
    catalog = PostgresCatalogStore(lambda: psycopg.connect(pg.app_url), lemmas)  # the app role
    assert [row.author_handle for row in catalog.search(CatalogQuery(), PAGE_SIZE).items] == [None, None]

    catalog.upsert(replace(ROWS[0], name_uk="Іскра"))  # what the reconcile's batch does
    catalog.upsert(replace(ROWS[1], name_uk="Іскра", author_sub=BOB))
    handles = handle_rows(pg)
    assert set(handles) == {ALICE}
    assert [row.entry_id for row in catalog.search(CatalogQuery(author=handles[ALICE]), PAGE_SIZE).items] == [SPARK]
    with psycopg.connect(pg.owner_url) as connection, pytest.raises(psycopg.errors.CheckViolation):
        connection.execute("INSERT INTO catalog_author_handles VALUES ('sub-x', 'sub-x')")


def test_the_author_filter_uses_the_handle_index(pg: Postgres, store: PostgresCatalogStore) -> None:
    [handle] = handle_rows(pg).values()
    sql, _, params = search_sql(CatalogQuery(author=handle), PAGE_SIZE, lemmas)
    with psycopg.connect(pg.app_url) as connection:
        connection.execute("SET LOCAL enable_seqscan = off")  # 3 rows: force the plan a big table would get
        plan = "\n".join(r[0] for r in connection.execute("EXPLAIN " + sql, params).fetchall())

    assert "catalog_author_handles_handle_key" in plan, plan
    assert "catalog_entries_author_sub_idx" in plan, plan
