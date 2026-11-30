"""`GET /api/v1/licenses` (the texts of `translation/licenses/*.md`) and the `/licenses` page's head."""

import html
import re
from pathlib import Path

import pytest
from authoring.fakes import FixedClock, at
from fastapi.testclient import TestClient
from identity.identity_fakes import fake_deps, make_settings

from homebrew.main import create_app
from homebrew.web.licenses import repo_licenses_dir

BASE = "https://testserver"
ROOT = Path(__file__).resolve().parents[2]
INDEX = (
    '<!doctype html><html lang="uk"><head><meta charset="utf-8">'
    "<!--app-head--><title>dev</title><!--/app-head-->"
    '</head><body><div id="root"></div></body></html>'
)


def client(**env: str) -> TestClient:
    app = create_app(make_settings(**env), deps=fake_deps(FixedClock(at(2026, 11, 30))))
    return TestClient(app, base_url=BASE, raise_server_exceptions=False)


def test_the_repo_files_are_served_one_document_each_and_the_full_ogl() -> None:
    response = client().get("/api/v1/licenses")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=3600"
    body = response.json()
    files = {path.stem for path in (ROOT / "translation" / "licenses").glob("*.md")} - {"OGL-1.0a"}
    assert [document["key"] for document in body["documents"]] == sorted(files)
    assert body["ogl"]["key"] == "OGL-1.0a"
    assert body["ogl"]["title"] == "OPEN GAME LICENSE Version 1.0a"
    assert "15. COPYRIGHT NOTICE" in body["ogl"]["markdown"]
    assert "END OF LICENSE" in body["ogl"]["markdown"]
    vom = next(document for document in body["documents"] if document["key"] == "vom")
    assert vom["title"] == "Vault of Magic"
    assert "Vault of Magic. Copyright 2021 Open Design LLC" in vom["markdown"]
    assert set(vom) == {"key", "title", "markdown"}


def test_a_directory_of_files_is_read_by_stem_with_the_heading_as_the_title(tmp_path: Path) -> None:
    (tmp_path / "b.md").write_text("# Book B\n\ntext b\n", encoding="utf-8")
    (tmp_path / "a.md").write_text("no heading here\n", encoding="utf-8")
    (tmp_path / "OGL-1.0a.md").write_text("# The OGL\n\nfull text\n", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("not a license", encoding="utf-8")

    body = client(HOMEBREW_LICENSES_DIR=str(tmp_path)).get("/api/v1/licenses").json()

    assert body["documents"] == [
        {"key": "a", "title": "a", "markdown": "no heading here\n"},
        {"key": "b", "title": "Book B", "markdown": "# Book B\n\ntext b\n"},
    ]
    assert body["ogl"] == {"key": "OGL-1.0a", "title": "The OGL", "markdown": "# The OGL\n\nfull text\n"}


def test_a_set_directory_that_is_missing_or_has_no_ogl_refuses_to_start(tmp_path: Path) -> None:
    """Production sets HOMEBREW_LICENSES_DIR: an image without the texts must not serve OGL cards."""
    with pytest.raises(RuntimeError, match=r"OGL-1.0a.md"):
        client(HOMEBREW_LICENSES_DIR=str(tmp_path / "nope"))
    (tmp_path / "deepm.md").write_text("# Deep Magic\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match=r"OGL-1.0a.md"):
        client(HOMEBREW_LICENSES_DIR=str(tmp_path))


def test_a_source_checkout_without_the_files_is_an_empty_answer(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("homebrew.web.licenses.repo_licenses_dir", lambda: tmp_path / "nope")

    body = client().get("/api/v1/licenses").json()

    assert body == {"documents": [], "ogl": None}


def test_the_default_directory_is_the_checkouts_translation_licenses() -> None:
    assert repo_licenses_dir() == ROOT / "translation" / "licenses"


def test_the_page_head_is_indexable_and_named_licenses(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text(INDEX, encoding="utf-8")
    (tmp_path / "assets").mkdir()

    response = client(HOMEBREW_SPA_DIST=str(tmp_path)).get("/licenses")

    assert response.status_code == 200
    assert "<title>Ліцензії · homebrew.voronin.app</title>" in response.text
    assert '<link rel="canonical" href="https://homebrew.voronin.app/licenses">' in response.text
    assert '<meta property="og:title" content="Ліцензії">' in response.text
    assert '<meta name="robots"' not in response.text
    assert "x-robots-tag" not in response.headers
    assert re.search(r'<meta name="description" content="[^"]{60,}"', html.unescape(response.text))
