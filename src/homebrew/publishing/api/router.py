"""HTTP for dnd-sheet (server to server): the player's library and the latest version numbers.

Authenticated only by `Authorization: Bearer <dnd JWT>`; cookies are never looked at, so a browser session gives
nothing here. Both routes are GET, so the cross-site guard does not apply.
"""

import json
import logging
from collections.abc import Iterable, Iterator

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool

from homebrew.authoring.domain.entry import source_json
from homebrew.publishing.application.service import DndEntry, PublishingService
from homebrew.publishing.domain.errors import InvalidDndToken
from homebrew.web.errors import report_unhandled

router = APIRouter(prefix="/api/v1", tags=["dnd-sheet"])
logger = logging.getLogger("homebrew.publishing")

#: The library may be cached by dnd-sheet, but revalidated every time (ETag).
LIBRARY_CACHE = "private, no-cache"
NO_STORE = "no-store"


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
            item = {
                "id": entry.id,
                "category": entry.category,
                "version": entry.version,
                "compendium": entry.compendium,
                "mechanics": entry.mechanics,
            }
            # The credit, only where there is one: a user's own entry is byte for byte what it was.
            if entry.source is not None:
                item["source"] = source_json(entry.source)
            if entry.based_on is not None:
                item["based_on"] = source_json(entry.based_on)
            yield (b"," if index else b"") + _json(item)
    except Exception as exc:
        logger.exception("The library body failed while streaming")
        report_unhandled(exc)
        raise
    yield b"]}"


def _json(content: object) -> bytes:
    """As `JSONResponse.render`."""
    return json.dumps(content, ensure_ascii=False, allow_nan=False, indent=None, separators=(",", ":")).encode("utf-8")


@router.get("/versions/latest")
def latest_versions(request: Request, ids: str = "", sub: str = Depends(dnd_reader)) -> Response:
    """`ids` comma-separated; at most 200."""
    wanted = [part.strip() for part in ids.split(",") if part.strip()]
    return JSONResponse(_service(request).latest_versions(sub, wanted), headers={"Cache-Control": NO_STORE})


def _matches(if_none_match: str | None, etag: str) -> bool:
    """`If-None-Match` (a list, weak tags compared weakly, `*`) against our tag."""
    if not if_none_match:
        return False
    tags = (candidate.strip() for candidate in if_none_match.split(","))
    return any(tag == "*" or tag.removeprefix("W/") == etag for tag in tags)
