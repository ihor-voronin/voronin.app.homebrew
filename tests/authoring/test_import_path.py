"""The import path for open materials: `AuthoringService.import_entry` (no quotas, deterministic ids, the system
author, provenance) and what users may do with an imported entry, on fakes."""

import base64
import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest
from authoring.fakes import FixedClock, InMemoryEntryStore, RecordingBus, at
from fastapi.testclient import TestClient
from identity.identity_fakes import fake_deps, make_settings

from homebrew.authoring.application.service import (
    MAX_ENTRIES_CREATED_PER_DAY,
    MAX_FORK_HOPS,
    MAX_PUBLISHES_PER_DAY,
    AuthoringService,
    ImportResult,
    ImportRun,
    _RunView,
)
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import EntrySource, HomebrewEntry, Visibility, source_entry_id
from homebrew.authoring.domain.errors import ArchivedEntry, ImportRejected, NotAuthor
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.identity.domain.user import IdProfile
from homebrew.main import create_app
from homebrew.shared.events import (
    DraftEdited,
    EntryCreated,
    EntryForked,
    EntrySourceChanged,
    SharingChanged,
    VersionPublished,
)
from homebrew.shared.system_authors import OPEN_MATERIALS_NAME, OPEN_MATERIALS_SUB

FIXTURES = Path(__file__).parent / "fixtures"
BOB = "sub-bob"
BASE = "https://testserver"
KEY = "spells/deepm/abhorrent-apparition"
SOURCE = EntrySource(
    source_key=KEY,
    document_key="deepm",
    document_title="Deep Magic for 5th Edition",
    publisher="Kobold Press",
    authors="Dan Dillon, Chris Harris, Rodrigo Garcia Carmona, Wolfgang Baur",
    game_system="5e-2014",
    license="OGL-1.0a",
    url="https://open5e.com/spells/deepm_abhorrent-apparition",
)
API_SOURCE = {
    "document_key": "deepm",  # the card links /licenses#deepm
    "document_title": "Deep Magic for 5th Edition",
    "document_short": "Deep Magic",
    "publisher": "Kobold Press",
    "authors": "Dan Dillon, Chris Harris, Rodrigo Garcia Carmona, Wolfgang Baur",
    "game_system": "5e-2014",
    "license": "OGL-1.0a",
    "url": "https://open5e.com/spells/deepm_abhorrent-apparition",
}


def fixture(category: str = "spell") -> Draft:
    return Draft.from_json(json.loads((FIXTURES / f"{category}.json").read_text(encoding="utf-8")))


def spell(**changes) -> Draft:
    return replace(fixture("spell"), **changes)


def expected_id(seed: str) -> str:
    """The id rule written out independently: `hb-` + the first 10 base32 characters of SHA-256, lowercased."""
    return "hb-" + base64.b32encode(hashlib.sha256(seed.encode("utf-8")).digest()).decode("ascii")[:10].lower()


@pytest.fixture(scope="module")
def contract() -> JsonFormatContract:
    return JsonFormatContract.load(repo_contract_dir())


@pytest.fixture
def store() -> InMemoryEntryStore:
    return InMemoryEntryStore()


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(at(2026, 11, 30))


@pytest.fixture
def bus() -> RecordingBus:
    return RecordingBus()


@pytest.fixture
def service(store, contract, clock, bus) -> AuthoringService:
    return AuthoringService(store, contract, clock, bus)


# --- the import path --------------------------------------------------------------------------------------------


