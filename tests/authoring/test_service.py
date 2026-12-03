import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from authoring.fakes import FixedClock, InMemoryEntryStore, RecordingBus, at

from homebrew.authoring.application.service import (
    MAX_DRAFT_BYTES,
    MAX_ENTRIES_CREATED_PER_DAY,
    MAX_ENTRIES_PER_AUTHOR,
    MAX_PUBLISHES_PER_DAY,
    AuthoringService,
)
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import EntryVersion, Visibility
from homebrew.authoring.domain.errors import (
    ArchivedEntry,
    CategoryLocked,
    DraftTooLarge,
    LimitReached,
    NotAuthor,
    NotFound,
    StaleDraft,
)
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.shared.events import (
    DraftEdited,
    EntryArchived,
    EntryCreated,
    EntryForked,
    SharingChanged,
    VersionPublished,
)

FIXTURES = Path(__file__).parent / "fixtures"
ALICE, BOB = "sub-alice", "sub-bob"


def fixture(category: str) -> Draft:
    return Draft.from_json(json.loads((FIXTURES / f"{category}.json").read_text(encoding="utf-8")))


def spell(**changes) -> Draft:
    return replace(fixture("spell"), **changes)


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


def test_publish_creates_v1_then_v2(service, store):
    entry = service.create(ALICE, "spell", spell())

    first = service.publish(ALICE, entry.id)
    service.edit(ALICE, entry.id, spell(name_uk="Новий ланцюг"), entry.draft_rev)
    second = service.publish(ALICE, entry.id)

    assert (first.n, first.changed, first.problems) == (1, True, [])
    assert (second.n, second.changed, second.problems) == (2, True, [])
    assert store.get(entry.id).latest_version == 2
    assert store.version(entry.id, 1).compendium["name_uk"] == "Іскристий ланцюг"
    assert store.version(entry.id, 2).compendium["name_uk"] == "Новий ланцюг"
    assert store.version(entry.id, 1).hash != store.version(entry.id, 2).hash


def test_publish_unchanged_is_noop(service, store, bus):
    entry = service.create(ALICE, "spell", spell())
    service.publish(ALICE, entry.id)

    again = service.publish(ALICE, entry.id)

    assert (again.n, again.changed, again.problems) == (1, False, [])
    assert store.get(entry.id).latest_version == 1
    assert len(store.versions[entry.id]) == 1
    assert len(bus.of(VersionPublished)) == 1


def test_publish_with_problems_creates_nothing(service, store, bus):
    entry = service.create(ALICE, "spell", spell(name_uk="  "))

    result = service.publish(ALICE, entry.id)

    assert result.changed is False
    assert [problem.path for problem in result.problems] == ["name_uk"]
    assert store.versions[entry.id] == []
    assert store.get(entry.id).latest_version == 0
    assert bus.of(VersionPublished) == []


def test_publish_refuses_an_incomplete_draft_with_one_problem_per_field(service, store):
    entry = service.create(ALICE, "spell", spell(data={**fixture("spell").data, "level": None, "school": None}))

    result = service.publish(ALICE, entry.id)

    assert result.changed is False
    assert [(problem.path, problem.message_uk) for problem in result.problems] == [
        ("data.level", "Заповніть поле «Рівень»"),
        ("data.school", "Заповніть поле «Школа»"),
    ]
    assert store.versions[entry.id] == []


def test_publish_lists_incompleteness_beside_contract_problems(service):
    entry = service.create(ALICE, "spell", spell(data={**fixture("spell").data, "level": None, "classes": ["Wizard"]}))

    result = service.publish(ALICE, entry.id)

    assert [problem.path for problem in result.problems] == ["data.level", "data.classes"]


def test_publish_reports_builder_errors_as_problems(service, store):
    draft = replace(fixture("class"), mechanics={**fixture("class").mechanics, "caster_progression": "weird"})
    entry = service.create(ALICE, "class", draft)

    result = service.publish(ALICE, entry.id)

    assert result.changed is False
    assert [problem.path for problem in result.problems] == ["draft"]
    assert store.versions[entry.id] == []


