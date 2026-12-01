"""What the author edits: the draft of one homebrew entry, as value objects."""

import copy
from dataclasses import dataclass, field
from typing import Any, Literal

from homebrew.authoring.domain.effects import Effects, parse_effects

MAX_LEVEL = 20
RESTS = ("short", "long")
#: How many uses scale with the character (dnd applies at least 1): the proficiency bonus or an ability modifier.
USES_SCALING = ("proficiency_bonus", "str_mod", "dex_mod", "con_mod", "int_mod", "wis_mod", "cha_mod")


@dataclass(frozen=True)
class Uses:
    """How often a feature can be used: `count` times per short or long rest, `count` a number from 1 or a scaling
    (`USES_SCALING`: the proficiency bonus, an ability modifier)."""

    count: int | str
    per: Literal["short", "long"]

    def __post_init__(self) -> None:
        if isinstance(self.count, str):
            if self.count not in USES_SCALING:
                scaling = ", ".join(USES_SCALING)
                raise ValueError(f"uses.count: невідомий масштаб {self.count!r}; можна число від 1 або: {scaling}")
        elif not is_int(self.count) or self.count < 1:
            raise ValueError(f"uses.count: кількість використань має бути від 1, а не {self.count!r}")
        if self.per not in RESTS:
            raise ValueError(f"uses.per: відпочинок має бути short або long, а не {self.per!r}")

    @classmethod
    def from_json(cls, obj: Any) -> "Uses":
        if not isinstance(obj, dict):
            raise ValueError("uses: має бути обʼєктом {count, per}")
        return cls(count=obj.get("count"), per=obj.get("per"))

    def to_json(self) -> dict:
        return {"count": self.count, "per": self.per}

    def to_record(self) -> dict:
        """The keys a feature of a format-2 record gets (`compendium-format.json` → `data.homebrew.features`)."""
        return {"uses": self.count, "per": self.per}


@dataclass(frozen=True)
class Feature:
    """A class, subclass or species feature that appears at a level, with what it grants from that level
    (`effects`, optional)."""

    name: str
    level: int
    text_uk: str
    uses: Uses | None = None
    effects: Effects | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("features.name: вміння без назви")
        if not is_int(self.level) or not 1 <= self.level <= MAX_LEVEL:
            raise ValueError(f"features.level: рівень уміння має бути від 1 до {MAX_LEVEL}")
        if not isinstance(self.text_uk, str):
            raise ValueError("features.text_uk: текст уміння має бути рядком")

    @classmethod
    def from_json(cls, obj: Any) -> "Feature":
        if not isinstance(obj, dict):
            raise ValueError("features: кожне вміння має бути обʼєктом")
        uses, effects = obj.get("uses"), obj.get("effects")
        try:
            parsed = None if effects is None else parse_effects(effects)
        except ValueError as error:
            raise ValueError(f"features.{error}") from None
        return cls(
            name=obj.get("name"),
            level=obj.get("level"),
            text_uk=obj.get("text_uk", ""),
            uses=None if uses is None else Uses.from_json(uses),
            effects=parsed,
        )

    def to_json(self) -> dict:
        """The draft's feature; `effects` only when it has any (a feature without stays as it was stored)."""
        result = {
            "name": self.name,
            "level": self.level,
            "text_uk": self.text_uk,
            "uses": None if self.uses is None else self.uses.to_json(),
        }
        return result if self.effects is None else {**result, "effects": self.effects.to_json()}

    def to_record(self) -> dict:
        """The feature in `data.homebrew.features` of a format-2 record: its own text, `uses` and `per` when
        limited, `effects` when it grants anything."""
        record = {"name": self.name, "level": self.level, "text": self.text_uk.strip()}
        if self.uses is not None:
            record.update(self.uses.to_record())
        if self.effects is not None:
            record["effects"] = self.effects.to_json()
        return record


@dataclass(frozen=True)
class Draft:
    """The author's draft. `data` holds the category's compendium `data`, `mechanics` the mechanics fields
    the author fills (class, species, background), `features` the leveled features (class, subclass, species)."""

    name_uk: str
    name_en: str | None
    text_uk: str
    data: dict = field(hash=False)
    mechanics: dict | None = field(hash=False)
    features: tuple[Feature, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.name_uk, str):
            raise ValueError("name_uk: назва має бути рядком")
        if self.name_en is not None and not isinstance(self.name_en, str):
            raise ValueError("name_en: англійська назва має бути рядком або null")
        if not isinstance(self.text_uk, str):
            raise ValueError("text_uk: текст має бути рядком")
        if not isinstance(self.data, dict):
            raise ValueError("data: має бути обʼєктом")
        if self.mechanics is not None and not isinstance(self.mechanics, dict):
            raise ValueError("mechanics: має бути обʼєктом або null")

    @classmethod
    def from_json(cls, obj: Any) -> "Draft":
        if not isinstance(obj, dict):
            raise ValueError("Чернетка має бути обʼєктом")
        if "name_uk" not in obj:
            raise ValueError("name_uk: чернетка без назви")
        features = obj.get("features") or []
        if not isinstance(features, list):
            raise ValueError("features: має бути списком")
        return cls(
            name_uk=obj["name_uk"],
            name_en=obj.get("name_en"),
            text_uk=obj.get("text_uk", ""),
            data=copy.deepcopy(obj.get("data", {})),
            mechanics=copy.deepcopy(obj.get("mechanics")),
            features=tuple(_feature(index, feature) for index, feature in enumerate(features)),
        )

    def to_json(self) -> dict:
        return {
            "name_uk": self.name_uk,
            "name_en": self.name_en,
            "text_uk": self.text_uk,
            "data": copy.deepcopy(self.data),
            "mechanics": copy.deepcopy(self.mechanics),
            "features": [feature.to_json() for feature in self.features],
        }


def _feature(index: int, obj: Any) -> Feature:
    """The draft's feature at `index`; effects that are no object are named at their place (`features.<i>.effects`)."""
    if isinstance(obj, dict) and obj.get("effects") is not None and not isinstance(obj["effects"], dict):
        raise ValueError(f"features.{index}.effects: має бути обʼєктом {{format, grants, coverage}}")
    return Feature.from_json(obj)


def is_int(value: Any) -> bool:
    """An int that is not a bool (JSON `true` is not a number)."""
    return isinstance(value, int) and not isinstance(value, bool)