def test_import_creates_public_published_entry_with_source(service, store, bus):
    result = service.import_entry(SOURCE, "spell", spell(), now=at(2026, 11, 30, 9))

    assert result == ImportResult("created", source_entry_id(KEY), 1)
    entry = store.get(result.entry_id)
    assert (entry.author_sub, entry.visibility, entry.show_author) == (OPEN_MATERIALS_SUB, Visibility.PUBLIC, True)
    assert (entry.latest_version, entry.created_at) == (1, at(2026, 11, 30, 9))
    assert store.latest(entry.id).published_at == at(2026, 11, 30, 9)
    assert service.source_of(entry.id) == SOURCE
    assert [(e.entry_id, e.author_sub, e.category) for e in bus.of(EntryCreated)] == [
        (entry.id, OPEN_MATERIALS_SUB, "spell")
    ]
    assert [(e.entry_id, e.n, e.author_sub) for e in bus.of(VersionPublished)] == [(entry.id, 1, OPEN_MATERIALS_SUB)]
    # Listed in the catalog like any public entry, and the list state is `published` (the draft hash is stored).
    assert [p.id for p in service.public_entries()] == [entry.id]
    assert [row.state for row in service.mine(OPEN_MATERIALS_SUB)] == ["published"]


def test_import_without_now_uses_the_clock(service, store):
    result = service.import_entry(SOURCE, "spell", spell())

    assert store.get(result.entry_id).created_at == at(2026, 11, 30)


def test_import_same_draft_is_unchanged(service, store, bus):
    first = service.import_entry(SOURCE, "spell", spell())
    events = len(bus.events)

    again = service.import_entry(SOURCE, "spell", spell())

    assert again == ImportResult("unchanged", first.entry_id, 1)
    assert len(bus.events) == events  # nothing announced
    entry = store.get(first.entry_id)
    assert (entry.draft_rev, entry.latest_version) == (1, 1)


def test_import_changed_draft_publishes_v2(service, store, bus):
    first = service.import_entry(SOURCE, "spell", spell())

    second = service.import_entry(SOURCE, "spell", spell(name_uk="Огидна поява"), now=at(2026, 12, 1))

    assert second == ImportResult("updated", first.entry_id, 2)
    entry = store.get(first.entry_id)
    assert (entry.draft_rev, entry.latest_version, entry.draft.name_uk) == (2, 2, "Огидна поява")
    assert store.latest(entry.id).compendium["name_uk"] == "Огидна поява"
    assert [e.draft_rev for e in bus.of(DraftEdited)] == [2]
    assert [e.n for e in bus.of(VersionPublished)] == [1, 2]
    assert [row.state for row in service.mine(OPEN_MATERIALS_SUB)] == ["published"]


def test_import_changed_provenance_only_updates_the_source(service, bus):
    first = service.import_entry(SOURCE, "spell", spell())
    moved = replace(SOURCE, url="https://open5e.com/v2/spells/deepm_abhorrent-apparition", license="CC-BY-4.0")

    result = service.import_entry(moved, "spell", spell())

    assert result == ImportResult("updated", first.entry_id, 1)
    assert service.source_of(first.entry_id) == moved
    assert len(bus.of(VersionPublished)) == 1


def test_imported_at_follows_every_change(service, store):
    first = service.import_entry(SOURCE, "spell", spell(), now=at(2026, 11, 30))

    service.import_entry(SOURCE, "spell", spell(), now=at(2026, 12, 1))  # unchanged: nothing written
    assert store.sources[first.entry_id][1] == at(2026, 11, 30)

    service.import_entry(SOURCE, "spell", spell(name_uk="Огидна поява"), now=at(2026, 12, 2))  # a new version only
    assert store.sources[first.entry_id] == (SOURCE, at(2026, 12, 2))


def test_a_changed_source_is_announced_and_saved_before_the_new_version(service, store, bus):
    first = service.import_entry(SOURCE, "spell", spell())
    renamed = replace(SOURCE, document_title="Deep Magic")
    seen: list = []
    bus.subscribe(VersionPublished, lambda event: seen.append(service.source_of(event.entry_id)))

    service.import_entry(renamed, "spell", spell())  # provenance only
    service.import_entry(renamed, "spell", spell(name_uk="Інша"))  # a new version only
    service.import_entry(SOURCE, "spell", spell(name_uk="Ще інша"))  # both

    assert [e.entry_id for e in bus.of(EntrySourceChanged)] == [first.entry_id, first.entry_id]
    assert seen == [renamed, SOURCE]  # a card drawn for a new version already sees its provenance


