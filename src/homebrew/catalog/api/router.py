"""`GET /api/v1/catalog`: the public catalog. Anyone gets the first page (search and filters over the whole
catalog); more pages need a session. `in_text=1` searches the descriptions too (name matches first; without `q` it
is ignored); `sort` is `new` (the default: with `q` the best matches first), `name` or `popular` («Найчастіше
додають», fewer than 5 players count as none). Author names are joined here, at query time, through an
injected callable (`app.state.catalog_names`, identity's batched `names`), so a rename or a hidden name shows at
once."""

import unicodedata
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request, Response

from homebrew.catalog.api.errors import NO_STORE, InvalidCatalogQuery
from homebrew.catalog.api.lines import RARITIES, line
from homebrew.catalog.api.schemas import CatalogItem, CatalogResponse
from homebrew.catalog.application.service import MAX_PAGE
from homebrew.catalog.domain.catalog import ADDED_SHOWN_FROM, CatalogQuery
from homebrew.identity.application.auth import SESSION_COOKIE
from homebrew.web.problem import problem

router = APIRouter(prefix="/api/v1/catalog", tags=["catalog"])

MAX_Q = 100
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
):
    catalog = request.app.state.catalog
    if catalog is None:
        unavailable = problem(
            503, "Сервіс недоступний", "Каталог зараз недоступний. Спробуйте за хвилину.", "unavailable", request
        )
        unavailable.headers.update(NO_STORE)
        return unavailable
    text = clean_q(q)
    rarity = (rarity or "").strip().lower() or None
    if level is not None and kind != "spell":
        raise InvalidCatalogQuery("Рівень можна вказати лише для заклять.")
    if rarity is not None and rarity not in RARITIES:
        raise InvalidCatalogQuery("Невідома рідкість.")
    if rarity is not None and kind != "item":
        raise InvalidCatalogQuery("Рідкість можна вказати лише для предметів.")
    user = request.app.state.auth.current(request.cookies.get(SESSION_COOKIE))
    result = catalog.search(
        CatalogQuery(q=text, kind=kind, level=level, rarity=rarity, page=page, in_text=in_text, sort=sort),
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
                version=row.latest_version,
                game_system=row.game_system,
                added=row.library_count if row.library_count >= ADDED_SHOWN_FROM else None,
            )
            for row in result.items
        ],
        page=result.page,
        pages=result.pages,
        total=result.total,
    )
