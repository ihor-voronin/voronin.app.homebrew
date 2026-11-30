"""The self-hosted Umami script tag (brand `docs/guide/analytics.md`, stats guide `docs/analytics.md`): present only
when `HOMEBREW_UMAMI_WEBSITE_ID` is set, without cookies, respecting Do Not Track, never `recorder.js`.

The tag is on every screen of the app (so that the events work) but never on a status page, and Umami is told not to
send page views itself (`data-auto-track="false"`): the app reports `/` and `/e/[id]` only
(`frontend/src/analytics.ts`),
and `data-before-send` names the app's hook that rewrites entry ids and drops anything else. So a private path or a
real entry id never reaches stats, on first load or on client-side navigation."""

from html import escape
from urllib.parse import urlsplit

from homebrew.settings import Settings

#: The global function `frontend/src/analytics.ts` installs; Umami calls it before every send.
BEFORE_SEND = "homebrewBeforeSend"


def umami_tag(settings: Settings) -> str:
    """The `<script>` tag, or an empty string while analytics is not configured."""
    if not settings.umami_website_id:
        return ""
    domain = urlsplit(settings.public_url).hostname or ""
    src, site = escape(settings.umami_script_url), escape(settings.umami_website_id)
    return (
        f'<script defer src="{src}" data-website-id="{site}" data-domains="{escape(domain)}"'
        ' data-do-not-track="true" data-exclude-search="true"'
        f' data-auto-track="false" data-before-send="{BEFORE_SEND}"></script>'
    )
