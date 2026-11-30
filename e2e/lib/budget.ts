import { appendFileSync, existsSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

/**
 * Бюджет створення записів на ОДИН запуск `playwright test` (ліміт сервера: 50 нових записів на акаунт за добу UTC,
 * архівовані теж рахуються; плюс 50 публікацій на добу). Повний прогін створює ~15 записів: див. README.
 * Лічильник живе у файлі (E2E_RUN_ID задає playwright.config.ts), тож його поділяють усі воркери й файли тестів.
 */
export const MAX_CREATES_PER_RUN = 22;

function file(): string {
  return join(tmpdir(), `homebrew-e2e-${process.env.E2E_RUN_ID ?? "manual"}.count`);
}

export function createdSoFar(): number {
  return existsSync(file()) ? readFileSync(file(), "utf8").split("\n").filter(Boolean).length : 0;
}

/** Викликати ПЕРЕД кожним створенням запису (створення, форк). Кидає помилку, якщо бюджет вичерпано. */
export function spend(what: string): void {
  const used = createdSoFar();
  if (used >= MAX_CREATES_PER_RUN) {
    throw new Error(`Бюджет створення вичерпано (${MAX_CREATES_PER_RUN} записів за запуск): не створюю «${what}».`);
  }
  appendFileSync(file(), `${what}\n`);
}
