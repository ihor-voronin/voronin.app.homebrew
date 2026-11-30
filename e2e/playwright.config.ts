import { defineConfig, devices } from "@playwright/test";

import { BASE_URL, hasState, statePath } from "./lib/env.ts";

/**
 * Проєкти `signout` і `logout` закривають сесію власника, тому існують лише коли названі прямо
 * (`--project=signout`, як у `npm run test:signout`): голий `playwright test` їх не бачить. Рішення ухвалює головний
 * процес за argv і передає воркерам змінною середовища (в них argv інший).
 */
process.env.E2E_SESSION_ENDING ??= ["signout", "logout"]
  .filter((name) => process.argv.some((arg) => arg === `--project=${name}` || arg === name))
  .join(",");
const explicit = (name: string): boolean => (process.env.E2E_SESSION_ENDING ?? "").split(",").includes(name);

function account(name: string) {
  return { ...devices["Desktop Chrome"], baseURL: BASE_URL, storageState: hasState(name) ? statePath(name) : undefined };
}

// Один «запуск» для лічильника бюджету створення записів (воркери успадковують змінну).
process.env.E2E_RUN_ID ??= String(Date.now());

export default defineConfig({
  testDir: "./tests",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 90_000,
  expect: { timeout: 15_000 },
  reporter: [["list"], ["html", { outputFolder: "report", open: "never" }]],
  use: { baseURL: BASE_URL, trace: "on-first-retry", locale: "uk-UA" },
  projects: [
    { name: "anon", testMatch: "anon.spec.ts", use: { ...devices["Desktop Chrome"], baseURL: BASE_URL } },
    {
      name: "main",
      testMatch: /(main|kinds|lifecycle|validation|library|privacy|ui|catalog)\.spec\.ts/,
      use: account("main"),
    },
    { name: "second", testMatch: "second.spec.ts", use: account("second") },
    // Лише `npm run test:signout`: кнопка «Вийти» самого homebrew (POST /api/v1/auth/logout), з'їдає сесію main.
    ...(explicit("signout") ? [{ name: "signout", testMatch: "signout.spec.ts", use: account("main") }] : []),
    // Лише `npm run test:logout`: з'їдає збережену сесію main.
    ...(explicit("logout") ? [{ name: "logout", testMatch: "logout.spec.ts", use: account("main") }] : []),
  ],
});
