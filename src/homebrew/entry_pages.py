"""Wires the SPA's card page to the authoring service: who may see an entry's page and what its head says.

Lives beside `homebrew.main` (which already knows every context): `homebrew.web` imports no context, so it takes
this callable (`homebrew.web.spa.EntryPages`) instead of reading authoring itself.
"""

from fastapi import Request

from homebrew.authoring.application.service import AuthoringService
from homebrew.authoring.domain.entry import Visibility
from homebrew.authoring.domain.errors import ArchivedEntry, NotFound
from homebrew.identity.application.auth import SESSION_COOKIE, AuthService
from homebrew.web.spa import EntryGone, EntryPage, EntryPages, summarize


def entry_pages(authoring: AuthoringService, auth: AuthService) -> EntryPages:
    def lookup(request: Request, entry_id: str) -> EntryPage | None:
        viewer = auth.current(request.cookies.get(SESSION_COOKIE))
        sub = None if viewer is None else viewer.sub
        try:
            entry = authoring.readable(sub, entry_id)
        except NotFound:
            return None  # unknown, or private to someone else: the same answer
        except ArchivedEntry:
            raise EntryGone(entry_id) from None
        record = authoring.record(entry_id)
        latest = None if record is None else record.latest
        author = auth.user(entry.author_sub) if entry.show_author else None
        if latest is not None:
            name, text, published_at = (
                latest.compendium.get("name_uk"),
                latest.compendium.get("text_uk"),
                latest.published_at,
            )
        elif sub == entry.author_sub:
            name, text, published_at = entry.draft.name_uk, None, None  # the author sees their own draft's name
        else:
            name, text, published_at = None, None, None  # an unpublished entry of someone else: nothing to name
        return EntryPage(
            entry_id=entry.id,
            category=entry.category,
            name=name or None,
            summary=summarize(text),
            version=0 if latest is None else latest.n,
            author=None if author is None else author.name,
            published_at=published_at,
            public=entry.visibility is Visibility.PUBLIC and latest is not None,
        )

    return lookup
