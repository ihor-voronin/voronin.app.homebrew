#!/usr/bin/env python3
"""The CSP sources of the inline scripts in the brand status pages (`src/homebrew/web/status_pages/*.html`).

deploy/site.caddy allows exactly these in `script-src`; tests/test_deploy_files.py fails when a page's inline
script changes (a new brand copy) and site.caddy was not updated. Print them:

    python scripts/csp_hashes.py
"""

from __future__ import annotations

import base64
import hashlib
import re
import sys
from pathlib import Path

PAGES = Path(__file__).resolve().parents[1] / "src" / "homebrew" / "web" / "status_pages"
#: An inline script: a <script> without a `src` attribute (`data-src` is not one) whose body the browser runs
#: (JSON data blocks never appear here).
INLINE_SCRIPT = re.compile(r"<script(?![^>]*\ssrc\s*=)[^>]*>(.*?)</script>", re.DOTALL | re.IGNORECASE)


def script_sources(pages: Path = PAGES) -> list[str]:
    """`'sha256-…'` of every distinct inline script body, sorted."""
    found = set()
    for page in sorted(pages.glob("*.html")):
        for body in INLINE_SCRIPT.findall(page.read_text(encoding="utf-8")):
            digest = base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode("ascii")
            found.add(f"'sha256-{digest}'")
    return sorted(found)


if __name__ == "__main__":
    sys.stdout.write(" ".join(script_sources()) + "\n")
