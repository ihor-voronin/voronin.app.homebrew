"""The brand's consent banner and, through it, Google Analytics 4 (brand `docs/components/Consent.md`,
`docs/guide/analytics.md`): the page carries `consent.js` only when `HOMEBREW_GA_ID` is set. The script is the brand's,
served from the same origin (`/assets/brand/consent.js`, copied from the pinned brand package by the build); until the
visitor chooses «Дозволити аналітику» it loads nothing from Google. It is on every screen of the app (so that the
events work) but never on a status page.

`data-pageview="manual"`: consent.js sends no page view. The app does, on every route and only after consent, with a
path template (`/e/:id`) and a generic title (`frontend/src/analytics.ts`). Card pages are the same SPA, so they are
manual too and carry no `data-path`: a real entry id never appears in the tag."""

from html import escape

from homebrew.settings import Settings

CONSENT_SRC = "/assets/brand/consent.js"


def consent_tag(settings: Settings) -> str:
    """The `<script>` tag, or an empty string while analytics is not configured."""
    if not settings.ga_id:
        return ""
    privacy = f"{settings.id_issuer.rstrip('/')}/privacy"
    return (
        f'<script defer src="{CONSENT_SRC}" data-ga="{escape(settings.ga_id)}"'
        f' data-privacy="{escape(privacy)}" data-pageview="manual"></script>'
    )