def test_dry_run_reports_what_would_happen_and_writes_nothing(service, store, bus):
    assert service.import_entry(SOURCE, "spell", spell(), dry_run=True) == ImportResult(
        "created", source_entry_id(KEY), 1
    )
    assert (store.entries, store.sources, bus.events) == ({}, {}, [])

    first = service.import_entry(SOURCE, "spell", spell())
    events = len(bus.events)

    assert service.import_entry(SOURCE, "spell", spell(), dry_run=True) == ImportResult("unchanged", first.entry_id, 1)
    assert service.import_entry(SOURCE, "spell", spell(name_uk="Інша"), dry_run=True) == ImportResult(
        "updated", first.entry_id, 2
    )
    moved = replace(SOURCE, license="CC-BY-4.0")
    assert service.import_entry(moved, "spell", spell(), dry_run=True) == ImportResult("updated", first.entry_id, 1)
    assert len(bus.events) == events
    entry = store.get(first.entry_id)
    assert (entry.draft_rev, entry.latest_version, service.source_of(entry.id)) == (1, 1, SOURCE)


def test_a_dry_run_keeps_only_what_later_records_can_read(service, store):
    """The command runs in 256 MB: an item or feat leaves nothing behind; a spell its names and category; a species
    (a parent to be) its compendium data and mechanics too. No drafts."""
    run = ImportRun()
    for key, category in (("i", "item"), ("f", "feat"), ("s", "spell"), ("r", "species")):
        service.import_entry(replace(SOURCE, source_key=key), category, fixture(category), dry_run=True, run=run)

    assert set(run.entries) == {source_entry_id("s"), source_entry_id("r")}
    kept_spell, kept_species = run.entries[source_entry_id("s")], run.entries[source_entry_id("r")]
    assert (set(kept_spell.latest.compendium), kept_spell.latest.mechanics) == ({"name_uk", "name_en"}, None)
    assert set(kept_species.latest.compendium) == {"name_uk", "name_en", "data"}
    assert kept_species.latest.mechanics["darkvision"] == 60
    assert kept_spell.entry.draft.text_uk == kept_species.entry.draft.text_uk == ""
    assert store.entries == {}

    service.import_entry(replace(SOURCE, source_key="w"), "spell", spell(), run=run)  # a writing run: not kept
    assert set(run.entries) == {source_entry_id("s"), source_entry_id("r")}


def test_the_dry_run_view_only_reads(store):
    view = _RunView(store, ImportRun())

    assert view.entry_for_source(KEY) is None
    for writer in ("create", "create_imported", "add_version", "save_draft", "set_sharing", "save_source", "archive"):
        with pytest.raises(AttributeError, match="only reads"):
            getattr(view, writer)


def test_dry_run_still_rejects(service):
    with pytest.raises(ImportRejected):
        service.import_entry(SOURCE, "spell", spell(name_uk=""), dry_run=True)
    service.import_entry(SOURCE, "spell", spell())
    with pytest.raises(ImportRejected):
        service.import_entry(SOURCE, "feat", fixture("feat"), dry_run=True)


def test_import_restores_public_sharing(service, store, bus):
    first = service.import_entry(SOURCE, "spell", spell())
    store.set_sharing(first.entry_id, Visibility.PRIVATE, False)  # as if changed behind the import's back

    result = service.import_entry(SOURCE, "spell", spell())

    assert result.status == "updated"
    entry = store.get(first.entry_id)
    assert (entry.visibility, entry.show_author) == (Visibility.PUBLIC, True)
    assert [(e.visibility, e.show_author) for e in bus.of(SharingChanged)] == [("public", True)]


