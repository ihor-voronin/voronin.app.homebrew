"""No duplicate names among public species, subclasses and backgrounds (owner, 2026-12-01: «Заборонити збіг назв»),
and a public species or subclass only on a public homebrew parent: the rule (`name_clash`), where the service applies
it (publish while public, sharing made public, import), under the category's name lock, and the API's answers."""

import inspect
import json
import re
import threading
import time
from dataclasses import replace
from pathlib import Path

import pytest
from authoring.fakes import FixedClock, InMemoryEntryStore, RecordingBus, at
from fastapi.testclient import TestClient
from identity.identity_fakes import fake_deps, make_settings

from homebrew.authoring.application.service import NAME_TAKEN, PARENT_NOT_PUBLIC, AuthoringService, ImportRun
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import EntrySource, EntryVersion, Visibility, source_entry_id
from homebrew.authoring.domain.errors import ImportRejected, NameTaken, ParentNotPublic
from homebrew.authoring.domain.names import name_clash
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.identity.domain.user import IdProfile
from homebrew.main import create_app
from homebrew.shared.events import SharingChanged, VersionPublished

FIXTURES = Path(__file__).parent / "fixtures"
ALICE, BOB = "sub-alice", "sub-bob"
ME, OTHER = "hb-aaaaaaaaaa", "hb-bbbbbbbbbb"


def fixture(category: str, **changes) -> Draft:
    raw = json.loads((FIXTURES / f"{category}.json").read_text(encoding="utf-8"))
    return Draft.from_json({**raw, **changes})


def subspecies(ref: str, **changes) -> Draft:
    draft = fixture("species", name_uk="Глибинний інеєрод", name_en="Deep Frostborn", **changes)
    data = {**draft.data, "subrace_of": ref, "size": None, "speed": None}
    mechanics = {**draft.mechanics, "subrace_of": ref, "size": [], "speed": None}
    return replace(draft, data=data, mechanics=mechanics)


def source(key: str) -> EntrySource:
    return EntrySource(
        key, "toh", "Tome of Heroes", "Kobold Press", "A. Author", "5e-2014", "OGL-1.0a", "https://open5e.com/x"
    )


@pytest.fixture(scope="module")
def contract() -> JsonFormatContract:
    return JsonFormatContract.load(repo_contract_dir())


@pytest.fixture
def store() -> InMemoryEntryStore:
    return InMemoryEntryStore()


@pytest.fixture
def bus() -> RecordingBus:
    return RecordingBus()


@pytest.fixture
def service(store, contract, bus) -> AuthoringService:
    return AuthoringService(store, contract, FixedClock(at(2026, 12, 1)), bus)


def public(service: AuthoringService, sub: str, category: str, draft: Draft) -> str:
    """An entry published, then made public."""
    entry = service.create(sub, category, draft)
    assert service.publish(sub, entry.id).problems == []
    service.set_sharing(sub, entry.id, Visibility.PUBLIC, True)
    return entry.id


# --- the rule ------------------------------------------------------------------------


def test_a_name_dnd_shows_is_taken():
    taken = name_clash("species", ME, "Мінотавр", "Bull-kin", [])

    assert (taken.name, taken.clash, taken.path) == ("Мінотавр", "dnd", "name_uk")
    assert "«Мінотавр»" in str(taken)


def test_an_english_only_dnd_name_clashes_with_an_equal_ukrainian_name():
    """dnd shows `name_en` where it has no Ukrainian name (Aetherborn): that is the name a player sees."""
    taken = name_clash("species", ME, "Aetherborn", None, [])

    assert (taken.name, taken.clash) == ("Aetherborn", "dnd")


def test_names_are_compared_normalised():
    assert name_clash("species", ME, "  мінотавр ", None, []) is not None
    assert name_clash("subclass", ME, "Аберантний  РОЗУМ", None, []) is not None
    assert name_clash("species", ME, "Мінотавр-воїн", None, []) is None


def test_an_english_name_equal_to_dnds_is_taken():
    """dnd shows «Українська (English)»: its English names are seen too (Halfling has a Ukrainian name)."""
    taken = name_clash("species", ME, "Степовий народ", "halfling", [])

    assert (taken.name, taken.clash, taken.path) == ("halfling", "dnd", "name_en")


def test_an_english_name_left_blank_is_built_as_the_ukrainian_one_and_reported_on_it():
    taken = name_clash("species", ME, "Halfling", "Halfling", [])

    assert (taken.clash, taken.path) == ("dnd", "name_uk")


