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
 * so there is no second copy of them in the repository.
 */
function brandAssets(): Plugin {
  // The package exports `./assets/*` only, so the folder is found through one of its files.
  const folder = dirname(createRequire(import.meta.url).resolve("voronin.app.brand/assets/projects/homebrew/og.png"));
  const names = readdirSync(folder).filter((name) => !name.startsWith("telegram-"));
  return {
    name: "homebrew-brand-assets",
    buildStart() {
      for (const name of names) {
        this.emitFile({ type: "asset", fileName: `assets/brand/${name}`, source: readFileSync(join(folder, name)) });
      }
    },
    configureServer(server) {
      server.middlewares.use("/assets/brand", (req, res, next) => {
        const name = (req.url ?? "").split("?")[0].replace(/^\//, "");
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
    sourcemap: true,
  },
});
