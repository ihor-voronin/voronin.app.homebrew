"""`uv run python -m tools.open5e.fetch [--refresh]`: pulls the taken documents' spells, magic items and feats.

Writes `var/open5e/raw/documents.json` (per taken document: title, publisher, author, licenses, game system,
permalink) and `var/open5e/raw/<endpoint>/<document>.json` (the API's records, sorted by key), and, for the taken
documents in `V1_DOCUMENTS`, Open5e v1's spells of the same book as `var/open5e/raw/v1/spells/<document>.json`
(sorted by slug; `map` takes a spell's classes from their `dnd_class` where v2 lists none). Every API page is
cached under `var/open5e/raw/.http/`, so a re-run (or a run after an interruption) asks only for what it does not
have; `--refresh` empties that cache first.

Polite to the API: one request at a time, a pause between requests, retries with a growing wait (honouring
`Retry-After`) on 429, 5xx and network errors. A listing whose records do not add up to the API's `count` (a page
shifted while it was read) is an error: run again with `--refresh`.
"""

import argparse
import hashlib
import json
import logging
import shutil
import sys
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from tools.open5e.common import (
    API,
    API_V1,
    INCLUDED,
    KINDS,
    RAW_DIR,
    V1_DOCUMENTS,
    V1_SPELLS,
    Kind,
    read_json,
    write_json,
)

logger = logging.getLogger("tools.open5e.fetch")

USER_AGENT = "open5e-import-tool/1.0"
PAGE_SIZE = 500
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
#: The document fields kept in `documents.json`.
DOCUMENT_FIELDS = ("name", "display_name", "publisher", "author", "licenses", "gamesystem", "permalink")

#: Reads a URL's body; raises `HTTPError` for an HTTP error status, `URLError`/`OSError` when it cannot connect.
Transport = Callable[[str], bytes]


class FetchError(Exception):
    """The API answered something the fetch cannot use."""


def urllib_transport(url: str) -> bytes:
    request = Request(url, headers={"Accept": "application/json", "User-Agent": USER_AGENT})
    with urlopen(request, timeout=60) as response:  # `Client` passes only API (https) URLs
        return response.read()


@dataclass(frozen=True)
class Pace:
    """`delay` seconds between network requests; `retries` more tries, waiting `backoff`, 2×, 4×… seconds."""

    delay: float = 0.5
    retries: int = 5
    backoff: float = 2.0


class Client:
    """GETs JSON from the API: cached by URL under `cache_dir` (None: no cache), one request at a time at `pace`."""

    def __init__(
        self,
        cache_dir: Path | None,
        transport: Transport = urllib_transport,
        *,
        sleep: Callable[[float], None] = time.sleep,
        pace: Pace = Pace(),
    ) -> None:
        self._cache_dir = cache_dir
        self._transport = transport
        self._sleep = sleep
        self._delay = pace.delay
        self._retries = pace.retries
        self._backoff = pace.backoff
        self._requested = False
        self.requests = 0

    def get_json(self, url: str) -> dict:
        if not url.startswith((API, API_V1)):
            raise FetchError(f"not an Open5e API URL: {url}")
        cached = None
        if self._cache_dir is not None:
            cached = self._cache_dir / (hashlib.sha256(url.encode()).hexdigest() + ".json")
        if cached is not None and cached.exists():
            return read_json(cached)  # type: ignore[return-value]
        data = _json_object(self._fetch(url), url)
        if cached is not None:
            write_json(cached, data)
        return data

    def pages(self, url: str) -> Iterator[dict]:
        """The pages of a listing, following `next` (only to the API itself)."""
        next_url: str | None = url
        while next_url:
            page = self.get_json(next_url)
            yield page
            next_url = page.get("next")
            if next_url is not None and not isinstance(next_url, str):
                raise FetchError(f"{url}: `next` is not a URL: {next_url!r}")

    def _fetch(self, url: str) -> bytes:
        for attempt in range(self._retries + 1):
            if self._requested:
                self._sleep(self._delay)
            self._requested = True
            self.requests += 1
            try:
                return self._transport(url)
            except HTTPError as error:
                if error.code not in RETRY_STATUSES or attempt == self._retries:
                    raise
                wait = _retry_after(error) or self._backoff * 2**attempt
                logger.warning("%s: HTTP %s, retrying in %.0f s", url, error.code, wait)
            except (URLError, OSError) as error:
                if attempt == self._retries:
                    raise
                wait = self._backoff * 2**attempt
                logger.warning("%s: %s, retrying in %.0f s", url, error, wait)
            self._sleep(wait)
        raise AssertionError("unreachable")  # pragma: no cover


def listing(client: Client, url: str, key: str = "key") -> list[dict]:
    """All records of a listing; `FetchError` when they do not add up to the API's `count` or repeat a `key` (v2's
    `key`, v1's `slug`)."""
    records: list[dict] = []
    count = None
    for page in client.pages(url):
        count = page.get("count")
        results = page.get("results")
        if not isinstance(results, list):
            raise FetchError(f"{url}: a page without `results`")
        records += results
    keys = [record.get(key) for record in records]
    if len(set(keys)) != len(keys) or len(keys) != count:
        raise FetchError(
            f"{url}: {len(set(keys))} distinct keys in {len(keys)} records, the API counts {count}: "
            "run again with --refresh"
        )
    return records


