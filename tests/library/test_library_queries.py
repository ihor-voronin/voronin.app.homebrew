"""The library's list paths over the real `AuthoringCatalog` (N1): built from authoring's summaries, so the number of
store calls stays the same whatever the number of own and saved entries, and no draft or version is loaded."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from authoring.fakes import Counting, FixedClock, InMemoryEntryStore, RecordingBus, at
from library.fakes import InMemoryLibraryStore

from homebrew.authoring.application.service import AuthoringService
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import Visibility
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.library.application.service import LibraryService
from homebrew.library.infrastructure.authoring_catalog import AuthoringCatalog
from homebrew.publishing.application.service import PublishingService

SPELL = Path(__file__).parents[1] / "authoring" / "fixtures" / "spell.json"
ALICE, BOB, CAROL = "sub-alice", "sub-bob", "sub-carol"
NAMES = {ALICE: "Аліса", BOB: "Богдан", CAROL: "Катерина"}


def spell(name: str) -> Draft:
    return replace(Draft.from_json(json.loads(SPELL.read_text(encoding="utf-8"))), name_uk=name)


class World:
    def __init__(self) -> None:
        self.entries = Counting(InMemoryEntryStore())
        self.saves = Counting(InMemoryLibraryStore())
        self.name_lookups: list[set[str]] = []
        contract = JsonFormatContract.load(repo_contract_dir())
        bus = RecordingBus()
        self.authoring = AuthoringService(self.entries, contract, FixedClock(at(2026, 11, 30)), bus)
        catalog = AuthoringCatalog(self.authoring, self.names)
        self.library = LibraryService(self.saves, catalog, bus, FixedClock(at(2026, 11, 30)))
        self.publishing = PublishingService(self.library, self.authoring, None)

    def names(self, subs) -> dict[str, str]:
        subs = set(subs)
        self.name_lookups.append(subs)
        return {sub: NAMES[sub] for sub in subs if sub in NAMES}

    def published(self, sub: str, name: str) -> str:
        entry = self.authoring.create(sub, "spell", spell(name))
        self.authoring.publish(sub, entry.id)
        return entry.id

    def reset(self) -> None:
        self.entries.calls.clear()
        self.saves.calls.clear()
        self.name_lookups.clear()


def fill(w: World, own: int, saved: int) -> tuple[list[str], list[str]]:
    mine = [w.published(BOB, f"Моє {n}") for n in range(own)]
    others = [w.published(ALICE if n % 2 else CAROL, f"Чуже {n}") for n in range(saved)]
    for entry_id in others:
        w.library.save(BOB, entry_id)
    return mine, others


@pytest.mark.parametrize(("own", "saved"), [(1, 1), (25, 30)])
def test_items_make_the_same_calls_whatever_the_size(own: int, saved: int) -> None:
    w = World()
    mine, others = fill(w, own, saved)
    w.reset()

    items = w.library.items(BOB)

    assert [item.entry_id for item in items] == sorted(mine) + sorted(others)  # all at one moment: by id
    assert dict(w.entries.calls) == {"summaries_by_author": 1, "summaries": 1}
    assert dict(w.saves.calls) == {"saved": 1}
    assert len(w.name_lookups) == 2  # own entries' author, saved entries' authors: one lookup each


def test_items_show_what_they_showed() -> None:
    w = World()
    own = w.published(BOB, "Моє")
    w.authoring.edit(BOB, own, spell("Моє змінене"), 1)  # the list names the published version
    hidden = w.published(ALICE, "Сховане")
    gone = w.published(CAROL, "Видалене")
    anonymous = w.published(ALICE, "Анонімне")
    for entry_id in (hidden, gone, anonymous):
        w.library.save(BOB, entry_id)
    w.authoring.set_sharing(ALICE, hidden, Visibility.PRIVATE, True)
    w.authoring.archive(CAROL, gone)
    w.authoring.set_sharing(ALICE, anonymous, Visibility.LINK, False)
    w.authoring.archive(BOB, w.published(BOB, "Моє видалене"))
    w.authoring.create(BOB, "spell", spell("Неопубліковане"))

    items = [(i.entry_id, i.name_uk, i.author_name, i.origin, i.available) for i in w.library.items(BOB)]

    assert items[0] == (own, "Моє", "Богдан", "created", True)
    assert sorted(items[1:]) == sorted([
        (hidden, "Сховане", "Аліса", "saved", False),
        (gone, "Видалене", "Катерина", "saved", False),
        (anonymous, "Анонімне", None, "saved", True),
    ])  # fmt: skip


def test_no_name_lookup_when_no_author_is_shown() -> None:
    w = World()
    entry_id = w.published(BOB, "Моє")
    w.authoring.set_sharing(BOB, entry_id, Visibility.LINK, False)
    w.reset()

    [item] = w.library.items(BOB)

    assert item.author_name is None
    assert w.name_lookups == []


@pytest.mark.parametrize(("own", "saved"), [(1, 1), (25, 30)])
def test_dnd_library_state_makes_the_same_calls_whatever_the_size(own: int, saved: int) -> None:
    w = World()
    fill(w, own, saved)
    w.reset()

    state = w.publishing.library_state(BOB)

    assert len(state.items) == own + saved
    # then 304 or the bodies; `credits`: the open materials' credit (sources and the fork walk), one connection
    assert dict(w.entries.calls) == {"summaries_by_author": 1, "summaries": 1, "credits": 1}