def test_import_ignores_quotas(service, store):
    count = 60
    assert count > max(MAX_ENTRIES_CREATED_PER_DAY, MAX_PUBLISHES_PER_DAY)

    results = [
        service.import_entry(replace(SOURCE, source_key=f"{KEY}-{i}"), "spell", spell(name_uk=f"Чари {i}"))
        for i in range(count)
    ]

    assert {r.status for r in results} == {"created"}
    assert len({r.entry_id for r in results}) == count
    assert store.count_by_author(OPEN_MATERIALS_SUB) == count
    # A second pass that changes each one publishes 60 more versions the same day.
    again = [
        service.import_entry(replace(SOURCE, source_key=f"{KEY}-{i}"), "spell", spell(name_uk=f"Чари {i}!"))
        for i in range(count)
    ]
    assert {(r.status, r.n) for r in again} == {("updated", 2)}


def test_import_rejects_a_draft_that_does_not_build_and_stores_nothing(service, store, bus):
    with pytest.raises(ImportRejected) as rejected:
        service.import_entry(SOURCE, "spell", spell(name_uk=""))

    assert rejected.value.problems
    assert store.entries == {}
    assert bus.events == []


def test_import_rejects_a_changed_draft_that_does_not_build_and_keeps_the_entry(service, store):
    first = service.import_entry(SOURCE, "spell", spell())

    with pytest.raises(ImportRejected):
        service.import_entry(SOURCE, "spell", spell(name_uk=""))

    entry = store.get(first.entry_id)
    assert (entry.draft_rev, entry.latest_version, entry.draft.name_uk) == (1, 1, spell().name_uk)


def test_import_rejects_another_category_for_the_same_source(service):
    service.import_entry(SOURCE, "spell", spell())

    with pytest.raises(ImportRejected):
        service.import_entry(SOURCE, "feat", fixture("feat"))


def test_import_rejects_an_unknown_category(service):
    with pytest.raises(ValueError, match="Категорія"):
        service.import_entry(SOURCE, "monster", spell())


def test_import_of_an_archived_entry_is_refused(service, store):
    first = service.import_entry(SOURCE, "spell", spell())
    store.archive(first.entry_id, at(2026, 12, 1))

    with pytest.raises(ArchivedEntry):
        service.import_entry(SOURCE, "spell", spell(name_uk="Інша"))


def test_source_of_a_user_entry_is_none(service):
    entry = service.create(BOB, "spell", spell())

    assert service.source_of(entry.id) is None
    assert service.source_of("hb-zzzzzzzzzz") is None


# --- ids ----------------------------------------------------------------------------------------------------


def test_deterministic_id_and_collision_counter(service, store):
    assert source_entry_id(KEY) == expected_id(f"open5e:{KEY}")
    assert source_entry_id(KEY, 1) == expected_id(f"open5e:{KEY}#1")
    assert source_entry_id(KEY, 2) == expected_id(f"open5e:{KEY}#2")
    assert source_entry_id(KEY) == source_entry_id(KEY)  # stable across runs
    # The id is taken (another entry happens to have it): the next counter is used, and stays.
    store.create(HomebrewEntry(id=source_entry_id(KEY), author_sub=BOB, category="spell", draft=spell()))

    first = service.import_entry(SOURCE, "spell", spell())
    again = service.import_entry(SOURCE, "spell", spell())

    assert first.entry_id == source_entry_id(KEY, 1)
    assert again == ImportResult("unchanged", source_entry_id(KEY, 1), 1)
    assert store.get(source_entry_id(KEY)).author_sub == BOB  # untouched


@pytest.mark.parametrize(
    "changes",
    [
        {"license": "MIT"},
        {"url": "javascript:alert(1)"},
        {"url": "https://"},
        {"url": "https://open5e.com/a b"},
        {"source_key": ""},
        {"document_key": " "},
        {"document_title": ""},
        {"game_system": ""},
        {"publisher": None},
        {"authors": 3},
    ],
)
def test_entry_source_refuses_bad_values(changes):
    with pytest.raises(ValueError):
        replace(SOURCE, **changes)


