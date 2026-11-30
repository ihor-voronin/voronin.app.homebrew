"""The self-hosted Umami script tag (brand `docs/guide/analytics.md`): present only when `HOMEBREW_UMAMI_WEBSITE_ID`
is set, without cookies, and respecting Do Not Track."""

from html import escape
from urllib.parse import urlsplit

from homebrew.settings import Settings


def umami_tag(settings: Settings) -> str:
    """The `<script>` tag, or an empty string while analytics is not configured."""
    if not settings.umami_website_id:
        return ""
    domain = urlsplit(settings.public_url).hostname or ""
    src, site = escape(settings.umami_script_url), escape(settings.umami_website_id)
    return (
        f'<script defer src="{src}" data-website-id="{site}" data-domains="{escape(domain)}"'
        ' data-do-not-track="true" data-exclude-search="false"></script>'
    )
