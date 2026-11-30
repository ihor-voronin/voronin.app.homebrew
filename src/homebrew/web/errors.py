"""Error reporting to Sentry (EU), with privacy scrubbing.

Server side: `init_error_reporting` starts the Sentry SDK only when `HOMEBREW_SENTRY_DSN` is set (the SDK is not even
imported otherwise: it costs memory in a 192 MB container). `report_unhandled` is what the 500 handler calls
(`homebrew.web.problem`). Which exceptions are expected failures (answered as 4xx problems, never reported) is a
single list, `EXPECTED_ERRORS` in `homebrew.main`, handed to `init_error_reporting`: the web layer imports no context.

What leaves the process, whatever an integration attaches (`scrub_event`, the SDK's `before_send`):
 - no `user`, `server_name`, `extra`; `contexts` only the SDK's own `runtime`, `os` and `trace`;
 - of the request only `url` (no query, no fragment) and `method`: no cookies, headers, body, query string, env;
 - of a breadcrumb only its type, category, level, time, message and a few fixed `data` keys (urls without query);
 - no stack-frame variables (they would hold drafts, names, subs);
 - every entry id (`hb-` and ten letters of `[a-z2-7]`) in any string is `[id]`, so `/e/hb-abcdefghij/edit` is
   `/e/[id]/edit`. A `link` entry's id is a capability (anyone with it can read the card), so it stays home too.
Names of entries, display names, emails and `sub` are never attached by this code; Sentry filters emails and
the usual keys on its side as well (stats guide `docs/errors.md`).

The browser's half is a JSON data block (`<script type="application/json" id="homebrew-errors">`, not executable, so a
CSP needs no `unsafe-inline` or nonce for it), written into the page head by `sentry_script` for the SPA's
pages only (never a status page); `frontend/src/errors.ts` reads it.
"""

import json
import re
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from homebrew.settings import Settings

ENVIRONMENT = "production"
#: Longest free text (an exception message) that is sent.
MAX_TEXT = 200
DATA_ID = "homebrew-errors"

#: An entry id, wherever it appears.
ENTRY_ID = re.compile(r"hb-[a-z2-7]{10}")
ID_TEMPLATE = "[id]"
#: The contexts the SDK fills itself; any other (added by an integration or by code) is dropped.
KEPT_CONTEXTS = frozenset({"runtime", "os", "trace"})
#: The only `data` keys of a breadcrumb that survive (no bodies, no headers, no text typed by a person).
KEPT_CRUMB_DATA = frozenset({"url", "method", "status_code", "reason", "from", "to"})
#: Event keys that are dropped whole.
DROPPED = ("user", "server_name", "extra")
DROPPED_REQUEST = ("cookies", "headers", "data", "query_string", "env")

_active = False

type Event = dict[str, Any]
type Hint = dict[str, Any]


def _template(text: str) -> str:
    return ENTRY_ID.sub(ID_TEMPLATE, text)