def test_an_over_long_draft_is_saved_whole_and_refused_on_publish(service, store):
    """Autosave never loses the author's text: the length limits stop publishing only, with the fields' problems."""
    entry = service.create(ALICE, "spell", spell())
    long_name = "я" * 135
    service.edit(ALICE, entry.id, spell(name_uk=long_name), entry.draft_rev)

    result = service.publish(ALICE, entry.id)

    assert store.get(entry.id).draft.name_uk == long_name
    assert result.changed is False
    assert [(problem.path, problem.message_uk) for problem in result.problems] == [
        ("name_uk", "Не довше 120 символів: зараз 135, скоротіть на 15")
    ]
    assert store.versions[entry.id] == []


def test_an_effect_over_the_contracts_limit_is_saved_whole_too(service, store):
    """The editor no longer cuts an effect's text at its cap: autosave keeps it, publishing names it."""
    note = {"id": "note-a", "type": "note", "place": "defenses", "text": "я" * 600}
    item = fixture("item")
    draft = replace(item, data={**item.data, "effects": {"format": 1, "grants": [note], "coverage": "partial"}})
    entry = service.create(ALICE, "item", fixture("item"))
    service.edit(ALICE, entry.id, draft, entry.draft_rev)

    result = service.publish(ALICE, entry.id)

    assert store.get(entry.id).draft.data["effects"]["grants"][0]["text"] == "я" * 600
    assert "data.effects.grants.0.text" in [problem.path for problem in result.problems]


def test_stale_draft_409(service):
    entry = service.create(ALICE, "spell", spell())
    rev = service.edit(ALICE, entry.id, spell(), entry.draft_rev)

    assert rev == entry.draft_rev + 1
    with pytest.raises(StaleDraft):
        service.edit(ALICE, entry.id, spell(), entry.draft_rev)


def test_only_author_edits(service):
    entry = service.create(ALICE, "spell", spell())

    with pytest.raises(NotAuthor):
        service.edit(BOB, entry.id, spell(), entry.draft_rev)
    with pytest.raises(NotAuthor):
        service.publish(BOB, entry.id)
    with pytest.raises(NotAuthor):
        service.set_sharing(BOB, entry.id, Visibility.PRIVATE, True)
    with pytest.raises(NotAuthor):
        service.archive(BOB, entry.id)
    with pytest.raises(NotAuthor):
        service.fork(BOB, entry.id)


def test_unknown_entry_is_not_found(service):
    with pytest.raises(NotFound):
        service.publish(ALICE, "hb-aaaaaaaaaa")


def create_over_days(service, clock, count: int, sub: str = ALICE) -> list:
    """`count` new entries, moving the clock a day on whenever today's creation cap is used up."""
    entries = []
    for i in range(count):
        if i and i % MAX_ENTRIES_CREATED_PER_DAY == 0:
            clock.current += timedelta(days=1)
        entries.append(service.create(sub, "spell", spell()))
    clock.current += timedelta(days=1)
    return entries


def test_entry_limit_200(service, clock):
    create_over_days(service, clock, MAX_ENTRIES_PER_AUTHOR)

    with pytest.raises(LimitReached):
        service.create(ALICE, "spell", spell())
    assert service.create(BOB, "spell", spell()).author_sub == BOB


def test_fork_counts_towards_entry_limit(service, clock):
    entry = create_over_days(service, clock, MAX_ENTRIES_PER_AUTHOR)[0]

    with pytest.raises(LimitReached):
        service.fork(ALICE, entry.id)


def test_create_limit_50_per_day(service, clock):
    clock.current = at(2026, 11, 30, 23, 59)
    for _ in range(MAX_ENTRIES_CREATED_PER_DAY):
        service.create(ALICE, "spell", spell())

    with pytest.raises(LimitReached, match=str(MAX_ENTRIES_CREATED_PER_DAY)):
        service.create(ALICE, "spell", spell())
    assert service.create(BOB, "spell", spell()).author_sub == BOB  # the cap is per author

    clock.current = at(2026, 12, 1, 0, 1)
    assert service.create(ALICE, "spell", spell()).author_sub == ALICE


def test_archived_entries_still_count_towards_the_day_cap(service, store):
    """Create-then-delete must not grow the database without bound: archiving keeps the row, so it keeps counting."""
    for _ in range(MAX_ENTRIES_CREATED_PER_DAY):
        entry = service.create(ALICE, "spell", spell())
        service.archive(ALICE, entry.id)

    with pytest.raises(LimitReached):
        service.create(ALICE, "spell", spell())
    assert len(store.entries) == MAX_ENTRIES_CREATED_PER_DAY  # archive is still a soft delete


