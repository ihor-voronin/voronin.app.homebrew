import { readFileSync, readdirSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";

import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

// In development the API lives on 8000, in production on the same origin, so the proxy is dev-only.
const api = process.env.VITE_API_TARGET ?? "http://127.0.0.1:8000";

/**
 * The brand's homebrew files (`og.png`, the mark, favicons, icons) go to `/assets/brand/`: the server uses
 * `/assets/brand/og.png` as the landing's og:image. They are read from the pinned `voronin.app.brand` package,
 * so there is no second copy of them in the repository. The brand's `consent.js` (the analytics banner) goes there
 * too, unchanged: the server adds it to the page only when `HOMEBREW_GA_ID` is set.
 */
function brandAssets(): Plugin {
  // The package exports `./assets/*` only, so the folder is found through one of its files.
  const folder = dirname(createRequire(import.meta.url).resolve("voronin.app.brand/assets/projects/homebrew/og.png"));
  const names = readdirSync(folder).filter((name) => !name.startsWith("telegram-"));
  // `./components` resolves to the package's components/voronin.js; consent.js lies beside it.
  const consent = join(dirname(createRequire(import.meta.url).resolve("voronin.app.brand/components")), "consent.js");
  return {
    name: "homebrew-brand-assets",
    buildStart() {
      for (const name of names) {
        this.emitFile({ type: "asset", fileName: `assets/brand/${name}`, source: readFileSync(join(folder, name)) });
      }
      this.emitFile({ type: "asset", fileName: "assets/brand/consent.js", source: readFileSync(consent) });
    },
    configureServer(server) {
      server.middlewares.use("/assets/brand", (req, res, next) => {
        const name = (req.url ?? "").split("?")[0].replace(/^\//, "");
        if (name === "consent.js") {
          res.setHeader("Content-Type", "text/javascript");
          return res.end(readFileSync(consent));
        }
        if (!names.includes(name)) return next();
        res.setHeader("Content-Type", name.endsWith(".svg") ? "image/svg+xml" : "image/png");
        res.end(readFileSync(join(folder, name)));
      });
    },
  };
}

export default defineConfig({
  plugins: [react(), brandAssets()],
  server: {
    port: 5173,
    proxy: {
      "/api": api,
      "/healthz": api,
      "/robots.txt": api,
      "/sitemap.xml": api,
    },
  },
  build: {
    outDir: "dist",
    // No public source maps: nothing uploads them to Sentry (no sentry-cli or Sentry Vite plugin), so they would only
    // serve the readable source under /assets/ with a year of cache.
    sourcemap: false,
  },
});
