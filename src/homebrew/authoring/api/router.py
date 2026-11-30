"""HTTP of the authoring context: entries, drafts, publishing, sharing, versions and the author's own list.

The signed-in user comes from `SESSION_COOKIE` and `AuthService.require` (identity's application layer; its api
module may not be imported from here). The domain errors become problem+json in `errors.py`.
"""

from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse

from homebrew.authoring.api.schemas import CreateEntry, SaveDraft, Sharing
from homebrew.authoring.application.service import AuthoringService
from homebrew.authoring.domain.build import CATEGORIES, slot_tables
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.entry import EntrySource, HomebrewEntry, Visibility
from homebrew.authoring.domain.errors import NotFound
from homebrew.identity.application.auth import SESSION_COOKIE, AuthService, CurrentUser
from homebrew.web.problem import problem

router = APIRouter(prefix="/api/v1", tags=["authoring"])

#: Version numbers are consecutive from 1; anything outside this is as missing as an unpublished one (and must not
#: reach the database, where a huge number is an integer overflow).
MAX_VERSION = 1_000_000
NO_STORE = {"Cache-Control": "no-store"}
IMMUTABLE = {"Cache-Control": "public, max-age=31536000, immutable"}
PRIVATE = {"Cache-Control": "private, no-store"}
#: The slot tables change only with a deploy.
HOURLY = {"Cache-Control": "public, max-age=3600"}


def _service(request: Request) -> AuthoringService:
    return request.app.state.authoring


def _auth(request: Request) -> AuthService:
    return request.app.state.auth


def current_user(request: Request) -> CurrentUser:
    return _auth(request).require(request.cookies.get(SESSION_COOKIE))


def viewer_sub(request: Request) -> str | None:
    """The signed-in user's `sub`, or `None` for an anonymous reader (entry pages are public by link)."""
    user = _auth(request).current(request.cookies.get(SESSION_COOKIE))
    return None if user is None else user.sub


def _invalid(request: Request, path: str, message: str) -> JSONResponse:
    return problem(
        422,
        "Некоректні дані",
        "Перевірте виділене й спробуйте ще раз.",
        "invalid",
        request,
        problems=[{"path": path, "message": message}],
    )


# --- writes --------------------------------------------------------------------------


@router.post("/entries", status_code=201)
def create_entry(
    body: CreateEntry,
    request: Request,
    response: Response,
    user: CurrentUser = Depends(current_user),  # noqa: B008
) -> Any:
    if body.category not in CATEGORIES:
        return _invalid(request, "category", f"Категорія має бути однією з: {', '.join(CATEGORIES)}")
    try:
        draft = Draft.from_json(body.draft)
    except ValueError as error:
        return _invalid(request, "draft", str(error))
    entry = _service(request).create(user.sub, body.category, draft)
    response.headers.update(NO_STORE)
    return {"id": entry.id, "draft_rev": entry.draft_rev}


@router.get("/entries/{entry_id}/draft")
def get_draft(
    entry_id: str,
    request: Request,
    response: Response,
    user: CurrentUser = Depends(current_user),  # noqa: B008
) -> dict:
    entry = _service(request).draft_of(user.sub, entry_id)
    response.headers.update(NO_STORE)
    return {
        "category": entry.category,
        "draft": entry.draft.to_json(),
        "draft_rev": entry.draft_rev,
        "latest_version": entry.latest_version,
        "visibility": entry.visibility.value,
        "show_author": entry.show_author,
    }


@router.put("/entries/{entry_id}/draft")
def save_draft(
    entry_id: str,
    body: SaveDraft,
    request: Request,
    response: Response,
    user: CurrentUser = Depends(current_user),  # noqa: B008
) -> Any:
    try:
        draft = Draft.from_json(body.draft)
    except ValueError as error:
        return _invalid(request, "draft", str(error))
    rev = _service(request).edit(user.sub, entry_id, draft, body.draft_rev)
    response.headers.update(NO_STORE)
    return {"draft_rev": rev}


@router.post("/entries/{entry_id}/publish")
def publish(
    entry_id: str,
    request: Request,
    response: Response,
    user: CurrentUser = Depends(current_user),  # noqa: B008
) -> Any:
    result = _service(request).publish(user.sub, entry_id)
    if result.problems:
        return problem(
            422,
            "Запис ще не можна опублікувати",
            "Виправте відмічені поля й опублікуйте ще раз.",
            "invalid",
            request,
            problems=[{"path": item.path, "message": item.message_uk} for item in result.problems],
        )
    response.headers.update(NO_STORE)
    return {"n": result.n, "changed": result.changed}


