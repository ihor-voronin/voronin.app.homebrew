"""One seeded catalog and what each kind filter finds in it (plan 2026-12-02-catalog-facets, Task 1): the in-memory
store (`test_catalog_service`) and PostgreSQL (`integration/test_postgres_catalog`) run the very same cases, so the
two stores cannot drift apart. Task 2's derived facets (a spell's `cast`, a background's `skills`, a feat's
`abilities`, a species' `darkvision`) are seeded as a read writes them. Task 3's `author` (a public handle, decision
D3) finds only the rows that show their author: Alice hides one of hers, Carol all of hers. A handle is random, made by
the store: a case names the author by `sub`, and `resolved` puts in the handle the store's search showed for them
(`author_handles`), or `UNKNOWN_HANDLE` when it showed none."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from homebrew.catalog.domain.authors import HANDLE
from homebrew.catalog.domain.catalog import CatalogEntry
from homebrew.shared.system_authors import OPEN_MATERIALS_SUB

ALICE = "sub-alice"
#: An author who hides their name on every entry.
CAROL = "sub-carol"
DAY = datetime(2026, 11, 1, tzinfo=UTC)


@dataclass(frozen=True)
class Seeded:
    name: str
    category: str
    facets: dict
    author: str = ALICE
    system: str | None = None
    #: The entry's `show_author`.
    show: bool = True


SEEDED = [
    Seeded(
        "Вогняна куля",
        "spell",
        {
            "level": 3,
            "school": "evocation",
            "classes": ["sorcerer", "wizard"],
            "ritual": False,
            "concentration": False,
            "cast": "action",
        },
        OPEN_MATERIALS_SUB,
        "5e-2014",
    ),
    Seeded(
        "Виявлення магії",
        "spell",
        {
            "level": 1,
            "school": "divination",
            "classes": ["bard", "wizard"],
            "ritual": True,
            "concentration": True,
            "cast": "action",
        },
        OPEN_MATERIALS_SUB,
        "a5e",
    ),
    Seeded(
        "Моя іскра",
        "spell",
        {"level": 1, "school": "evocation", "ritual": False, "concentration": True, "cast": "bonus"},
    ),
    Seeded("Перстень захисту", "item", {"rarity": "rare", "type": "ring"}, OPEN_MATERIALS_SUB, "5e-2024"),
    Seeded("Лати світанку", "item", {"rarity": "uncommon", "type": "armor"}),
    Seeded("Шлях берсерка", "subclass", {"class": "barbarian"}, OPEN_MATERIALS_SUB, "5e-2014"),
    Seeded("Мисливець тіней", "subclass", {"class": "homebrew/class/hb-aaaaaaaaaa", "format": 2}),
    Seeded(
        "Ельф",
        "species",
        {"subrace": "base", "size": "medium", "speed": 30, "darkvision": True},
        OPEN_MATERIALS_SUB,
        "5e-2014",
    ),
    Seeded("Лісовий ельф", "species", {"subrace_of": "elf", "subrace": "sub", "speed": 35, "darkvision": False}),
    Seeded("Важкоброньований", "feat", {"prerequisite": True, "abilities": ["str"]}, OPEN_MATERIALS_SUB, "5e-2014"),
    Seeded("Пильний", "feat", {"prerequisite": False, "abilities": []}),
    Seeded("Агонізуючий вибух", "optionalfeature", {"feature_type": ["eldritch invocation"]}),
    Seeded("Оборона", "optionalfeature", {"feature_type": ["fighting style", "maneuver"]}),
    Seeded("Мудрець", "background", {"skills": ["arcana", "history"]}, OPEN_MATERIALS_SUB, "5e-2014"),
    Seeded("Нічний перевізник", "background", {"skills": ["insight", "stealth"]}),
    Seeded("Тіньовий клинок", "class", {}, show=False),
    Seeded("Мовчазний орден", "class", {}, CAROL, show=False),
]


def seeded_rows() -> list[CatalogEntry]:
    """The seeded catalog: the n-th row published on day n (newest first: the last one), ids `hb-aaaaaaaaaa`…"""
    return [
        CatalogEntry(
            entry_id="hb-" + chr(ord("a") + n) * 10,
            category=seeded.category,
            name_uk=seeded.name,
            name_en=None,
            facets=dict(seeded.facets),
            author_sub=seeded.author,
            show_author=seeded.show,
            latest_version=1,
            published_at=DAY + timedelta(days=n),
            game_system=seeded.system,
        )
        for n, seeded in enumerate(SEEDED)
    ]


def newest_first(*names: str) -> list[str]:
    order = [seeded.name for seeded in reversed(SEEDED)]
    return sorted(names, key=order.index)


OPEN = [seeded.name for seeded in SEEDED if seeded.author == OPEN_MATERIALS_SUB]
PLAYERS = [seeded.name for seeded in SEEDED if seeded.author != OPEN_MATERIALS_SUB]

#: A well-shaped handle no store gives in these tests (`new_handle` is random: 1 in 2⁵⁰).
UNKNOWN_HANDLE = "aaaaaaaaaaa"


def author_handles(items: list[CatalogEntry]) -> dict[str, str]:
    """`sub` → the handle a search of the whole seeded catalog showed for that author. Only the authors with a row
    that shows them have one (Carol has none), each a distinct well-shaped token unrelated to the `sub`, the same on
    every row of theirs."""
    found: dict[str, set[str]] = {}
    for row in items:
        assert (row.author_handle is not None) == row.show_author, row
        if row.author_handle is not None:
            found.setdefault(row.author_sub, set()).add(row.author_handle)
    handles = {sub: next(iter(made)) for sub, made in found.items() if len(made) == 1}
    assert handles.keys() == found.keys() == {ALICE, OPEN_MATERIALS_SUB}, found
    assert len(set(handles.values())) == len(handles)
    assert all(HANDLE.fullmatch(handle) and sub not in handle for sub, handle in handles.items())
    return handles


def resolved(query: dict, handles: dict[str, str]) -> dict:
    """The case's query with its `author` (a `sub`, or already a handle) made the handle the store gave them."""
    author = query.get("author")
    if not author or HANDLE.fullmatch(author):
        return query
    return query | {"author": handles.get(author, UNKNOWN_HANDLE)}


