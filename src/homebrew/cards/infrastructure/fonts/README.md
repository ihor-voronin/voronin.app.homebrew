# Card fonts

Alegreya Bold, Alegreya Sans Regular and Bold (Juan Pablo del Peral, Huerta Tipografica), SIL Open Font
License 1.1 (`OFL.txt`).

The `.ttf` files are the latin and cyrillic subsets of the `@fontsource/alegreya*` packages (woff2) merged per
weight with fontTools, so Pillow can load them without a runtime conversion:

    uv run --with fonttools --with brotli python merge.py   # TTFont(woff2).flavor = None; Merger().merge([latin, cyrillic])
