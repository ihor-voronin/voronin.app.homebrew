"""The license texts of the open materials: `translation/licenses/*.md` (`HOMEBREW_LICENSES_DIR`; the image carries a
copy at `/app/licenses`).

One `<document key>.md` per open-licensed document (its credit, and its OGL Section 15 notice or its CC-BY
attribution) and `OGL-1.0a.md`, the full Open Game License. The site serves them on `/licenses` (`homebrew.web`), and
the import command refuses a record whose document has no such text (`homebrew.imports`): «no verifiable notice → not
imported».
"""

from collections.abc import Mapping
from pathlib import Path

OGL_KEY = "OGL-1.0a"
#: The heading a document's file has for the license its records are under (`EntrySource.license`).
HEADINGS = {"OGL-1.0a": "## OGL Section 15", "CC-BY-4.0": "## Атрибуція (CC-BY-4.0)"}


def repo_licenses_dir() -> Path:
    """`<repo>/translation/licenses` of a source checkout (`src/homebrew/...` lives beside it)."""
    return Path(__file__).resolve().parents[3] / "translation" / "licenses"


def license_texts(directory: Path) -> dict[str, str]:
    """The markdown of every `*.md` in `directory` by its stem; empty when it is not a directory."""
    if not directory.is_dir():
        return {}
    return {path.stem: path.read_text(encoding="utf-8") for path in sorted(directory.glob("*.md"))}


def missing_license(texts: Mapping[str, str], document_key: str, license_key: str) -> str | None:
    """Why a record of `document_key` under `license_key` may not be published, or `None`: its document's text, the
    heading for that license in it, and for the OGL the license's own text must all be there."""
    text = texts.get(document_key)
    heading = HEADINGS.get(license_key)
    if text is None or heading is None or heading not in text or (license_key == OGL_KEY and OGL_KEY not in texts):
        return f"немає тексту ліцензії {license_key} документа {document_key}"
    return None
