# Card fonts

Alegreya Bold, Alegreya Sans Regular and Bold (Juan Pablo del Peral, Huerta Tipografica), SIL Open Font
License 1.1 (`OFL.txt`).

The `.ttf` files are the latin and cyrillic subsets of the `@fontsource/alegreya*` packages (woff2) merged per
weight with fontTools, so Pillow can load them without a runtime conversion. To redo them, in a scratch directory:

    for pkg in alegreya alegreya-sans; do mkdir -p $pkg && tar -xzf "$(npm pack -q @fontsource/$pkg)" -C $pkg --strip-components=1; done
    uv run --with fonttools --with brotli python - <<'EOF'
    from fontTools.merge import Merger
    from fontTools.ttLib import TTFont

    FONTS = {
        "Alegreya-Bold.ttf": "alegreya/files/alegreya-{subset}-700-normal.woff2",
        "AlegreyaSans-Regular.ttf": "alegreya-sans/files/alegreya-sans-{subset}-400-normal.woff2",
        "AlegreyaSans-Bold.ttf": "alegreya-sans/files/alegreya-sans-{subset}-700-normal.woff2",
    }
    for target, pattern in FONTS.items():
        parts = []
        for subset in ("latin", "cyrillic"):
            font = TTFont(pattern.format(subset=subset))
            font.flavor = None  # woff2 -> plain TrueType
            font.save(f"{subset}.ttf")
            parts.append(f"{subset}.ttf")
        Merger().merge(parts).save(target)
    EOF

No script is kept in the repo: the fonts change only with a new Alegreya release.