# --- what users may do with an imported entry --------------------------------------------------------------------


def test_service_refuses_users_writes_on_imported_entries(service):
    entry_id = service.import_entry(SOURCE, "spell", spell()).entry_id

    for write in (
        lambda: service.edit(BOB, entry_id, spell(name_uk="Моя"), 1),
        lambda: service.publish(BOB, entry_id),
        lambda: service.set_sharing(BOB, entry_id, Visibility.PRIVATE, False),
        lambda: service.archive(BOB, entry_id),
    ):
        with pytest.raises(NotAuthor):
            write()


def test_fork_of_an_imported_entry_is_the_users_private_copy(service, store, bus):
    entry_id = service.import_entry(SOURCE, "spell", spell()).entry_id

    fork = service.fork(BOB, entry_id)

    assert (fork.author_sub, fork.forked_from, fork.visibility, fork.show_author) == (
        BOB,
        entry_id,
        Visibility.PRIVATE,
        True,
    )
    assert (fork.draft_rev, fork.latest_version) == (1, 0)
    assert fork.draft == spell()
    assert service.source_of(fork.id) is None  # the copy is the user's own, not an open material
    assert [(e.from_id, e.to_id) for e in bus.of(EntryForked)] == [(entry_id, fork.id)]
    # The user's own fork is theirs to edit.
    assert service.edit(BOB, fork.id, spell(name_uk="Моя"), 1) == 2


def test_forks_keep_the_credit_of_the_open_material(service, store):
    entry_id = service.import_entry(SOURCE, "spell", spell()).entry_id
    fork = service.fork(BOB, entry_id)
    fork_of_fork = service.fork(BOB, fork.id)
    plain = service.create(BOB, "spell", spell())

    assert (service.source_of(entry_id), service.based_on(entry_id)) == (SOURCE, None)
    assert (service.source_of(fork.id), service.based_on(fork.id)) == (None, SOURCE)
    assert (service.source_of(fork_of_fork.id), service.based_on(fork_of_fork.id)) == (None, SOURCE)
    assert service.based_on(plain.id) is None
    assert service.based_on("hb-zzzzzzzzzz") is None
    assert service.based_on("not-an-id") is None


def test_based_on_is_the_nearest_open_material(service, store):
    """An open material forked from another one (not something the import does, but the walk must stop at the
    first) credits its own source; its fork credits that one."""
    first = service.import_entry(SOURCE, "spell", spell()).entry_id
    other = replace(SOURCE, source_key="spells/other/x", document_title="Інша книга")
    second = service.import_entry(other, "spell", spell(name_uk="Інше")).entry_id
    store.entries[second].forked_from = first

    fork = service.fork(BOB, second)

    assert service.based_on(second) == SOURCE
    assert service.based_on(fork.id) == other


def test_based_on_stops_at_a_cycle_and_at_the_hop_limit(store, service):
    for entry_id, parent in (("hb-aaaaaaaaaa", "hb-bbbbbbbbbb"), ("hb-bbbbbbbbbb", "hb-aaaaaaaaaa")):
        store.create(HomebrewEntry(id=entry_id, author_sub=BOB, category="spell", draft=spell(), forked_from=parent))
    assert service.based_on("hb-aaaaaaaaaa") is None  # a cycle never made by the app: no loop, no credit

    imported = service.import_entry(SOURCE, "spell", spell()).entry_id
    parent = imported
    chain = []
    for i in range(MAX_FORK_HOPS + 1):
        entry_id = f"hb-chain{'abcdefghijklmnopqrstuvwxyz'[i]}aaaa"
        store.create(HomebrewEntry(id=entry_id, author_sub=BOB, category="spell", draft=spell(), forked_from=parent))
        chain.append(entry_id)
        parent = entry_id
    assert service.based_on(chain[MAX_FORK_HOPS - 1]) == SOURCE  # exactly MAX_FORK_HOPS steps away
    assert service.based_on(chain[MAX_FORK_HOPS]) is None  # one step too far