def fetch_documents(client: Client, included: Sequence[str] = INCLUDED) -> dict[str, dict]:
    """The taken documents' metadata by key, in `included` order; `FetchError` when one is not in the API."""
    found = {record["key"]: record for record in listing(client, f"{API}documents/?limit=100")}
    missing = [key for key in included if key not in found]
    if missing:
        raise FetchError(f"documents missing from the API: {', '.join(missing)}")
    return {key: {field: found[key].get(field) for field in DOCUMENT_FIELDS} for key in included}


def fetch_kind(client: Client, kind: Kind, documents: Sequence[str]) -> dict[str, list[dict]]:
    """The kind's records per document (sorted by key). Filtered by `document.key` here in any case: the server's
    filter is only a shortcut where the endpoint honours it."""
    if kind.server_filter:
        fetched = [
            record
            for document in documents
            for record in listing(client, f"{API}{kind.endpoint}/?document__key={document}&limit={PAGE_SIZE}")
        ]
    else:
        fetched = listing(client, f"{API}{kind.endpoint}/?limit={PAGE_SIZE}")
    by_document: dict[str, list[dict]] = {document: [] for document in documents}
    for record in fetched:
        document = (record.get("document") or {}).get("key")
        if document in by_document:
            by_document[document].append(record)
    return {document: sorted(records, key=lambda r: r["key"]) for document, records in by_document.items()}


def fetch_v1_spells(client: Client, raw_dir: Path, included: Sequence[str] = INCLUDED) -> dict[str, int]:
    """Writes Open5e v1's spells of each taken document in `V1_DOCUMENTS` (by its v1 document) as
    `<V1_SPELLS>/<document>.json`; the spell counts per (v2) document. `FetchError` when a v1 document is not in the
    API. Filtered by `document__slug` here in any case, like `fetch_kind`."""
    wanted = {document: V1_DOCUMENTS[document] for document in included if document in V1_DOCUMENTS}
    found = {record.get("slug") for record in listing(client, f"{API_V1}documents/?limit=100", key="slug")}
    missing = [slug for slug in wanted.values() if slug not in found]
    if missing:
        raise FetchError(f"v1 documents missing from the API: {', '.join(missing)}")
    counts: dict[str, int] = {}
    for document, slug in wanted.items():
        url = f"{API_V1}spells/?document__slug={slug}&limit={PAGE_SIZE}"
        records = [record for record in listing(client, url, key="slug") if record.get("document__slug") == slug]
        records.sort(key=lambda r: r["slug"])
        write_json(
            raw_dir / V1_SPELLS / f"{document}.json",
            {"document": document, "v1_document": slug, "count": len(records), "results": records},
        )
        counts[document] = len(records)
    return counts


def fetch_all(client: Client, raw_dir: Path, included: Sequence[str] = INCLUDED) -> dict[str, dict[str, int]]:
    """Writes `documents.json`, every `<endpoint>/<document>.json` and v1's spells (`fetch_v1_spells`); the record
    counts per endpoint (`v1/spells` for v1's) and document."""
    documents = fetch_documents(client, included)
    write_json(raw_dir / "documents.json", documents)
    counts: dict[str, dict[str, int]] = {}
    for kind in KINDS:
        per_document = fetch_kind(client, kind, list(documents))
        counts[kind.endpoint] = {}
        for document, records in per_document.items():
            write_json(
                raw_dir / kind.endpoint / f"{document}.json",
                {"document": document, "endpoint": kind.endpoint, "count": len(records), "results": records},
            )
            counts[kind.endpoint][document] = len(records)
    counts[V1_SPELLS] = fetch_v1_spells(client, raw_dir, list(documents))
    return counts


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.open5e.fetch", description=__doc__.split("\n")[0])
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR, help="where to write (default: var/open5e/raw)")
    parser.add_argument("--refresh", action="store_true", help="empty the HTTP page cache first")
    parser.add_argument("--delay", type=float, default=0.5, help="seconds between requests (default 0.5)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    cache = args.raw_dir / ".http"
    if args.refresh and cache.exists():
        shutil.rmtree(cache)
    client = Client(cache, pace=Pace(delay=args.delay))
    try:
        counts = fetch_all(client, args.raw_dir)
    except (FetchError, HTTPError, URLError, OSError) as error:
        logger.error("fetch failed: %s", error)
        return 1
    for endpoint, per_document in counts.items():
        logger.info("%s: %s", endpoint, ", ".join(f"{doc} {n}" for doc, n in per_document.items()))
    logger.info("%d network requests; written to %s", client.requests, args.raw_dir)
    return 0


def _json_object(body: bytes, url: str) -> dict:
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        raise FetchError(f"{url}: not JSON: {error}") from None
    if not isinstance(data, dict):
        raise FetchError(f"{url}: not a JSON object")
    return data


def _retry_after(error: HTTPError) -> float | None:
    value = error.headers.get("Retry-After") if error.headers else None
    try:
        return max(0.0, float(value)) if value is not None else None
    except ValueError:
        return None


if __name__ == "__main__":
    sys.exit(main())
