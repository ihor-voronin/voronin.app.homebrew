"""`GET /api/v1/catalog`: the public catalog. Anyone gets the first page (search and filters over the whole
catalog); more pages need a session. `in_text=1` searches the descriptions too (name matches first; without `q` it
is ignored); `sort` is `new` (the default: with `q` the best matches first), `name` or `popular` («Найчастіше
додають», fewer than 5 players count as none). The effect filters (`effect`, `coverage`, `tag`, `spell`; an item's
`attunement`, `charges` as `1`/`0`, `magic_bonus`, `base`), the kind filters (a spell's `school`, `class`, `ritual`,
`concentration`, `cast`; an item's `type`; a subclass's `class`; a species' `subrace`, `size`, `speed`, `darkvision`; a
feat's `prerequisite`, `ability`; an optional feature's `feature_type`; a background's `skill`; yes/no as `1`/`0`) and
any kind's `source` (`open`, `players`), `system` and `author` (an author's public handle, `authors`: a random token
the store keeps per author; well-shaped, else 422; an unknown one finds nothing) take the values the catalog knows
(`effect_facets`, `kind_facets`), each only for the kinds `kind_facets.filters_of` gives it (without a kind: the
common ones, `source`, `system` and `author`); anything else is 422 `invalid`. Each item carries `gives`, what its
row shows of the effects (`null`: nothing the sheet applies, or not read yet), and `author_handle` only when the entry
shows its author (no response ever carries a raw `sub`). Author names are joined here, at query time, through an
injected callable (`app.state.catalog_names`, identity's batched `names`), so a rename or a hidden name shows at
once.

`GET /api/v1/catalog/kinds`: how many entries the catalog lists for each kind (the home page's «Що є в каталозі»), as
the first page of `GET /api/v1/catalog?kind=…` counts them for a visitor without a session. They are the same for
everyone, so the 200 is `public, max-age=300`; a 503 or any error is `private, no-store`."""

import re
import unicodedata
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request, Response

from homebrew.catalog.api.errors import KINDS_CACHE, NO_STORE, InvalidCatalogQuery
from homebrew.catalog.api.lines import RARITIES, line
from homebrew.catalog.api.schemas import CatalogItem, CatalogKind, CatalogKinds, CatalogResponse, gives_of
from homebrew.catalog.application.service import MAX_PAGE
from homebrew.catalog.domain.authors import HANDLE
from homebrew.catalog.domain.catalog import ADDED_SHOWN_FROM, CatalogQuery
from homebrew.catalog.domain.effect_facets import (
    ABILITIES,
    BASE_KINDS,
    COVERAGES,
    GRANT_TYPES,
    MAGIC_BONUSES,
    SKILLS,
    TAGS,
    spell_key,
)
from homebrew.catalog.domain.kind_facets import (
    CASTS,
    CLASSES,
    FEATURE_TYPES,
    HOMEBREW_CLASS,
    ITEM_TYPES,
    SCHOOLS,
    SIZES,
    SOURCES,
    SPEED_MAX,
    SUBRACES,
    SYSTEMS,
    filters_of,
)
from homebrew.identity.application.auth import SESSION_COOKIE
from homebrew.shared.system_authors import OPEN_MATERIALS_SUB
from homebrew.web.problem import problem

router = APIRouter(prefix="/api/v1/catalog", tags=["catalog"])

MAX_Q = 100
#: The longest value of an effect filter (a spell's name is the longest).
FILTER_LENGTH = 80
Kind = Literal["class", "subclass", "species", "background", "feat", "optionalfeature", "spell", "item"]
#: `homebrew.catalog.domain.catalog.SORTS` (a test keeps them equal).
Sort = Literal["new", "name", "popular"]


def clean_q(raw: str | None) -> str | None:
    """Trimmed; blank is no query. Control characters (NUL is a 500 from PostgreSQL) and over 100 chars are refused."""
    q = (raw or "").strip()
    if len(q) > MAX_Q:
        raise InvalidCatalogQuery(f"Запит має бути не довшим за {MAX_Q} символів.")
    if any(unicodedata.category(char) in {"Cc", "Cs"} and char not in "\t\n\r" for char in q):
        raise InvalidCatalogQuery("Запит містить недопустимі символи.")
    return " ".join(q.split()) or None