def test_names_of_the_category_only():
    assert name_clash("species", ME, "Аберантний розум", None, []) is None  # a dnd subclass
    assert name_clash("subclass", ME, "Мінотавр", None, []) is None
    assert name_clash("feat", ME, "Мінотавр", None, []) is None


def test_other_public_entries_names():
    others = [(OTHER, "Інеєрод", "Frostborn"), ("hb-cccccccccc", "Вогнерід", None)]

    by_uk = name_clash("species", ME, "ІНЕЄРОД", "Snowborn", others)
    by_en = name_clash("species", ME, "Сніговик", "frostborn", others)

    assert (by_uk.name, by_uk.clash, by_uk.path) == ("ІНЕЄРОД", OTHER, "name_uk")
    assert (by_en.name, by_en.clash, by_en.path) == ("frostborn", OTHER, "name_en")
    assert name_clash("species", ME, "Сніговик", None, others) is None  # no English names: none compared
    assert name_clash("species", ME, "Сніговик", " ", others) is None


def test_an_entry_never_clashes_with_itself():
    assert name_clash("species", ME, "Інеєрод", "Frostborn", [(ME, "Інеєрод", "Frostborn")]) is None


# --- the service -------------------------------------------------------------------


def test_publish_while_public_refuses_a_dnd_name(service, store, bus):
    entry = service.create(ALICE, "species", fixture("species", name_uk="Мінотавр"))
    service.set_sharing(ALICE, entry.id, Visibility.PUBLIC, True)  # nothing published: nothing to check yet

    with pytest.raises(NameTaken) as refused:
        service.publish(ALICE, entry.id)

    assert (refused.value.name, refused.value.clash) == ("Мінотавр", "dnd")
    assert store.latest(entry.id) is None
    assert bus.of(VersionPublished) == []


def test_publish_by_link_is_not_checked(service, store):
    entry = service.create(ALICE, "species", fixture("species", name_uk="Мінотавр"))

    assert service.publish(ALICE, entry.id).n == 1  # link: dnd lists only public entries
    service.set_sharing(ALICE, entry.id, Visibility.PRIVATE, True)
    assert store.get(entry.id).visibility is Visibility.PRIVATE


def test_set_sharing_link_to_public_refused_on_a_clash(service, store, bus):
    public(service, BOB, "species", fixture("species"))
    entry = service.create(ALICE, "species", fixture("species", name_en="Snowborn"))
    assert service.publish(ALICE, entry.id).n == 1
    shared = len(bus.of(SharingChanged))

    with pytest.raises(NameTaken) as refused:
        service.set_sharing(ALICE, entry.id, Visibility.PUBLIC, True)

    assert refused.value.name == "Інеєрод"
    assert store.get(entry.id).visibility is Visibility.LINK
    assert len(bus.of(SharingChanged)) == shared


def test_a_clash_on_the_english_name_with_a_public_entry(service):
    public(service, BOB, "subclass", fixture("subclass"))
    entry = service.create(ALICE, "subclass", fixture("subclass", name_uk="Щитоносець"))
    service.publish(ALICE, entry.id)

    with pytest.raises(NameTaken) as refused:
        service.set_sharing(ALICE, entry.id, Visibility.PUBLIC, True)

    assert (refused.value.name, refused.value.path) == ("Shield Master", "name_en")


def test_only_public_published_live_entries_take_a_name(service):
    for visibility in (Visibility.PRIVATE, Visibility.LINK):
        other = service.create(BOB, "species", fixture("species"))
        service.publish(BOB, other.id)
        service.set_sharing(BOB, other.id, visibility, True)
    unpublished = service.create(BOB, "species", fixture("species"))
    service.set_sharing(BOB, unpublished.id, Visibility.PUBLIC, True)
    archived = public(service, BOB, "species", fixture("species"))
    service.archive(BOB, archived)

    assert public(service, ALICE, "species", fixture("species"))


def test_republishing_ones_own_public_entry_never_clashes_with_itself(service, store):
    entry_id = public(service, ALICE, "species", fixture("species"))
    service.edit(ALICE, entry_id, fixture("species", text_uk="Інший опис."), store.get(entry_id).draft_rev)

    assert service.publish(ALICE, entry_id).n == 2


def test_an_entry_already_public_keeps_its_name_until_its_next_publish(service, store):
    """A clash made before the rule (or by a dnd re-pin) stays until the author publishes again."""
    first = public(service, BOB, "species", fixture("species"))
    entry_id = public(service, ALICE, "species", fixture("species", name_uk="Інший", name_en="Other"))
    renamed = {**store.latest(entry_id).compendium, "name_uk": "Інеєрод"}
    store.versions[entry_id][-1] = replace(store.latest(entry_id), compendium=renamed)

    service.set_sharing(ALICE, entry_id, Visibility.PUBLIC, False)  # still public: not checked

    service.edit(ALICE, entry_id, fixture("species", text_uk="Інший опис."), store.get(entry_id).draft_rev)
    with pytest.raises(NameTaken) as refused:
        service.publish(ALICE, entry_id)
    assert refused.value.clash == first