def test_fork_counts_towards_the_day_cap(service):
    entry = service.create(ALICE, "spell", spell())
    for _ in range(MAX_ENTRIES_CREATED_PER_DAY - 1):
        service.fork(ALICE, entry.id)

    with pytest.raises(LimitReached):
        service.fork(ALICE, entry.id)


def test_new_entries_are_stamped_with_the_clock(service, clock):
    entry = service.create(ALICE, "spell", spell())
    clock.current = at(2026, 12, 2)

    assert entry.created_at == at(2026, 11, 30)
    assert service.fork(ALICE, entry.id).created_at == at(2026, 12, 2)


def test_publish_limit_50_per_day(service, clock):
    entry = service.create(ALICE, "spell", spell())
    clock.current = at(2026, 11, 30, 23, 59)
    for i in range(MAX_PUBLISHES_PER_DAY):
        service.edit(ALICE, entry.id, spell(name_uk=f"Ланцюг {i}"), 1 + i)
        assert service.publish(ALICE, entry.id).n == i + 1

    service.edit(ALICE, entry.id, spell(name_uk="Зайвий"), 1 + MAX_PUBLISHES_PER_DAY)
    with pytest.raises(LimitReached):
        service.publish(ALICE, entry.id)

    clock.current = at(2026, 12, 1, 0, 1)
    assert service.publish(ALICE, entry.id).n == MAX_PUBLISHES_PER_DAY + 1


def test_unchanged_publish_ignores_the_day_limit(service, store, clock):
    entry = service.create(ALICE, "spell", spell())
    service.publish(ALICE, entry.id)
    other = service.create(ALICE, "spell", spell())
    for i in range(MAX_PUBLISHES_PER_DAY):  # the rest of today's quota
        store.versions[other.id].append(EntryVersion(other.id, i + 1, {}, None, f"h{i}", clock.now()))

    assert service.publish(ALICE, entry.id).changed is False


def test_draft_size_limit(service):
    entry = service.create(ALICE, "spell", spell())
    huge = spell(text_uk="я" * MAX_DRAFT_BYTES)

    with pytest.raises(DraftTooLarge):
        service.create(ALICE, "spell", huge)
    with pytest.raises(DraftTooLarge):
        service.edit(ALICE, entry.id, huge, entry.draft_rev)


def test_draft_size_counts_utf8_bytes(service):
    # 140k Cyrillic letters: 140k characters, 280k bytes.
    with pytest.raises(DraftTooLarge):
        service.create(ALICE, "spell", spell(text_uk="я" * 140_000))


def test_publish_emits_version_published(service, bus):
    entry = service.create(ALICE, "spell", spell())

    service.publish(ALICE, entry.id)
    service.publish(ALICE, entry.id)  # unchanged: no second event

    events = bus.of(VersionPublished)
    assert [(e.entry_id, e.n, e.author_sub) for e in events] == [(entry.id, 1, ALICE)]


def test_no_event_when_the_store_fails(contract, clock, bus):
    class Broken(InMemoryEntryStore):
        def add_version(self, version):
            raise RuntimeError("db down")

    service = AuthoringService(Broken(), contract, clock, bus)
    entry = service.create(ALICE, "spell", spell())

    with pytest.raises(RuntimeError):
        service.publish(ALICE, entry.id)
    assert bus.of(VersionPublished) == []


def test_create_and_edit_events(service, bus):
    entry = service.create(ALICE, "spell", spell())
    rev = service.edit(ALICE, entry.id, spell(), entry.draft_rev)

    assert [(e.entry_id, e.author_sub, e.category) for e in bus.of(EntryCreated)] == [(entry.id, ALICE, "spell")]
    assert [(e.entry_id, e.draft_rev) for e in bus.of(DraftEdited)] == [(entry.id, rev)]


def test_new_entry_defaults(service):
    entry = service.create(ALICE, "spell", spell())

    assert entry.id.startswith("hb-") and len(entry.id) == 13
    assert (entry.visibility, entry.show_author) == (Visibility.LINK, True)
    assert (entry.draft_rev, entry.latest_version, entry.forked_from, entry.archived_at) == (1, 0, None, None)


def test_create_rejects_unknown_category(service):
    with pytest.raises(ValueError):
        service.create(ALICE, "monster", spell())


