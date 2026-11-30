"""`GET /api/v1/licenses`: the license texts the site shows on `/licenses`.

They are the files of `translation/licenses/` (`HOMEBREW_LICENSES_DIR`; the image carries a copy; see
`homebrew.shared.licenses`): one `<document key>.md` per open-licensed document (its credit and its OGL Section 15
notice, verbatim) and `OGL-1.0a.md`, the full text of the Open Game License. The page renders the markdown itself (as
text, never as HTML); a card links `/licenses#<document key>`. Read once at startup: the files only change with a
release.

`HOMEBREW_LICENSES_DIR` set (production) must be a directory with `OGL-1.0a.md`, or the app refuses to start, as for
the contract: it serves cards under the OGL, so it must serve the OGL. Not set (a source checkout, a test), a missing
directory is an empty answer.
"""

import logging
from pathlib import Path

from fastapi import APIRouter, FastAPI, Response

from homebrew.shared.licenses import OGL_KEY, license_texts, repo_licenses_dir

logger = logging.getLogger("homebrew.web")

CACHE = {"Cache-Control": "public, max-age=3600"}

__all__ = ["OGL_KEY", "install_licenses", "load_licenses", "repo_licenses_dir"]


def _document(key: str, markdown: str) -> dict[str, str]:
    first = markdown.lstrip().splitlines()[0] if markdown.strip() else ""
    title = first.lstrip("#").strip() if first.startswith("#") else ""
    return {"key": key, "title": title or key, "markdown": markdown}


def load_licenses(directory: Path) -> dict:
    """`{"documents": [{key, title, markdown}, ...] by key, "ogl": {key, title, markdown} | None}`."""
    texts = license_texts(directory)
    if not texts:
        logger.warning("%s has no license texts: /licenses is empty", directory)
    ogl = _document(OGL_KEY, texts[OGL_KEY]) if OGL_KEY in texts else None
    return {"documents": [_document(key, text) for key, text in texts.items() if key != OGL_KEY], "ogl": ogl}


def install_licenses(app: FastAPI, directory: Path | None) -> None:
    """`directory`: `HOMEBREW_LICENSES_DIR`; `None` is the checkout's (lenient). Raises `RuntimeError` for a set
    directory that is missing or has no `OGL-1.0a.md`."""
    licenses = load_licenses(directory or repo_licenses_dir())
    if directory is not None and licenses["ogl"] is None:
        raise RuntimeError(f"HOMEBREW_LICENSES_DIR {directory}: no {OGL_KEY}.md (the license texts must ship)")
    router = APIRouter(prefix="/api/v1/licenses", tags=["licenses"])

    @router.get("")
    def get_licenses(response: Response) -> dict:
        response.headers.update(CACHE)
        return licenses

    app.include_router(router)
