import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

export const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
export const BASE_URL = (process.env.HOMEBREW_URL ?? "https://homebrew.voronin.app").replace(/\/+$/, "");

/** Де лежить збережена сесія акаунта (живі cookies: не комітити). */
export function statePath(name: string): string {
  return join(ROOT, ".auth", `${name}.json`);
}

export function hasState(name: string): boolean {
  return existsSync(statePath(name));
}

export function missingMessage(name: string): string {
  return `немає .auth/${name}.json — виконайте: npm run login -- ${name}`;
}