def test_set_sharing_publishes_sharing_changed(service, store, bus):
    entry = service.create(ALICE, "spell", spell())

    service.set_sharing(ALICE, entry.id, Visibility.PRIVATE, False)

    saved = store.get(entry.id)
    assert (saved.visibility, saved.show_author) == (Visibility.PRIVATE, False)
    assert [(e.entry_id, e.visibility, e.show_author) for e in bus.of(SharingChanged)] == [
        (entry.id, "private", False)
    ]


def test_archive_sets_archived_at_and_publishes(service, store, bus, clock):
    entry = service.create(ALICE, "spell", spell())

    service.archive(ALICE, entry.id)

    assert store.get(entry.id).archived_at == clock.now()
    assert [e.entry_id for e in bus.of(EntryArchived)] == [entry.id]


def test_archived_entry_is_read_only(service, store):
    entry = service.create(ALICE, "spell", spell())
    service.archive(ALICE, entry.id)

    with pytest.raises(ArchivedEntry):
        service.edit(ALICE, entry.id, spell(), entry.draft_rev)
    with pytest.raises(ArchivedEntry):
        service.publish(ALICE, entry.id)
    with pytest.raises(ArchivedEntry):
        service.set_sharing(ALICE, entry.id, Visibility.PRIVATE, True)
    with pytest.raises(ArchivedEntry):
        service.fork(ALICE, entry.id)
    assert store.versions[entry.id] == []


def test_archiving_twice_is_a_noop(service, store, bus, clock):
    entry = service.create(ALICE, "spell", spell())
    service.archive(ALICE, entry.id)
    first = store.get(entry.id).archived_at
    clock.current = at(2026, 12, 2)

    service.archive(ALICE, entry.id)

    assert store.get(entry.id).archived_at == first
    assert len(bus.of(EntryArchived)) == 1


def test_archiving_someone_elses_entry_is_refused_even_when_archived(service):
    entry = service.create(ALICE, "spell", spell())
    service.archive(ALICE, entry.id)

    with pytest.raises(NotAuthor):
        service.archive(BOB, entry.id)


def test_archived_entries_free_room_under_the_limit(service, clock):
    first = create_over_days(service, clock, MAX_ENTRIES_PER_AUTHOR)[0]
    with pytest.raises(LimitReached):
        service.create(ALICE, "spell", spell())

    service.archive(ALICE, first.id)

    assert service.create(ALICE, "spell", spell()).author_sub == ALICE


def test_fork_copies_the_current_draft(service, store, bus):
    entry = service.create(ALICE, "spell", spell())
    service.publish(ALICE, entry.id)
    service.edit(ALICE, entry.id, spell(name_uk="Правка"), entry.draft_rev)

    fork = service.fork(ALICE, entry.id)

    assert fork.id != entry.id
    assert (fork.forked_from, fork.author_sub, fork.category) == (entry.id, ALICE, "spell")
    assert (fork.draft_rev, fork.latest_version) == (1, 0)
    assert fork.draft.name_uk == "Правка"
    assert store.get(fork.id).forked_from == entry.id
    assert [(e.from_id, e.to_id) for e in bus.of(EntryForked)] == [(entry.id, fork.id)]


def test_category_is_locked_after_v1(service, store):
    entry = service.create(ALICE, "spell", spell())
    service.publish(ALICE, entry.id)

    published = store.get(entry.id)
    with pytest.raises(CategoryLocked):
        published.category = "feat"
    assert published.category == "spell"


def test_reassign_moves_entries(service, store):
    entry = service.create(ALICE, "spell", spell())

    service.reassign(ALICE, BOB)

    assert store.get(entry.id).author_sub == BOB


def test_publish_normalizes_data_key_order_and_owns_homebrew(service, store):
    draft = spell()
    reversed_data = dict(reversed(list(draft.data.items())))
    entry = service.create(ALICE, "spell", spell(data={**reversed_data, "homebrew": {"junk": 1}}))

    service.publish(ALICE, entry.id)

    data = store.version(entry.id, 1).compendium["data"]
    assert list(data) == list(draft.data)
    assert "homebrew" not in data