def test_fork_of_an_archived_imported_entry_is_refused(service, store):
    entry_id = service.import_entry(SOURCE, "spell", spell()).entry_id
    store.archive(entry_id, at(2026, 12, 1))

    with pytest.raises(ArchivedEntry):
        service.fork(BOB, entry_id)


def test_forking_another_users_entry_is_still_refused(service):
    entry = service.create("sub-alice", "spell", spell())
    service.set_sharing("sub-alice", entry.id, Visibility.PUBLIC, True)

    with pytest.raises(NotAuthor):
        service.fork(BOB, entry.id)


# --- over HTTP ---------------------------------------------------------------------------------------------------


class RecordingRenderer:
    """Draws nothing: remembers what each card would show."""

    def __init__(self) -> None:
        self.drawn: list = []

    def render(self, content) -> bytes:
        self.drawn.append(content)
        return b"PNG"


class World:
    def __init__(self) -> None:
        self.clock = FixedClock(at(2026, 11, 30))
        deps = fake_deps(self.clock)
        self.renderer = deps.card_renderer = RecordingRenderer()
        self.app = create_app(make_settings(), deps=deps)
        self.authoring: AuthoringService = self.app.state.authoring
        self.bob = self.client(BOB, "Богдан")
        self.anon = TestClient(self.app, base_url=BASE)

    def client(self, sub: str, name: str) -> TestClient:
        token = self.app.state.auth.sign_in(IdProfile(sub, name, None, f"sid-{sub}"), "id-token")
        client = TestClient(self.app, base_url=BASE)
        client.cookies.set("homebrew_session", token)
        return client

    def imported(self) -> str:
        return self.authoring.import_entry(SOURCE, "spell", spell()).entry_id


@pytest.fixture
def w() -> World:
    return World()


def forbidden(response) -> None:
    assert response.status_code == 403, response.text
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "forbidden"


def test_users_cannot_edit_archive_or_share_imported_entries(w: World) -> None:
    entry_id = w.imported()

    forbidden(w.bob.put(f"/api/v1/entries/{entry_id}/draft", json={"draft": spell().to_json(), "draft_rev": 1}))
    forbidden(w.bob.post(f"/api/v1/entries/{entry_id}/publish"))
    forbidden(w.bob.put(f"/api/v1/entries/{entry_id}/sharing", json={"visibility": "private", "show_author": False}))
    forbidden(w.bob.delete(f"/api/v1/entries/{entry_id}"))

    entry = w.authoring.record(entry_id).entry
    assert (entry.draft_rev, entry.latest_version, entry.visibility, entry.archived_at) == (
        1,
        1,
        Visibility.PUBLIC,
        None,
    )


def test_imported_entry_can_be_saved_and_forked(w: World) -> None:
    entry_id = w.imported()

    assert w.bob.post(f"/api/v1/library/{entry_id}").status_code == 204
    [item] = w.bob.get("/api/v1/library/me").json()["items"]
    assert (item["id"], item["origin"], item["available"], item["author_name"]) == (
        entry_id,
        "saved",
        True,
        OPEN_MATERIALS_NAME,
    )

    response = w.bob.post(f"/api/v1/entries/{entry_id}/fork")

    assert response.status_code == 201, response.text
    fork_id = response.json()["id"]
    draft = w.bob.get(f"/api/v1/entries/{fork_id}/draft").json()
    assert (draft["visibility"], draft["latest_version"]) == ("private", 0)


