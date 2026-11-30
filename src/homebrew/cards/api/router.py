"""HTTP of the cards context: the PNG card of a published version."""

from fastapi import APIRouter, Depends, Request, Response

from homebrew.authoring.domain.errors import NotFound
from homebrew.cards.application.service import CardService
from homebrew.identity.application.auth import SESSION_COOKIE, AuthService

router = APIRouter(prefix="/api/v1", tags=["cards"])

#: The same as the version route's (`GET /entries/{id}/versions/{n}`): the card is as visible as the version.
MAX_VERSION = 1_000_000
IMMUTABLE = {"Cache-Control": "public, max-age=31536000, immutable"}
PRIVATE = {"Cache-Control": "private, no-store"}


def viewer_sub(request: Request) -> str | None:
    """The signed-in user's `sub`, or `None` for an anonymous reader."""
    auth: AuthService = request.app.state.auth
    user = auth.current(request.cookies.get(SESSION_COOKIE))
    return None if user is None else user.sub


@router.get("/entries/{entry_id}/versions/{n}/card.png")
def get_card(
    entry_id: str,
    n: int,
    request: Request,
    sub: str | None = Depends(viewer_sub),
) -> Response:
    if not 1 <= n <= MAX_VERSION:
        raise NotFound(f"{entry_id}@{n}")
    service: CardService = request.app.state.cards
    card = service.card(sub, entry_id, n)
    return Response(card.png, media_type="image/png", headers=IMMUTABLE if card.shared else PRIVATE)
