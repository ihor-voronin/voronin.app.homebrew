"""One seeded catalog and what each kind filter finds in it (plan 2026-12-02-catalog-facets, Task 1): the in-memory
store (`test_catalog_service`) and PostgreSQL (`integration/test_postgres_catalog`) run the very same cases, so the
two stores cannot drift apart."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from homebrew.catalog.domain.catalog import CatalogEntry
from homebrew.shared.system_authors import OPEN_MATERIALS_SUB

ALICE = "sub-alice"
DAY = datetime(2026, 11, 1, tzinfo=UTC)


@dataclass(frozen=True)
class Seeded:
    name: str
    category: str
    facets: dict
    author: str = ALICE
    system: str | None = None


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
        },
        OPEN_MATERIALS_SUB,
        "5e-2014",
    ),
    Seeded(
        "Виявлення магії",
        "spell",
        {"level": 1, "school": "divination", "classes": ["bard", "wizard"], "ritual": True, "concentration": True},
        OPEN_MATERIALS_SUB,
        "a5e",
    ),
    Seeded(
        "Моя іскра",
        "spell",
        {"level": 1, "school": "evocation", "ritual": False, "concentration": True},
    ),
    Seeded("Перстень захисту", "item", {"rarity": "rare", "type": "ring"}, OPEN_MATERIALS_SUB, "5e-2024"),
    Seeded("Лати світанку", "item", {"rarity": "uncommon", "type": "armor"}),
    Seeded("Шлях берсерка", "subclass", {"class": "barbarian"}, OPEN_MATERIALS_SUB, "5e-2014"),
    Seeded("Мисливець тіней", "subclass", {"class": "homebrew/class/hb-aaaaaaaaaa", "format": 2}),
    Seeded("Ельф", "species", {"subrace": "base", "size": "medium", "speed": 30}, OPEN_MATERIALS_SUB, "5e-2014"),
    Seeded("Лісовий ельф", "species", {"subrace_of": "elf", "subrace": "sub", "speed": 35}),
    Seeded("Важкоброньований", "feat", {"prerequisite": True}, OPEN_MATERIALS_SUB, "5e-2014"),
    Seeded("Пильний", "feat", {"prerequisite": False}),
    Seeded("Агонізуючий вибух", "optionalfeature", {"feature_type": ["eldritch invocation"]}),
    Seeded("Оборона", "optionalfeature", {"feature_type": ["fighting style", "maneuver"]}),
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
            show_author=True,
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
]