def test_latest_numbers_of_what_the_reader_may_read(service):
    shared = service.create(ALICE, "spell", spell())
    service.publish(ALICE, shared.id)
    service.edit(ALICE, shared.id, spell(name_uk="Друга"), shared.draft_rev)
    service.publish(ALICE, shared.id)
    hidden = service.create(ALICE, "spell", spell())
    service.publish(ALICE, hidden.id)
    service.set_sharing(ALICE, hidden.id, Visibility.PRIVATE, True)
    own = service.create(BOB, "spell", spell())
    service.publish(BOB, own.id)
    service.set_sharing(BOB, own.id, Visibility.PRIVATE, True)
    archived = service.create(ALICE, "spell", spell())
    service.publish(ALICE, archived.id)
    service.archive(ALICE, archived.id)
    unpublished = service.create(BOB, "spell", spell())

    ids = [shared.id, hidden.id, own.id, archived.id, unpublished.id, "hb-aaaaaaaaaa", "nope", shared.id]

    # Archived entries keep their last version (a character may have taken it), like `published_version`.
    assert service.latest_numbers(BOB, ids) == {shared.id: 2, own.id: 1, archived.id: 1}
    assert service.latest_numbers(ALICE, ids) == {shared.id: 2, hidden.id: 1, archived.id: 1}


# --- subclass spells naming homebrew spells (Review Focus 4) ----------------------


def subclass_naming(spell_id: str) -> Draft:
    draft = fixture("subclass")
    by_level = {"1": [{"name_en": "Bless"}], "3": [{"homebrew": spell_id}]}
    return replace(draft, data={**draft.data, "subclass_spells": {"mode": "prepared", "by_level": by_level}})


def a_spell(service, sub: str, visibility: Visibility = Visibility.PUBLIC, *, publish: bool = True) -> str:
    entry = service.create(sub, "spell", spell())
    if publish:
        service.publish(sub, entry.id)
    service.set_sharing(sub, entry.id, visibility, True)
    return entry.id


def test_subclass_spells_public_homebrew_spell_accepted(service, store):
    spell_id = a_spell(service, BOB)
    entry = service.create(ALICE, "subclass", subclass_naming(spell_id))

    result = service.publish(ALICE, entry.id)

    assert (result.n, result.changed, result.problems) == (1, True, [])
    by_level = store.version(entry.id, 1).compendium["data"]["subclass_spells"]["by_level"]
    assert by_level["3"] == [{"homebrew": spell_id}]


@pytest.mark.parametrize(
    "make",
    [
        pytest.param(lambda service: a_spell(service, ALICE, Visibility.PRIVATE), id="own-private"),
        pytest.param(lambda service: a_spell(service, BOB, Visibility.PRIVATE), id="others-private"),
        pytest.param(lambda service: a_spell(service, BOB, Visibility.LINK), id="by-link"),
        pytest.param(lambda service: a_spell(service, BOB, publish=False), id="unpublished"),
        pytest.param(lambda service: _archived(a_spell(service, BOB), service), id="archived"),
        pytest.param(lambda service: _published(service.create(BOB, "feat", fixture("feat")).id, service), id="feat"),
        pytest.param(lambda service: "hb-aaaaaaaaaa", id="unknown"),
    ],
)
def test_subclass_spells_private_homebrew_spell_refused(service, store, make):
    spell_id = make(service)
    entry = service.create(ALICE, "subclass", subclass_naming(spell_id))

    result = service.publish(ALICE, entry.id)

    assert (result.n, result.changed) == (0, False)
    assert [(p.path, p.code) for p in result.problems] == [
        ("data.subclass_spells.by_level.3", "subclass_spell_unavailable")
    ]
    assert spell_id in result.problems[0].message_uk
    assert store.latest(entry.id) is None


def test_a_spell_made_private_later_stops_the_next_publish(service):
    spell_id = a_spell(service, BOB)
    entry = service.create(ALICE, "subclass", subclass_naming(spell_id))
    assert service.publish(ALICE, entry.id).n == 1
    service.set_sharing(BOB, spell_id, Visibility.PRIVATE, True)
    service.edit(ALICE, entry.id, replace(subclass_naming(spell_id), name_uk="Інша назва"), entry.draft_rev)

    result = service.publish(ALICE, entry.id)

    assert result.n == 1
    assert [p.code for p in result.problems] == ["subclass_spell_unavailable"]


def _archived(entry_id: str, service) -> str:
    service.archive(BOB, entry_id)
    return entry_id


def _published(entry_id: str, service) -> str:
    service.publish(BOB, entry_id)
    service.set_sharing(BOB, entry_id, Visibility.PUBLIC, True)
    return entry_id
