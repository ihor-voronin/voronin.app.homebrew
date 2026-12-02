"""No duplicate names among public species, subclasses and backgrounds (owner, 2026-12-01: «Заборонити збіг назв»;
backgrounds since wave 3: dnd's wizard lists them the same way).

dnd-sheet lists its own species, subclasses and backgrounds next to the public homebrew ones, each as «Українська
(English)». A species, subclass or background made public may not share either name with one of the same category
a player already sees there: its Ukrainian name is compared with the name dnd shows (`name_uk`, else `name_en`) and
with the other public entries' Ukrainian names, its English name with dnd's `name_en`s and with the other public
entries' English names.
Names are compared `normalise_name`d (case, apostrophes, spaces); blank names are not compared, and an entry never
clashes with itself. Drafts and entries shared by link are not checked (the service applies this only to what
becomes public)."""

from collections.abc import Iterable

from homebrew.authoring.domain.dnd_reference import SHOWN_CATEGORIES, dnd_names, dnd_shown_names, normalise_name
from homebrew.authoring.domain.errors import NameTaken

#: The categories whose public names must differ: the ones dnd-sheet lists next to its own.
NAMED_CATEGORIES = SHOWN_CATEGORIES


def name_clash(
    category: str,
    entry_id: str,
    name_uk: str | None,
    name_en: str | None,
    public: Iterable[tuple[str, str | None, str | None]],
) -> NameTaken | None:
    """What stops entry `entry_id` of `category` from being public under these names, or None: dnd's names first,
    then `public` (`(id, name_uk, name_en)` of the category's public, published, live entries, as
    `EntryStore.public_names` gives them). Always None outside `NAMED_CATEGORIES`."""
    if category not in NAMED_CATEGORIES:
        return None
    uk, en = _key(name_uk), _key(name_en)
    # A name without an English one is built with the Ukrainian one as `name_en`: its clash is the Ukrainian name's.
    en_path = "name_uk" if en == uk else "name_en"
    if uk and uk in dnd_shown_names(category):
        return NameTaken(name_uk.strip(), "dnd", "name_uk")
    if en and en in {_key(english) for _, english in dnd_names(category)}:
        return NameTaken(name_en.strip(), "dnd", en_path)
    for other_id, other_uk, other_en in public:
        if other_id == entry_id:
            continue
        if uk and uk == _key(other_uk):
            return NameTaken(name_uk.strip(), other_id, "name_uk")
        if en and en == _key(other_en):
            return NameTaken(name_en.strip(), other_id, en_path)
    return None


def _key(name: str | None) -> str:
    """The name as names are compared; empty for a blank or missing one."""
    return normalise_name(name.strip()) if isinstance(name, str) else ""