def test_api_entry_has_the_source_of_an_imported_entry(w: World) -> None:
    entry_id = w.imported()

    response = w.anon.get(f"/api/v1/entries/{entry_id}")

    assert response.status_code == 200
    assert response.json() == {
        "id": entry_id,
        "category": "spell",
        "author": {"name": OPEN_MATERIALS_NAME, "picture": None},
        "visibility": "public",
        "latest_version": 1,
        "versions": [1],
        "source": API_SOURCE,
        "based_on": None,  # it is the open material itself
    }


def test_api_entry_source_is_null_for_user_entries(w: World) -> None:
    response = w.bob.post("/api/v1/entries", json={"category": "spell", "draft": spell().to_json()})
    entry_id = response.json()["id"]

    body = w.bob.get(f"/api/v1/entries/{entry_id}").json()

    assert body["source"] is None
    assert body["based_on"] is None
    assert body["author"] == {"name": "Богдан", "picture": None}


def test_imported_entry_card_names_open_materials_and_credits_the_source(w: World) -> None:
    entry_id = w.imported()

    response = w.anon.get(f"/api/v1/entries/{entry_id}/versions/1/card.png")

    assert response.status_code == 200
    assert [(card.author, card.credit) for card in w.renderer.drawn] == [
        (OPEN_MATERIALS_NAME, "OGL-1.0a · Джерело: Deep Magic for 5th Edition, Kobold Press")
    ]


def test_a_published_fork_credits_what_it_is_based_on(w: World) -> None:
    entry_id = w.imported()
    fork_id = w.bob.post(f"/api/v1/entries/{entry_id}/fork").json()["id"]
    sharing = {"visibility": "public", "show_author": True}
    assert w.bob.put(f"/api/v1/entries/{fork_id}/sharing", json=sharing).status_code == 200
    assert w.bob.post(f"/api/v1/entries/{fork_id}/publish").json()["n"] == 1

    body = w.anon.get(f"/api/v1/entries/{fork_id}").json()
    w.anon.get(f"/api/v1/entries/{fork_id}/versions/1/card.png")

    assert (body["source"], body["based_on"]) == (None, API_SOURCE)
    assert body["author"] == {"name": "Богдан", "picture": None}
    fork_cards = [card for card in w.renderer.drawn if card.entry_id == fork_id]
    assert {(card.author, card.credit) for card in fork_cards} == {
        ("Богдан", "OGL-1.0a · На основі: Deep Magic for 5th Edition, Kobold Press")
    }


def test_a_changed_source_redraws_the_cards_with_the_new_credit(w: World) -> None:
    entry_id = w.imported()
    w.anon.get(f"/api/v1/entries/{entry_id}/versions/1/card.png")

    w.authoring.import_entry(replace(SOURCE, document_title="Deep Magic"), "spell", spell())  # no new version
    w.anon.get(f"/api/v1/entries/{entry_id}/versions/1/card.png")

    assert [card.credit for card in w.renderer.drawn][-1] == "OGL-1.0a · Джерело: Deep Magic, Kobold Press"


def test_a_user_entry_card_has_no_credit(w: World) -> None:
    entry_id = w.bob.post("/api/v1/entries", json={"category": "spell", "draft": spell().to_json()}).json()["id"]
    w.bob.post(f"/api/v1/entries/{entry_id}/publish")

    w.bob.get(f"/api/v1/entries/{entry_id}/versions/1/card.png")

    assert [card.credit for card in w.renderer.drawn] == [None]


def test_an_import_naming_an_unavailable_homebrew_spell_is_rejected(service, store):
    draft = fixture("subclass")
    spells = {"mode": "expanded", "by_level": {"1": [{"homebrew": "hb-aaaaaaaaaa"}]}}
    draft = replace(draft, data={**draft.data, "subclass_spells": spells})

    with pytest.raises(ImportRejected) as rejected:
        service.import_entry(replace(SOURCE, source_key="classes/toh/ash-domain"), "subclass", draft)

    assert [(p.path, p.code) for p in rejected.value.problems] == [
        ("data.subclass_spells.by_level.1", "subclass_spell_unavailable")
    ]
    assert store.entries == {}