@router.put("/entries/{entry_id}/sharing")
def set_sharing(
    entry_id: str,
    body: Sharing,
    request: Request,
    response: Response,
    user: CurrentUser = Depends(current_user),  # noqa: B008
) -> dict:
    _service(request).set_sharing(user.sub, entry_id, Visibility(body.visibility), body.show_author)
    response.headers.update(NO_STORE)
    return {"visibility": body.visibility, "show_author": body.show_author}


@router.post("/entries/{entry_id}/fork", status_code=201)
def fork(
    entry_id: str,
    request: Request,
    response: Response,
    user: CurrentUser = Depends(current_user),  # noqa: B008
) -> dict:
    entry = _service(request).fork(user.sub, entry_id)
    response.headers.update(NO_STORE)
    return {"id": entry.id, "draft_rev": entry.draft_rev}


@router.delete("/entries/{entry_id}", status_code=204)
def archive(
    entry_id: str,
    request: Request,
    user: CurrentUser = Depends(current_user),  # noqa: B008
) -> Response:
    _service(request).archive(user.sub, entry_id)
    return Response(status_code=204, headers=NO_STORE)


# --- reads ---------------------------------------------------------------------------


@router.get("/entries/{entry_id}")
def get_entry(
    entry_id: str,
    request: Request,
    response: Response,
    sub: str | None = Depends(viewer_sub),
) -> dict:
    service = _service(request)
    entry = service.readable(sub, entry_id)
    response.headers.update(NO_STORE)
    body: dict[str, Any] = {
        "id": entry.id,
        "category": entry.category,
        "author": _author(request, entry),
        "visibility": entry.visibility.value,
        "latest_version": entry.latest_version,
        "versions": list(range(1, entry.latest_version + 1)),
        "source": _source(service.source_of(entry.id)),
        "based_on": _source(service.based_on(entry.id)),
    }
    if sub == entry.author_sub:
        body["show_author"] = entry.show_author
    return body


def _author(request: Request, entry: HomebrewEntry) -> dict | None:
    if not entry.show_author:
        return None
    author = _auth(request).user(entry.author_sub)
    return None if author is None else {"name": author.name, "picture": author.picture}


def _source(source: EntrySource | None) -> dict | None:
    """Provenance as the card shows it: `source` of an open material, `based_on` of a fork of one (`null` when
    there is none). The `document_key` anchors `/licenses`; the `source_key` stays internal."""
    if source is None:
        return None
    return {
        "document_key": source.document_key,
        "document_title": source.document_title,
        "publisher": source.publisher,
        "authors": source.authors,
        "game_system": source.game_system,
        "license": source.license,
        "url": source.url,
    }


@router.get("/entries/{entry_id}/versions/{n}")
def get_version(
    entry_id: str,
    n: int,
    request: Request,
    response: Response,
    sub: str | None = Depends(viewer_sub),
) -> dict:
    if not 1 <= n <= MAX_VERSION:
        raise NotFound(f"{entry_id}@{n}")
    entry, version = _service(request).published_version(sub, entry_id, n)
    response.headers.update(IMMUTABLE if entry.visibility.shared else PRIVATE)
    return {"compendium": version.compendium, "mechanics": version.mechanics}


@router.get("/mine")
def mine(request: Request, response: Response, user: CurrentUser = Depends(current_user)) -> dict:  # noqa: B008
    response.headers.update(NO_STORE)
    return {
        "entries": [
            {
                "id": row.entry.id,
                "category": row.entry.category,
                "name_uk": row.entry.name_uk,
                "visibility": row.entry.visibility.value,
                "show_author": row.entry.show_author,
                "latest_version": row.entry.latest_version,
                "draft_rev": row.entry.draft_rev,
                "state": row.state,
            }
            for row in _service(request).mine(user.sub)
        ]
    }


# --- reference data ------------------------------------------------------------------


@router.get("/meta/slot-tables")
def get_slot_tables(response: Response) -> dict:
    """The slot tables the builder puts into a class record (`slot_tables.json`), so the editor shows the same
    numbers: `spell_slots` by `full`/`1/2`/`1/3` (20 rows of 9), `pact_slots` by `pact` (20 rows of [slots, level])."""
    response.headers.update(HOURLY)
    return slot_tables()
