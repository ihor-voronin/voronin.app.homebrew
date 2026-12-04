"""`tools.open5e.fetch` on a fake transport: no test reaches the network."""

import io
import json
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest

from tools.open5e.common import API, API_V1, KIND_BY_ENDPOINT, V1_DOCUMENTS
from tools.open5e.fetch import Client, FetchError, Pace, fetch_all, fetch_kind, fetch_v1_spells, listing


class FakeApi:
    """Serves `pages` (URL → JSON object, or a list of exceptions to raise first) and records the requests."""

    def __init__(self, pages: dict) -> None:
        self.pages = pages
        self.requested: list[str] = []

    def __call__(self, url: str) -> bytes:
        self.requested.append(url)
        answer = self.pages[url]
        if isinstance(answer, list) and answer and isinstance(answer[0], Exception):
            raise answer.pop(0)
        if isinstance(answer, list):
            answer = answer[0]
        return json.dumps(answer).encode()


def page(results: list, count: int, next_url: str | None = None) -> dict:
    return {"count": count, "next": next_url, "previous": None, "results": results}


def record(key: str, document: str) -> dict:
    return {"key": key, "name": key, "document": {"key": document}}


def client(api: FakeApi, cache: Path | None = None, sleeps: list | None = None) -> Client:
    return Client(cache, api, sleep=(sleeps.append if sleeps is not None else lambda _: None), pace=Pace())


def http_error(code: int, retry_after: str | None = None) -> HTTPError:
    headers = {"Retry-After": retry_after} if retry_after else {}
    return HTTPError("u", code, "error", headers, io.BytesIO())  # type: ignore[arg-type]


def test_listing_follows_next_and_checks_the_count():
    first, second = f"{API}spells/?limit=2", f"{API}spells/?limit=2&page=2"
    api = FakeApi({first: page([record("a", "x"), record("b", "x")], 3, second), second: page([record("c", "x")], 3)})
    assert [r["key"] for r in listing(client(api), first)] == ["a", "b", "c"]
    assert api.requested == [first, second]


def test_listing_that_does_not_add_up_is_an_error():
    url = f"{API}spells/?limit=2"
    api = FakeApi({url: page([record("a", "x"), record("a", "x")], 2)})
    with pytest.raises(FetchError, match="--refresh"):
        listing(client(api), url)


def test_next_outside_the_api_is_refused():
    url = f"{API}spells/"
    api = FakeApi({url: page([record("a", "x")], 2, "https://example.org/steal")})
    with pytest.raises(FetchError, match="not an Open5e API URL"):
        listing(client(api), url)


def test_cache_answers_without_the_network(tmp_path: Path):
    url = f"{API}feats/"
    api = FakeApi({url: page([record("a", "x")], 1)})
    assert client(api, tmp_path).get_json(url) == client(api, tmp_path).get_json(url)
    assert api.requested == [url]


def test_retries_with_backoff_and_retry_after_then_succeeds():
    url = f"{API}spells/"
    api = FakeApi({url: [http_error(503), URLError("reset"), http_error(429, "7"), page([], 0)]})
    sleeps: list[float] = []
    assert client(api, sleeps=sleeps).get_json(url)["count"] == 0
    # A pause before every request after the first; the waits: 2 s, 4 s, then Retry-After's 7 s.
    assert sleeps == [2.0, 0.5, 4.0, 0.5, 7.0, 0.5]


def test_a_client_error_is_not_retried():
    url = f"{API}spells/"
    api = FakeApi({url: [http_error(404), page([], 0)]})
    with pytest.raises(HTTPError):
        client(api).get_json(url)
    assert len(api.requested) == 1


def test_magic_items_are_split_by_document_here():
    url = f"{API}magicitems/?limit=500"
    records = [record("vom_b", "vom"), record("srd_a", "srd-2014"), record("vom_a", "vom")]
    api = FakeApi({url: page(records, 3)})
    found = fetch_kind(client(api), KIND_BY_ENDPOINT["magicitems"], ["vom", "kp"])
    assert {doc: [r["key"] for r in rs] for doc, rs in found.items()} == {"vom": ["vom_a", "vom_b"], "kp": []}


def test_server_filtered_kind_still_checks_the_document():
    url = f"{API}feats/?document__key=toh&limit=500"
    api = FakeApi({url: page([record("toh_a", "toh"), record("srd_b", "srd-2014")], 2)})
    found = fetch_kind(client(api), KIND_BY_ENDPOINT["feats"], ["toh"])
    assert [r["key"] for r in found["toh"]] == ["toh_a"]


