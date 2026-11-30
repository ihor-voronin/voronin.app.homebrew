import { appendFileSync, existsSync, mkdirSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { ROOT } from "./env.ts";

/**
 * Бюджет створення записів. Ліміт сервера: 50 нових записів на акаунт за добу UTC (архівовані й форки теж рахуються)
 * плюс 50 публікацій на добу. Повний прогін створює ~19 записів (див. README), тому є два запобіжники:
 *  - на ОДИН запуск (`MAX_CREATES_PER_RUN`): файл у тимчасовій теці, ключ E2E_RUN_ID з playwright.config.ts;
 *  - на ДОБУ UTC (`MAX_CREATES_PER_DAY`): файл `.auth/budget-<дата UTC>.count` (папка в .gitignore), переживає запуски.
 */
export const MAX_CREATES_PER_RUN = 22;
export const MAX_CREATES_PER_DAY = 40;

const lines = (path: string): number => (existsSync(path) ? readFileSync(path, "utf8").split(String.fromCharCode(10)).filter(Boolean).length : 0);

function runFile(): string {
  return join(tmpdir(), `homebrew-e2e-${process.env.E2E_RUN_ID ?? "manual"}.count`);
}

function dayFile(): string {
  mkdirSync(join(ROOT, ".auth"), { recursive: true });
  return join(ROOT, ".auth", `budget-${new Date().toISOString().slice(0, 10)}.count`);
}

export function createdSoFar(): number {
  return lines(runFile());
}

export function createdToday(): number {
  return lines(dayFile());
}

/** Викликати ПЕРЕД кожним створенням запису (створення, форк). Кидає помилку, якщо бюджет вичерпано. */
export function spend(what: string): void {
  if (createdSoFar() >= MAX_CREATES_PER_RUN) {
    throw new Error(`Бюджет запуску вичерпано (${MAX_CREATES_PER_RUN} записів): не створюю «${what}».`);
  }
  if (createdToday() >= MAX_CREATES_PER_DAY) {
    throw new Error(`Добовий бюджет вичерпано (${MAX_CREATES_PER_DAY} записів за добу UTC; сервер дозволяє 50): не створюю «${what}».`);
  }
  appendFileSync(runFile(), `${what}${String.fromCharCode(10)}`);
  appendFileSync(dayFile(), `${what}${String.fromCharCode(10)}`);
}