#: A `CatalogQuery`'s fields → what it finds, newest first.
CASES: list[tuple[dict, list[str]]] = [
    ({"kind": "spell", "school": "evocation"}, ["Моя іскра", "Вогняна куля"]),
    ({"kind": "spell", "school": "illusion"}, []),
    ({"kind": "spell", "classes": "wizard"}, ["Виявлення магії", "Вогняна куля"]),
    ({"kind": "spell", "classes": "bard"}, ["Виявлення магії"]),
    ({"kind": "spell", "ritual": True}, ["Виявлення магії"]),
    ({"kind": "spell", "ritual": False}, ["Моя іскра", "Вогняна куля"]),
    ({"kind": "spell", "concentration": True, "school": "evocation"}, ["Моя іскра"]),
    ({"kind": "spell", "concentration": False}, ["Вогняна куля"]),
    ({"kind": "item", "item_type": "ring"}, ["Перстень захисту"]),
    ({"kind": "item", "item_type": "wand"}, []),
    ({"kind": "subclass", "parent_class": "barbarian"}, ["Шлях берсерка"]),
    ({"kind": "subclass", "parent_class": "homebrew/class/hb-aaaaaaaaaa"}, ["Мисливець тіней"]),
    ({"kind": "species", "subrace": "base"}, ["Ельф"]),
    ({"kind": "species", "subrace": "sub"}, ["Лісовий ельф"]),
    ({"kind": "species", "size": "medium"}, ["Ельф"]),
    ({"kind": "species", "size": "small"}, []),
    ({"kind": "species", "speed": 35}, ["Лісовий ельф"]),
    ({"kind": "species", "speed": 30, "subrace": "sub"}, []),
    ({"kind": "feat", "prerequisite": True}, ["Важкоброньований"]),
    ({"kind": "feat", "prerequisite": False}, ["Пильний"]),
    ({"kind": "optionalfeature", "feature_type": "maneuver"}, ["Оборона"]),
    ({"kind": "optionalfeature", "feature_type": "eldritch invocation"}, ["Агонізуючий вибух"]),
    ({"source": "open"}, newest_first(*OPEN)),
    ({"source": "players"}, newest_first(*PLAYERS)),
    ({"system": "5e-2014"}, newest_first(*(s.name for s in SEEDED if s.system in {None, "5e-2014"}))),
    ({"system": "a5e"}, ["Виявлення магії"]),
    ({"system": "5e-2024", "kind": "item"}, ["Перстень захисту"]),
    ({"system": "5e-2024", "kind": "spell"}, []),
    ({"source": "players", "system": "5e-2014", "kind": "item"}, ["Лати світанку"]),
    ({"source": "open", "kind": "spell", "classes": "wizard", "level": 3}, ["Вогняна куля"]),
    ({"source": "homebrew"}, []),  # a value neither store knows matches nothing (the API refuses it first)
    ({"kind": "spell", "cast": "action"}, ["Виявлення магії", "Вогняна куля"]),
    ({"kind": "spell", "cast": "bonus"}, ["Моя іскра"]),
    ({"kind": "spell", "cast": "reaction"}, []),
    ({"kind": "spell", "cast": "action", "ritual": True}, ["Виявлення магії"]),
    ({"kind": "background", "skill": "history"}, ["Мудрець"]),
    ({"kind": "background", "skill": "stealth"}, ["Нічний перевізник"]),
    ({"kind": "background", "skill": "medicine"}, []),
    ({"kind": "background", "skill": "insight", "source": "open"}, []),
    ({"kind": "feat", "ability": "str"}, ["Важкоброньований"]),
    ({"kind": "feat", "ability": "dex"}, []),
    ({"kind": "feat", "ability": "str", "prerequisite": False}, []),
    ({"kind": "species", "darkvision": True}, ["Ельф"]),
    ({"kind": "species", "darkvision": False}, ["Лісовий ельф"]),
    ({"kind": "species", "darkvision": True, "subrace": "sub"}, []),
    # Alice's shown entries (not her hidden class); Carol hides all of hers; an unknown handle finds nothing
    ({"author": ALICE}, newest_first(*(s.name for s in SEEDED if s.author == ALICE and s.show))),
    ({"author": ALICE, "kind": "class"}, []),
    ({"author": ALICE, "kind": "spell", "cast": "bonus"}, ["Моя іскра"]),
    ({"author": ALICE, "source": "open"}, []),
    ({"author": CAROL}, []),
    ({"author": CAROL, "kind": "class"}, []),
    ({"author": OPEN_MATERIALS_SUB, "kind": "spell"}, ["Виявлення магії", "Вогняна куля"]),
    ({"author": "sub-nobody"}, []),
    ({"author": UNKNOWN_HANDLE}, []),
    ({"kind": "class"}, ["Мовчазний орден", "Тіньовий клинок"]),  # hidden authors' entries are listed, unnamed
]