def test_other_categories_are_not_checked(service, store):
    spell = json.loads((FIXTURES / "spell.json").read_text(encoding="utf-8"))
    for sub in (ALICE, BOB):
        public(service, sub, "spell", Draft.from_json(spell))
    assert store.names_held == []


def test_import_of_a_clashing_name_is_rejected_with_the_reason(service, store):
    first = service.import_entry(source("species/toh/a"), "species", fixture("species"))

    with pytest.raises(ImportRejected) as rejected:
        service.import_entry(source("species/toh/b"), "species", fixture("species", name_en="Snowborn"))
    with pytest.raises(ImportRejected):
        service.import_entry(source("species/toh/b"), "species", fixture("species"), dry_run=True)

    [problem] = rejected.value.problems
    assert (problem.path, problem.code) == ("name_uk", NAME_TAKEN)
    assert f"«Інеєрод» уже є у відкритому записі {first.entry_id}" in str(rejected.value)
    assert store.get(source_entry_id("species/toh/b")) is None


def test_an_imported_entry_updated_into_a_clash_is_rejected(service, store):
    service.import_entry(source("species/toh/a"), "species", fixture("species"))
    other = service.import_entry(
        source("species/toh/b"), "species", fixture("species", name_uk="Інший", name_en="Other")
    )

    with pytest.raises(ImportRejected):
        service.import_entry(source("species/toh/b"), "species", fixture("species", name_en="Snowborn"))

    assert store.get(other.entry_id).draft.name_uk == "Інший"
    assert store.latest(other.entry_id).n == 1


def test_import_of_a_dnd_name_is_rejected(service):
    with pytest.raises(ImportRejected) as rejected:
        service.import_entry(source("species/toh/m"), "species", fixture("species", name_uk="Мінотавр"))

    assert [(p.path, p.code) for p in rejected.value.problems] == [("name_uk", NAME_TAKEN)]


# --- backgrounds: one Ukrainian name each in dnd's wizard ------------------------------


def test_a_background_named_as_dnds_is_taken():
    taken = name_clash("background", ME, "Послушник", "Monk's Aide", [])

    assert (taken.name, taken.clash, taken.path) == ("Послушник", "dnd", "name_uk")
    assert name_clash("background", ME, "Нічний перевізник", "Sage", []).path == "name_en"


def test_an_a5e_background_renamed_with_its_mark_is_free():
    assert name_clash("background", ME, "Послушник (A5E)", "Acolyte (A5E)", []) is None


def test_two_public_backgrounds_never_share_a_name(service, store):
    first = public(service, BOB, "background", fixture("background"))
    entry = service.create(ALICE, "background", fixture("background", name_en="Night Boatman"))
    assert service.publish(ALICE, entry.id).n == 1

    with pytest.raises(NameTaken) as refused:
        service.set_sharing(ALICE, entry.id, Visibility.PUBLIC, True)

    assert (refused.value.name, refused.value.clash) == ("Нічний перевізник", first)
    assert store.names_held == []


def test_import_of_a_background_named_as_another_is_rejected(service):
    service.import_entry(source("background/toh/a"), "background", fixture("background"))

    with pytest.raises(ImportRejected) as rejected:
        service.import_entry(source("background/toh/b"), "background", fixture("background", name_en="Night Boatman"))

    assert [(p.path, p.code) for p in rejected.value.problems] == [("name_uk", NAME_TAKEN)]


def test_a_dry_run_sees_its_own_earlier_backgrounds_names(service):
    run = ImportRun()
    service.import_entry(source("background/toh/a"), "background", fixture("background"), dry_run=True, run=run)

    with pytest.raises(ImportRejected) as rejected:
        service.import_entry(
            source("background/toh/b"),
            "background",
            fixture("background", name_en="Night Boatman"),
            dry_run=True,
            run=run,
        )

    assert [(p.path, p.code) for p in rejected.value.problems] == [("name_uk", NAME_TAKEN)]


# --- the parent must be public --------------------------------------------------------


