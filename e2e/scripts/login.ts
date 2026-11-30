// Ручний вхід: відкриває видиме вікно Chromium, ви входите самі (пароль/код скрипт ніколи не вводить),
// після чого сесія зберігається в .auth/<name>.json. Використання: npm run login -- main
import { mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { chromium } from "@playwright/test";

const BASE_URL = (process.env.HOMEBREW_URL ?? "https://homebrew.voronin.app").replace(/\/+$/, "");
const WAIT_MS = 5 * 60_000;

const name = process.argv[2];
if (!name || !/^[a-z0-9_-]+$/i.test(name)) {
  console.error("Використання: npm run login -- <ім'я>   (наприклад: main або second)");
  process.exit(2);
}

const out = join(dirname(fileURLToPath(import.meta.url)), "..", ".auth", `${name}.json`);
mkdirSync(dirname(out), { recursive: true });

const origin = new URL(BASE_URL).origin;
const browser = await chromium.launch({ headless: false });
try {
  const context = await browser.newContext({ baseURL: BASE_URL });
  const page = await context.newPage();
  await page.goto(`${BASE_URL}/api/v1/auth/login`);
  console.log("Увійдіть у вікні браузера… (чекаю до 5 хвилин)");

  const deadline = Date.now() + WAIT_MS;
  let who: string | null = null;
  while (Date.now() < deadline && who === null) {
    await new Promise((resolve) => setTimeout(resolve, 1000));
    if (page.isClosed()) break;
    const url = new URL(page.url());
    if (url.origin !== origin || url.pathname.startsWith("/api/v1/auth/")) continue;
    const me = await context.request.get(`${BASE_URL}/api/v1/me`);
    if (me.status() === 200) who = String(((await me.json()) as { name?: string }).name ?? "(без імені)");
  }
  if (who === null) {
    console.error("Не дочекався входу (вікно закрито або минуло 5 хвилин). Нічого не збережено.");
    process.exitCode = 1;
  } else {
    await context.storageState({ path: out });
    console.log(`Збережено .auth/${name}.json — акаунт: ${who}`);
    console.log("Це живі cookies сесії: не комітьте й нікому не передавайте.");
  }
} finally {
  await browser.close().catch(() => undefined);
}
