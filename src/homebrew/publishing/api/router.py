"""HTTP for dnd-sheet (server to server): the player's library, the latest version numbers, and dnd's catalog of
public species, subclasses and backgrounds with the record of any public entry's version (`/api/v1/dnd/…`,
described for dnd in `api/dnd-catalog.md`).

Authenticated only by `Authorization: Bearer <dnd JWT>`; cookies are never looked at, so a browser session gives
nothing here. Every route is GET, so the cross-site guard does not apply.
"""

import json
import logging
from collections.abc import Iterable, Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool

from homebrew.authoring.domain.entry import source_json
from homebrew.publishing.application.service import CatalogItem, DndEntry, PublishingService
from homebrew.publishing.domain.errors import InvalidDndQuery, InvalidDndToken
from homebrew.web.errors import report_unhandled

router = APIRouter(prefix="/api/v1", tags=["dnd-sheet"])
logger = logging.getLogger("homebrew.publishing")

#: The library may be cached by dnd-sheet, but revalidated every time (ETag).
LIBRARY_CACHE = "private, no-cache"
NO_STORE = "no-store"
#: A version's records never change: dnd may keep them for good. `private`: an answer to a bearer request never sits
#: in a shared cache (Cloudflare fronts the site).
IMMUTABLE = "private, max-age=31536000, immutable"


def _service(request: Request) -> PublishingService:
    return request.app.state.publishing


def bearer_token(request: Request) -> str:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token:
        raise InvalidDndToken("немає Authorization: Bearer")
    return token


async def dnd_reader(request: Request) -> str:
    """The `sub` of the player dnd-sheet asks for; the token check may fetch dnd-sheet's keys (blocking I/O)."""
    return await run_in_threadpool(_service(request).reader, bearer_token(request))


@router.get("/library")
def library(request: Request, sub: str = Depends(dnd_reader)) -> Response:
    service = _service(request)
    state = service.library_state(sub)
    etag = f'"{state.tag}"'
    headers = {"ETag": etag, "Cache-Control": LIBRARY_CACHE}
    if _matches(request.headers.get("if-none-match"), etag):
        return Response(status_code=304, headers=headers)
    body = _library_body(service.library_entries(state))
    return StreamingResponse(body, media_type="application/json", headers=headers)


def _library_body(entries: Iterable[DndEntry]) -> Iterator[bytes]:
    """`{"entries": [...]}` one entry at a time, byte for byte what `JSONResponse` renders for the whole list (a
    library of 200 large entries is ~100 MB of JSON: held at once it would not fit the container).

    A failure once the body has started cannot become a 500 any more: it is logged and reported here (the error
    middleware only sees the handler, not the body), and re-raised, so the server drops the connection without the
    last chunk and the client sees a broken response, never a valid short list."""
    yield b'{"entries":['
    try:
        for index, entry in enumerate(entries):
            yield (b"," if index else b"") + _json(_entry_item(entry))
    except Exception as exc:
        logger.exception("The library body failed while streaming")
        report_unhandled(exc)
        raise
    yield b"]}"


def _entry_item(entry: DndEntry) -> dict:
    """A library item, also the record `GET /api/v1/dnd/entries/{id}` answers with."""
    item = {
        "id": entry.id,
        "category": entry.category,
        "version": entry.version,
        "compendium": entry.compendium,
        "mechanics": entry.mechanics,
    }
    return _with_credit(item, entry)


def _with_credit(item: dict, entry: DndEntry | CatalogItem) -> dict:
    """The credit, only where there is one: a user's own entry is byte for byte what it was."""
    if entry.source is not None:
        item["source"] = source_json(entry.source)
    if entry.based_on is not None:
        item["based_on"] = source_json(entry.based_on)
    return item


def _json(content: object) -> bytes:
    """As `JSONResponse.render`."""
    return json.dumps(content, ensure_ascii=False, allow_nan=False, indent=None, separators=(",", ":")).encode("utf-8")


@router.get("/versions/latest")
def latest_versions(request: Request, ids: str = "", sub: str = Depends(dnd_reader)) -> Response:
    """`ids` comma-separated; at most 200."""
    wanted = [part.strip() for part in ids.split(",") if part.strip()]
    return JSONResponse(_service(request).latest_versions(sub, wanted), headers={"Cache-Control": NO_STORE})


@router.get("/dnd/catalog")
def dnd_catalog(
    request: Request,
    kind: str = "",
    dnd_class: Annotated[str | None, Query(alias="class")] = None,
    sub: str = Depends(dnd_reader),
) -> Response:
    """`kind=species|subclass|background`, `class` (dnd's class key or `homebrew/class/hb-…`) required for subclass.
    Public entries only, whoever asks: dnd's catalog subject `dnd-catalog` or a player."""
    listed = _service(request).catalog(kind.strip(), dnd_class.strip() if dnd_class is not None else None)
    etag = f'"{listed.tag}"'
    headers = {"ETag": etag, "Cache-Control": LIBRARY_CACHE}
    if _matches(request.headers.get("if-none-match"), etag):
        return Response(status_code=304, headers=headers)
    return JSONResponse({"entries": [_catalog_item(item) for item in listed.items]}, headers=headers)


def _catalog_item(item: CatalogItem) -> dict:
    shown: dict = {
        "id": item.id,
        "category": item.category,
        "version": item.version,
        "name_uk": item.name_uk,
        "name_en": item.name_en,
    }
    if item.dnd_class is not None:
        shown["class"] = item.dnd_class
    if item.subrace_of is not None:
        shown["subrace_of"] = item.subrace_of
    shown["game_system"] = item.game_system
    return _with_credit(shown, item)


@router.get("/dnd/entries/{entry_id}")
def dnd_entry(
    request: Request,
    entry_id: str,
    version: str = "",
    sub: str = Depends(dnd_reader),
) -> Response:
    """Version `version` (an integer >= 1) of a public entry (any category), as a library item; 404 when it is not
    served. `version` is read here rather than by FastAPI so that its 422 is ours (`no-store`, with `problems`)."""
    n = int(version) if version.isascii() and version.isdigit() else 0
    if n < 1:
        raise InvalidDndQuery("version", "version має бути цілим числом від 1")
    entry = _service(request).entry(sub, entry_id, n)
    return JSONResponse(_entry_item(entry), headers={"Cache-Control": IMMUTABLE})


def _matches(if_none_match: str | None, etag: str) -> bool:
    """`If-None-Match` (a list, weak tags compared weakly, `*`) against our tag."""
    if not if_none_match:
        return False
    tags = (candidate.strip() for candidate in if_none_match.split(","))
    return any(tag == "*" or tag.removeprefix("W/") == etag for tag in tags)
