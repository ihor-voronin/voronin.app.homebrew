"""HTTP of the cards context: the PNG card of a published version."""

from fastapi import APIRouter, Depends, Request, Response

from homebrew.authoring.domain.errors import NotFound
from homebrew.cards.application.service import CardService
from homebrew.identity.application.auth import SESSION_COOKIE, AuthService

router = APIRouter(prefix="/api/v1", tags=["cards"])

#: The card is as visible as the version (authoring decides), but not immutable: it names the author, and
#: `show_author` can change after publishing, so a shared card is cached for an hour only.
MAX_VERSION = 1_000_000
SHARED = {"Cache-Control": "public, max-age=3600"}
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
    return Response(card.png, media_type="image/png", headers=SHARED if card.shared else PRIVATE)