def test_a_public_subspecies_needs_a_public_parent(service, store):
    parent = service.create(ALICE, "species", fixture("species"))
    service.publish(ALICE, parent.id)
    service.set_sharing(ALICE, parent.id, Visibility.PRIVATE, True)
    ref = f"homebrew/species/{parent.id}"
    entry = service.create(ALICE, "species", subspecies(ref))
    assert service.publish(ALICE, entry.id).n == 1  # by link, on one's own private parent: allowed

    with pytest.raises(ParentNotPublic) as refused:
        service.set_sharing(ALICE, entry.id, Visibility.PUBLIC, True)

    [problem] = refused.value.problems
    assert (problem.path, problem.code) == ("data.subrace_of", PARENT_NOT_PUBLIC)
    assert parent.id in problem.message_uk
    assert store.get(entry.id).visibility is Visibility.LINK

    service.set_sharing(ALICE, parent.id, Visibility.PUBLIC, True)
    service.set_sharing(ALICE, entry.id, Visibility.PUBLIC, True)
    assert store.get(entry.id).visibility is Visibility.PUBLIC


def test_publish_while_public_needs_a_public_parent(service, store):
    parent = service.create(ALICE, "species", fixture("species"))
    service.publish(ALICE, parent.id)
    entry = service.create(ALICE, "species", subspecies(f"homebrew/species/{parent.id}"))
    service.set_sharing(ALICE, entry.id, Visibility.PUBLIC, True)

    result = service.publish(ALICE, entry.id)

    assert (result.n, result.changed) == (0, False)
    assert [(p.path, p.code) for p in result.problems] == [("data.subrace_of", PARENT_NOT_PUBLIC)]
    assert store.latest(entry.id) is None


def test_a_public_subclass_needs_its_homebrew_class_public(service):
    klass = service.create(ALICE, "class", fixture("class"))
    service.publish(ALICE, klass.id)  # by link
    entry = service.create(
        ALICE, "subclass", fixture("subclass", data={"class": f"homebrew/class/{klass.id}", "level": 3})
    )
    assert service.publish(ALICE, entry.id).problems == []

    with pytest.raises(ParentNotPublic) as refused:
        service.set_sharing(ALICE, entry.id, Visibility.PUBLIC, True)

    assert [(p.path, p.code) for p in refused.value.problems] == [("data.class", PARENT_NOT_PUBLIC)]
    service.set_sharing(ALICE, klass.id, Visibility.PUBLIC, True)
    service.set_sharing(ALICE, entry.id, Visibility.PUBLIC, True)


def test_dnd_parents_need_nothing(service):
    assert public(service, ALICE, "species", subspecies("halfling"))
    assert public(service, ALICE, "subclass", fixture("subclass"))


def test_an_import_on_a_parent_that_is_not_public_is_rejected(service):
    klass = service.create(ALICE, "class", fixture("class"))
    service.publish(ALICE, klass.id)
    draft = fixture("subclass", data={"class": f"homebrew/class/{klass.id}", "level": 3})

    with pytest.raises(ImportRejected) as rejected:
        service.import_entry(source("classes/toh/x"), "subclass", draft)

    assert [(p.path, p.code) for p in rejected.value.problems] == [("data.class", PARENT_NOT_PUBLIC)]


# --- the lock (Review Focus 2) -------------------------------------------------------------


class Watching(InMemoryEntryStore):
    """Records, per call that reads the names or makes an entry public, whether the name lock was held; and gives a
    concurrent publish time to read the same names before either writes."""

    def __init__(self) -> None:
        super().__init__()
        self.held: list[tuple[str, bool]] = []

    def public_names(self, category: str):
        names = super().public_names(category)
        self.held.append(("public_names", category in self.names_held))
        time.sleep(0.05)
        return names

    def add_version(self, version: EntryVersion) -> None:
        self.held.append(("add_version", bool(self.names_held)))
        super().add_version(version)

    def set_sharing(self, entry_id: str, visibility: Visibility, show_author: bool) -> None:
        self.held.append(("set_sharing", bool(self.names_held)))
        super().set_sharing(entry_id, visibility, show_author)


@pytest.mark.parametrize("category", ["species", "background"])
def test_the_check_and_the_change_run_under_the_name_lock(contract, category):
    store = Watching()
    service = AuthoringService(store, contract, FixedClock(at(2026, 12, 1)), RecordingBus())
    entry = service.create(ALICE, category, fixture(category))
    service.publish(ALICE, entry.id)  # by link: under the lock all the same (its visibility is read there)
    service.set_sharing(ALICE, entry.id, Visibility.PUBLIC, True)
    service.edit(ALICE, entry.id, fixture(category, text_uk="Інший опис."), store.get(entry.id).draft_rev)
    service.publish(ALICE, entry.id)
    service.import_entry(source(f"{category}/toh/x"), category, fixture(category, name_uk="Інший", name_en="Other"))

    assert store.held == [
        ("add_version", True),
        ("public_names", True),
        ("set_sharing", True),
        ("public_names", True),
        ("add_version", True),
        ("public_names", True),
        ("add_version", True),
    ]


