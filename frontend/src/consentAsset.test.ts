import { existsSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";

import { describe, expect, it } from "vitest";

// The brand's consent.js must reach `dist` unchanged (no fork). Runs against a build, so it checks only when `dist`
// exists: `npm run build && npx vitest run` in CI.
const built = join(__dirname, "..", "dist", "assets", "brand", "consent.js");

describe("dist/assets/brand/consent.js", () => {
  it.skipIf(!existsSync(join(__dirname, "..", "dist", "index.html")))("is byte-equal to the pinned brand's file", () => {
    const brand = join(dirname(createRequire(import.meta.url).resolve("voronin.app.brand/components")), "consent.js");
    expect(existsSync(built)).toBe(true);
    expect(readFileSync(built).equals(readFileSync(brand))).toBe(true);
  });
});
