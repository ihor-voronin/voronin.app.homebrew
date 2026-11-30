"""`GET /api/v1/licenses`: the license texts the site shows on `/licenses`.

They are the files of `translation/licenses/` (`HOMEBREW_LICENSES_DIR`; the image carries a copy): one `<document
key>.md` per open-licensed document (its credit and its OGL Section 15 notice, verbatim) and `OGL-1.0a.md`, the full
text of the Open Game License. The page renders the markdown itself (as text, never as HTML); a card links
`/licenses#<document key>`. Read once at startup: the files only change with a release. A missing directory is an
empty answer, not an error (a source checkout without the files, a test).
"""

import logging
from pathlib import Path

from fastapi import APIRouter, FastAPI, Response

logger = logging.getLogger("homebrew.web")

OGL_KEY = "OGL-1.0a"
CACHE = {"Cache-Control": "public, max-age=3600"}


def repo_licenses_dir() -> Path:
    """`<repo>/translation/licenses` of a source checkout (`src/homebrew/...` lives beside it)."""
    return Path(__file__).resolve().parents[3] / "translation" / "licenses"


def _document(path: Path) -> dict[str, str]:
    markdown = path.read_text(encoding="utf-8")
    first = markdown.lstrip().splitlines()[0] if markdown.strip() else ""
    title = first.lstrip("#").strip() if first.startswith("#") else ""
    return {"key": path.stem, "title": title or path.stem, "markdown": markdown}


def load_licenses(directory: Path) -> dict:
    """`{"documents": [{key, title, markdown}, ...] by key, "ogl": {key, title, markdown} | None}`."""
    if not directory.is_dir():
        logger.warning("HOMEBREW_LICENSES_DIR %s is not a directory: /licenses has no texts", directory)
        return {"documents": [], "ogl": None}
    files = sorted(directory.glob("*.md"))
    ogl = next((_document(path) for path in files if path.stem == OGL_KEY), None)
    return {"documents": [_document(path) for path in files if path.stem != OGL_KEY], "ogl": ogl}


def install_licenses(app: FastAPI, directory: Path | None) -> None:
    licenses = load_licenses(directory or repo_licenses_dir())
    router = APIRouter(prefix="/api/v1/licenses", tags=["licenses"])

    @router.get("")
    def get_licenses(response: Response) -> dict:
        response.headers.update(CACHE)
        return licenses

    app.include_router(router)