def test_two_concurrent_publishes_of_one_name_one_refused(contract):
    store = Watching()
    service = AuthoringService(store, contract, FixedClock(at(2026, 12, 1)), RecordingBus())
    ids = []
    for sub in (ALICE, BOB):
        entry = service.create(sub, "species", fixture("species"))
        service.set_sharing(sub, entry.id, Visibility.PUBLIC, True)
        ids.append((sub, entry.id))
    outcomes: list[object] = []

    def publish(sub: str, entry_id: str) -> None:
        try:
            outcomes.append(service.publish(sub, entry_id).n)
        except NameTaken as taken:
            outcomes.append(taken)

    threads = [threading.Thread(target=publish, args=pair) for pair in ids]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(type(outcome).__name__ for outcome in outcomes) == ["NameTaken", "int"]
    assert len(service.public_entries()) == 1


# --- the API -------------------------------------------------------------------------


BASE = "https://testserver"


class World:
    def __init__(self) -> None:
        self.deps = fake_deps(FixedClock(at(2026, 12, 1)))
        self.app = create_app(make_settings(), deps=self.deps)
        self.alice = self.client(ALICE, "Аліса")
        self.bob = self.client(BOB, "Богдан")

    def client(self, sub: str, name: str) -> TestClient:
        token = self.app.state.auth.sign_in(IdProfile(sub, name, None, f"sid-{sub}"), "id-token")
        client = TestClient(self.app, base_url=BASE)
        client.cookies.set("homebrew_session", token)
        return client

    def entry(self, client: TestClient, category: str, draft: Draft, *, visibility: str | None = None) -> str:
        entry_id = client.post("/api/v1/entries", json={"category": category, "draft": draft.to_json()}).json()["id"]
        assert client.post(f"/api/v1/entries/{entry_id}/publish").status_code == 200
        if visibility:
            sharing = {"visibility": visibility, "show_author": True}
            assert client.put(f"/api/v1/entries/{entry_id}/sharing", json=sharing).status_code == 200
        return entry_id


def test_api_answers_a_taken_name_409():
    w = World()
    other = w.entry(w.bob, "species", fixture("species"), visibility="public")
    entry_id = w.entry(w.alice, "species", fixture("species", name_en="Snowborn"))

    response = w.alice.put(f"/api/v1/entries/{entry_id}/sharing", json={"visibility": "public", "show_author": True})

    assert response.status_code == 409
    body = response.json()
    assert (body["code"], body["name"], body["clash"]) == ("name_taken", "Інеєрод", other)
    assert [(p["path"], p["code"]) for p in body["problems"]] == [("name_uk", "name_taken")]
    assert "Інеєрод" in body["problems"][0]["message"]


def test_api_publish_while_public_with_a_dnd_name_409():
    w = World()
    draft = fixture("species", name_uk="Мінотавр")
    entry_id = w.alice.post("/api/v1/entries", json={"category": "species", "draft": draft.to_json()}).json()["id"]
    w.alice.put(f"/api/v1/entries/{entry_id}/sharing", json={"visibility": "public", "show_author": True})

    response = w.alice.post(f"/api/v1/entries/{entry_id}/publish")

    assert response.status_code == 409
    assert (response.json()["code"], response.json()["clash"]) == ("name_taken", "dnd")


def test_api_answers_a_parent_not_public_409():
    w = World()
    parent = w.entry(w.alice, "species", fixture("species"))
    entry_id = w.entry(w.alice, "species", subspecies(f"homebrew/species/{parent}"))

    response = w.alice.put(f"/api/v1/entries/{entry_id}/sharing", json={"visibility": "public", "show_author": True})

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "parent_not_public"
    assert [(p["path"], p["code"]) for p in body["problems"]] == [("data.subrace_of", "parent_not_public")]


def test_the_service_names_every_named_category_where_backgrounds_take_the_same_paths():
    """Backgrounds take the name lock, `_names`, `_going_public` and `_check_made_public` like species and subclasses
    (wave 3): the service's docs say «species or subclass» only of a parent (a background has none)."""
    source = Path(inspect.getsourcefile(AuthoringService) or "").read_text(encoding="utf-8")
    stale = [line.strip() for line in source.splitlines() if re.search(r"species'? or subclass", line)]
    assert [line for line in stale if "parent" not in line] == []