def _walk(value: Any) -> Any:
    """Entry ids replaced in every string of a JSON-like structure."""
    if isinstance(value, str):
        return _template(value)
    if isinstance(value, dict):
        return {key: _walk(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_walk(item) for item in value]
    return value


def _bare(url: str) -> str:
    """A url without query and fragment."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def _crumb(crumb: dict[str, Any]) -> dict[str, Any]:
    data = crumb.get("data")
    if isinstance(data, dict):
        kept = {key: value for key, value in data.items() if key in KEPT_CRUMB_DATA}
        for key in ("url", "from", "to"):
            if isinstance(kept.get(key), str):
                kept[key] = _bare(kept[key])
        crumb = {**crumb, "data": kept}
    return crumb


def _scrub_texts(event: Event) -> None:
    """Free text can carry data (a psycopg message has `DETAIL: Key (sub)=(...)`, a validation message echoes input).
    An exception that is not homebrew's own is reduced to its type name; homebrew's own keep their text, cut."""
    for item in (event.get("exception") or {}).get("values") or []:
        module = str(item.get("module") or "")
        if module == "homebrew" or module.startswith("homebrew."):
            if isinstance(item.get("value"), str):
                item["value"] = _template(item["value"])[:MAX_TEXT]
        else:
            item["value"] = item.get("type") or "Exception"
    if isinstance(event.get("message"), str):
        event["message"] = _template(event["message"])[:MAX_TEXT]
    logentry = event.get("logentry")
    if isinstance(logentry, dict):
        logentry.pop("params", None)
        for key in ("message", "formatted"):
            if isinstance(logentry.get(key), str):
                logentry[key] = _template(logentry[key])[:MAX_TEXT]


def _scrub_request(request: Any) -> None:
    if not isinstance(request, dict):
        return
    for key in DROPPED_REQUEST:
        request.pop(key, None)
    if isinstance(request.get("url"), str):
        request["url"] = _bare(request["url"])


def _scrub_breadcrumbs(event: Event) -> None:
    crumbs = event.get("breadcrumbs")
    values = crumbs.get("values") if isinstance(crumbs, dict) else crumbs
    if not isinstance(values, list):
        return
    cleaned = [_crumb(crumb) for crumb in values if isinstance(crumb, dict)]
    if isinstance(crumbs, dict):
        crumbs["values"] = cleaned
    else:
        event["breadcrumbs"] = cleaned


def scrub_event(event: Event, hint: Hint, expected: tuple[type[BaseException], ...] = ()) -> Event | None:
    """The SDK's `before_send`: the scrubbed event, or `None` for an expected failure."""
    exc_info = hint.get("exc_info")
    if expected and exc_info and exc_info[0] is not None and issubclass(exc_info[0], expected):
        return None

    for key in DROPPED:
        event.pop(key, None)
    _scrub_request(event.get("request"))
    contexts = event.get("contexts")
    if isinstance(contexts, dict):
        event["contexts"] = {key: value for key, value in contexts.items() if key in KEPT_CONTEXTS}
    _scrub_breadcrumbs(event)
    for section in ("exception", "threads"):
        for item in (event.get(section) or {}).get("values") or []:
            for frame in (item.get("stacktrace") or {}).get("frames") or []:
                frame.pop("vars", None)
    _scrub_texts(event)
    result = _walk(event)
    assert isinstance(result, dict)
    return result


def init_error_reporting(
    settings: Settings, expected: tuple[type[BaseException], ...], *, transport: Any | None = None
) -> bool:
    """Starts the SDK when `settings.sentry_dsn` is set; returns whether it did. `transport` is for tests."""
    global _active  # noqa: PLW0603
    if not settings.sentry_dsn:
        _active = False
        return False
    import sentry_sdk  # noqa: PLC0415
    from sentry_sdk.integrations.fastapi import FastApiIntegration  # noqa: PLC0415
    from sentry_sdk.integrations.logging import LoggingIntegration  # noqa: PLC0415
    from sentry_sdk.integrations.starlette import StarletteIntegration  # noqa: PLC0415

    def before_send(event: Any, hint: Any) -> Any:
        return scrub_event(event, hint, expected)

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        release=settings.release,
        environment=ENVIRONMENT,
        traces_sample_rate=0,
        profiles_sample_rate=0,
        send_default_pii=False,
        max_request_body_size="never",
        include_local_variables=False,
        ignore_errors=list(expected),
        before_send=before_send,
        # Log lines (the 500 handler logs the traceback) are neither events nor breadcrumbs: the handler reports.
        integrations=[
            StarletteIntegration(),
            FastApiIntegration(),
            LoggingIntegration(level=None, event_level=None),
        ],
        transport=transport,
    )
    _active = True
    return True


def report_unhandled(exc: BaseException) -> None:
    """Reports an unexpected exception (called by the 500 handler); nothing without a DSN."""
    if not _active:
        return
    import sentry_sdk  # noqa: PLC0415

    sentry_sdk.capture_exception(exc)


def sentry_script(settings: Settings) -> str:
    """The JSON data block with the browser DSN, or an empty string while `HOMEBREW_SENTRY_WEB_DSN` is not set.
    The DSN is a public, send-only key; `<`, `>` and `&` are escaped so that the JSON cannot close the tag."""
    if not settings.sentry_web_dsn:
        return ""
    config = {"dsn": settings.sentry_web_dsn, "release": settings.release, "environment": ENVIRONMENT}
    text = json.dumps(config, ensure_ascii=False, separators=(",", ":"))
    text = text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return f'<script type="application/json" id="{DATA_ID}">{text}</script>'
