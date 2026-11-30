"""HTTP for dnd-sheet (server to server): the player's library and the latest version numbers.

Authenticated only by `Authorization: Bearer <dnd JWT>`; cookies are never looked at, so a browser session gives
nothing here. Both routes are GET, so the cross-site guard does not apply.
"""

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from homebrew.publishing.application.service import PublishingService
from homebrew.publishing.domain.errors import InvalidDndToken

router = APIRouter(prefix="/api/v1", tags=["dnd-sheet"])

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
    entries = [
        {
            "id": entry.id,
            "category": entry.category,
            "version": entry.version,
            "compendium": entry.compendium,
            "mechanics": entry.mechanics,
        }
        for entry in service.library_entries(state)
    ]
    return JSONResponse({"entries": entries}, headers=headers)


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