#: A spell as the `spell` filter names it (`effect_facets.spell_key`): a homebrew spell's id, or a book spell's English
#: name lowercased («fireball», «tasha's hideous laughter», «antipathy/sympathy»).
HOMEBREW_SPELL = re.compile(r"hb-[a-z2-7]{10}")
BOOK_SPELL = re.compile(r"[a-z][a-z0-9 '’/:-]{0,79}")
#: The words of the effect filters' 422s.
FILTER_NAMES = {
    "effect": "що дає",
    "coverage": "автоматично на листі",
    "tag": "тег",
    "spell": "закляття",
    "attunement": "налаштування",
    "magic_bonus": "магічний бонус",
    "charges": "заряди",
    "base": "базовий предмет",
    "school": "школа",
    "class": "клас",
    "ritual": "ритуал",
    "concentration": "концентрація",
    "type": "тип предмета",
    "subrace": "вид чи підвид",
    "size": "розмір",
    "speed": "швидкість",
    "prerequisite": "передумова",
    "feature_type": "різновид",
    "source": "джерело",
    "system": "система правил",
    "cast": "час накладання",
    "skill": "навичка",
    "ability": "характеристика",
    "darkvision": "темний зір",
    "author": "автор",
}
#: The values of the yes/no filters.
FLAGS = {"1": True, "0": False}
#: The filters whose value is one of a closed set, as given.
CLOSED = {
    "effect": GRANT_TYPES,
    "coverage": COVERAGES,
    "tag": TAGS,
    "base": BASE_KINDS,
    "school": SCHOOLS,
    "type": ITEM_TYPES,
    "subrace": SUBRACES,
    "size": SIZES,
    "feature_type": FEATURE_TYPES,
    "source": SOURCES,
    "system": SYSTEMS,
    "cast": CASTS,
    "skill": SKILLS,
    "ability": ABILITIES,
}
#: A walking speed as the page sends it: a whole number of feet, no leading zero.
SPEED = re.compile(r"0|[1-9][0-9]{0,2}")


def effect_filters(kind: str | None, raw: dict[str, str | None]) -> dict[str, object]:
    """The filters the request set (effect, kind, source and system), checked: each one allowed for the kind
    (`kind_facets.filters_of`) and its value one the catalog knows. Anything else is `InvalidCatalogQuery` (422),
    never a search that cannot match. Keyed by `CatalogQuery`'s fields: `class` is a spell's `classes` and a
    subclass's `parent_class`, `type` the `item_type`."""
    allowed = filters_of(kind)
    fields = {"class": "classes" if kind == "spell" else "parent_class", "type": "item_type"}
    found: dict[str, object] = {}
    for name, given in raw.items():
        value = (given or "").strip()
        if not value:
            continue
        if name not in allowed:
            where = "для цього типу записів" if kind else "без типу запису"
            raise InvalidCatalogQuery(f"Фільтр «{FILTER_NAMES[name]}» не діє {where}.")
        checked = _filter_value(name, value)
        if checked is None:
            raise InvalidCatalogQuery(f"Невідоме значення фільтра «{FILTER_NAMES[name]}».")
        found[fields.get(name, name)] = checked
    return found


def _filter_value(name: str, value: str) -> object | None:  # noqa: PLR0911 (one return per kind of value)
    """The filter's value as the query takes it, or `None` when the catalog does not know it."""
    if name in CLOSED:
        return value if value in CLOSED[name] else None
    if name in {"attunement", "charges", "ritual", "concentration", "prerequisite", "darkvision"}:
        return FLAGS.get(value)
    if name == "magic_bonus":
        return int(value) if value in {str(bonus) for bonus in MAGIC_BONUSES} else None
    if name == "speed":
        return int(value) if SPEED.fullmatch(value) and int(value) <= SPEED_MAX else None
    if name == "class":
        return value if value in CLASSES or HOMEBREW_CLASS.fullmatch(value) else None
    if name == "author":  # well-shaped is enough: an unknown handle finds nothing (handles are not enumerable)
        return value if HANDLE.fullmatch(value) else None
    if value.startswith("hb-"):
        return value if HOMEBREW_SPELL.fullmatch(value) else None
    key = spell_key({"name_en": value})
    return key if key is not None and BOOK_SPELL.fullmatch(key) else None


