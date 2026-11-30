"""HTTP of the library: save and unsave an entry (204), and the signed-in player's list."""

from fastapi import APIRouter, Depends, Request, Response

from homebrew.identity.application.auth import SESSION_COOKIE, AuthService, CurrentUser
from homebrew.library.application.service import LibraryService

router = APIRouter(prefix="/api/v1/library", tags=["library"])

NO_STORE = {"Cache-Control": "no-store"}


def _service(request: Request) -> LibraryService:
    return request.app.state.library


def current_user(request: Request) -> CurrentUser:
    auth: AuthService = request.app.state.auth
    return auth.require(request.cookies.get(SESSION_COOKIE))


@router.get("/me")
def my_library(request: Request, response: Response, user: CurrentUser = Depends(current_user)) -> dict:  # noqa: B008
    response.headers.update(NO_STORE)
    return {
        "items": [
            {
                "id": item.entry_id,
                "category": item.category,
                "name_uk": item.name_uk,
                "author_name": item.author_name,
                "latest_version": item.latest_version,
                "origin": item.origin,
                "available": item.available,
            }
            for item in _service(request).items(user.sub)
        ]
    }


@router.post("/{entry_id}", status_code=204)
def save(entry_id: str, request: Request, user: CurrentUser = Depends(current_user)) -> Response:  # noqa: B008
    _service(request).save(user.sub, entry_id)
    return Response(status_code=204, headers=NO_STORE)


@router.delete("/{entry_id}", status_code=204)
def unsave(entry_id: str, request: Request, user: CurrentUser = Depends(current_user)) -> Response:  # noqa: B008
    _service(request).unsave(user.sub, entry_id)
    return Response(status_code=204, headers=NO_STORE)