def test_fetch_all_writes_documents_and_raw_files(tmp_path: Path):
    document = {
        "key": "toh",
        "name": "Tome of Heroes",
        "display_name": "Tome of Heroes",
        "publisher": {"name": "Kobold Press", "key": "kobold-press"},
        "author": "Kelly Pawlik",
        "licenses": [{"name": "OGL", "key": "ogl-10a"}],
        "gamesystem": {"name": "5th Edition 2014", "key": "5e-2014"},
        "permalink": "https://koboldpress.com/",
        "desc": "not kept",
    }
    api = FakeApi(
        {
            f"{API}documents/?limit=100": page([document, {"key": "srd-2014"}], 2),
            f"{API}spells/?document__key=toh&limit=500": page([record("toh_s", "toh")], 1),
            f"{API}magicitems/?limit=500": page([record("toh_i", "toh")], 1),
            f"{API}feats/?document__key=toh&limit=500": page([], 0),
            f"{API}backgrounds/?document__key=toh&limit=500": page([record("toh_bg", "toh")], 1),
            f"{API}species/?document__key=toh&limit=500": page([record("toh_sp", "toh")], 1),
            f"{API}classes/?document__key=toh&limit=500": page([record("toh_sub", "toh")], 1),
            f"{API_V1}documents/?limit=100": page([v1_document("toh")], 1),
            f"{API_V1}spells/?document__slug=toh&limit=500": page([v1_spell("ambush-chute", "toh")], 1),
        }
    )
    counts = fetch_all(client(api), tmp_path, included=("toh",))
    assert counts == {
        "spells": {"toh": 1},
        "magicitems": {"toh": 1},
        "feats": {"toh": 0},
        "backgrounds": {"toh": 1},
        "species": {"toh": 1},
        "classes": {"toh": 1},
        "v1/spells": {"toh": 1},
    }
    documents = json.loads((tmp_path / "documents.json").read_text(encoding="utf-8"))
    assert list(documents) == ["toh"] and "desc" not in documents["toh"]
    assert documents["toh"]["author"] == "Kelly Pawlik"
    raw = json.loads((tmp_path / "magicitems" / "toh.json").read_text(encoding="utf-8"))
    assert raw["count"] == 1 and raw["results"][0]["key"] == "toh_i"


def test_a_taken_document_missing_from_the_api_is_an_error(tmp_path: Path):
    api = FakeApi({f"{API}documents/?limit=100": page([{"key": "srd-2014"}], 1)})
    with pytest.raises(FetchError, match="toh"):
        fetch_all(client(api), tmp_path, included=("toh",))


# --- Open5e v1's spells (their `dnd_class`) ----------------------------------


def v1_document(slug: str) -> dict:
    return {"slug": slug, "title": slug, "v2_related_key": slug}


def v1_spell(slug: str, document: str, dnd_class: str = "Wizard") -> dict:
    return {"slug": slug, "name": slug, "level_int": 1, "dnd_class": dnd_class, "document__slug": document}


def test_v1_documents_are_the_taken_books():
    # Open5e v1's document for each taken v2 document whose spells v2 lists without classes.
    # deepmx, wz and kp since the owner's decision of 2026-12-04
    assert V1_DOCUMENTS == {
        "deepm": "dmag",
        "toh": "toh",
        "a5e-ag": "a5e",
        "deepmx": "dmag-e",
        "wz": "warlock",
        "kp": "kp",
    }


def test_the_client_takes_v1_urls_too():
    url = f"{API_V1}documents/?limit=100"
    api = FakeApi({url: page([v1_document("toh")], 1)})
    assert client(api).get_json(url)["count"] == 1


def test_v1_spells_are_written_under_the_v2_document_paged_and_checked_for_their_book(tmp_path: Path):
    first = f"{API_V1}spells/?document__slug=dmag&limit=500"
    second = f"{API_V1}spells/?document__slug=dmag&limit=500&page=2"
    api = FakeApi(
        {
            f"{API_V1}documents/?limit=100": page([v1_document("dmag"), v1_document("toh")], 2),
            first: page([v1_spell("b", "dmag"), v1_spell("other-book", "dmag-e")], 3, second),
            second: page([v1_spell("a", "dmag", "Sorceror, Wizard")], 3),
        }
    )
    counts = fetch_v1_spells(client(api), tmp_path, included=("deepm", "vom"))
    assert counts == {"deepm": 2}  # vom: no v1 document taken for it
    raw = json.loads((tmp_path / "v1" / "spells" / "deepm.json").read_text(encoding="utf-8"))
    assert raw["document"] == "deepm" and raw["v1_document"] == "dmag" and raw["count"] == 2
    assert [r["slug"] for r in raw["results"]] == ["a", "b"]
    assert raw["results"][0]["dnd_class"] == "Sorceror, Wizard"


def test_a_v1_document_missing_from_the_api_is_an_error(tmp_path: Path):
    api = FakeApi({f"{API_V1}documents/?limit=100": page([v1_document("toh")], 1)})
    with pytest.raises(FetchError, match="dmag"):
        fetch_v1_spells(client(api), tmp_path, included=("deepm",))