def _unavailable(request: Request) -> Response:
    """503 `unavailable`: the app runs without a catalog store."""
    unavailable = problem(
        503, "Сервіс недоступний", "Каталог зараз недоступний. Спробуйте за хвилину.", "unavailable", request
    )
    unavailable.headers.update(NO_STORE)
    return unavailable


@router.get("/kinds", response_model=CatalogKinds)
def kinds(request: Request, response: Response):
    catalog = request.app.state.catalog
    if catalog is None:
        return _unavailable(request)
    counts = catalog.kinds()
    response.headers.update(KINDS_CACHE)
    return CatalogKinds(kinds=[CatalogKind(kind=kind, count=count) for kind, count in counts])


@router.get("", response_model=CatalogResponse)
def search(  # noqa: PLR0913, PLR0917 (one query parameter each)
    request: Request,
    response: Response,
    q: str | None = None,
    kind: Kind | None = None,
    level: Annotated[int | None, Query(ge=0, le=9)] = None,
    rarity: Annotated[str | None, Query(max_length=30)] = None,
    page: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 1,
    in_text: bool = False,
    sort: Sort = "new",
    effect: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    coverage: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    tag: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    spell: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    attunement: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    magic_bonus: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    charges: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    base: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    school: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    dnd_class: Annotated[str | None, Query(alias="class", max_length=FILTER_LENGTH)] = None,
    ritual: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    concentration: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    item_type: Annotated[str | None, Query(alias="type", max_length=FILTER_LENGTH)] = None,
    subrace: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    size: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    speed: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    prerequisite: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    feature_type: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    source: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    system: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    cast: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    skill: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    ability: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    darkvision: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
    author: Annotated[str | None, Query(max_length=FILTER_LENGTH)] = None,
):
    catalog = request.app.state.catalog
    if catalog is None:
        return _unavailable(request)
    text = clean_q(q)
    rarity = (rarity or "").strip().lower() or None
    if level is not None and kind != "spell":
        raise InvalidCatalogQuery("Рівень можна вказати лише для заклять.")
    if rarity is not None and rarity not in RARITIES:
        raise InvalidCatalogQuery("Невідома рідкість.")
    if rarity is not None and kind != "item":
        raise InvalidCatalogQuery("Рідкість можна вказати лише для предметів.")
    filters = effect_filters(
        kind,
        {
            "effect": effect,
            "coverage": coverage,
            "tag": tag,
            "spell": spell,
            "attunement": attunement,
            "magic_bonus": magic_bonus,
            "charges": charges,
            "base": base,
            "school": school,
            "class": dnd_class,
            "ritual": ritual,
            "concentration": concentration,
            "type": item_type,
            "subrace": subrace,
            "size": size,
            "speed": speed,
            "prerequisite": prerequisite,
            "feature_type": feature_type,
            "source": source,
            "system": system,
            "cast": cast,
            "skill": skill,
            "ability": ability,
            "darkvision": darkvision,
            "author": author,
        },
    )
    user = request.app.state.auth.current(request.cookies.get(SESSION_COOKIE))
    result = catalog.search(
        CatalogQuery(q=text, kind=kind, level=level, rarity=rarity, page=page, in_text=in_text, sort=sort, **filters),
        signed_in=user is not None,
    )
    names = request.app.state.catalog_names({row.author_sub for row in result.items}) if result.items else {}
    response.headers.update(NO_STORE)
    return CatalogResponse(
        items=[
            CatalogItem(
                id=row.entry_id,
                kind=row.category,
                name_uk=row.name_uk,
                name_en=row.name_en,
                line=line(row.category, row.facets),
                author=names.get(row.author_sub) if row.show_author else None,
                # no name to link from (hidden, or the account is gone): no handle either; nor for the open materials,
                # whose link would filter nothing (every one of them has that author: `source=open` is the filter)
                author_handle=(
                    row.author_handle
                    if row.show_author and names.get(row.author_sub) and row.author_sub != OPEN_MATERIALS_SUB
                    else None
                ),
                version=row.latest_version,
                game_system=row.game_system,
                added=row.library_count if row.library_count >= ADDED_SHOWN_FROM else None,
                gives=gives_of(row.facets),
            )
            for row in result.items
        ],
        page=result.page,
        pages=result.pages,
        total=result.total,
    )
