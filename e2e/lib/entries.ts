import { type Browser, type BrowserContext, expect, type Page } from "@playwright/test";

import { spend } from "./budget.ts";
import { BASE_URL, statePath } from "./env.ts";

export type Visibility = "private" | "link" | "public";

/** Підписи радіокнопок діалогу публікації («Хто бачить»). */
const VISIBILITY_RADIO: Record<Visibility, RegExp> = {
  public: /Публічний/,
  link: /За посиланням/,
  private: /Приватний/,
};

/** Усе, що створюють тести, має цей префікс: «e2e 2026-11-30T14-01-27-123 …». */
export function e2eName(label: string): string {
  return `e2e ${new Date().toISOString().replace(/[:.]/g, "-").replace("Z", "")} ${label}`;
}

/** Контекст, що вже увійшов (для afterAll і для другого акаунта). baseURL задаємо явно. */
export function accountContext(browser: Browser, name: string): Promise<BrowserContext> {
  return browser.newContext({ baseURL: BASE_URL, storageState: statePath(name), locale: "uk-UA" });
}

/** Контекст без cookies: «анонім» навіть у проєкті з акаунтом. */
export function anonContext(browser: Browser): Promise<BrowserContext> {
  return browser.newContext({ baseURL: BASE_URL, storageState: { cookies: [], origins: [] }, locale: "uk-UA" });
}

/** Архів — це DELETE запису (UI кнопки немає); повторний виклик нічого не робить. */
export async function archive(context: BrowserContext, id: string): Promise<number> {
  return (await context.request.delete(`${BASE_URL}/api/v1/entries/${encodeURIComponent(id)}`)).status();
}

/** Страхова мережа: архівує все, що тест устиг створити, з нового контексту. Помилки лише ігноруються. */
export async function archiveAll(browser: Browser, account: string, ids: string[]): Promise<void> {
  if (ids.length === 0) return;
  const context = await accountContext(browser, account);
  try {
    for (const id of ids) {
      try {
        await archive(context, id);
      } catch {
        // вже недоступно: нічого чистити
      }
    }
  } finally {
    await context.close();
  }
}


/** `/new` → «Закляття» → назва → «Створити»: повертає id із адреси редактора `/e/<id>/edit`. */
export async function createSpell(page: Page, name: string): Promise<string> {
  return createEntryUi(page, "Закляття", name);
}

/** `/new` → тип запису (за назвою в списку) → назва → «Створити»; повертає id. Рахується в бюджеті запуску. */
export async function createEntryUi(page: Page, kindLabel: string, name: string): Promise<string> {
  spend(`${kindLabel}: ${name}`);
  await page.goto("/new");
  await page.getByRole("radio", { name: new RegExp(`^${kindLabel}(\\s|$)`) }).check();
  await page.getByLabel("Назва українською").fill(name);
  await page.getByRole("button", { name: "Створити" }).click();
  await page.waitForURL(/\/e\/[^/]+\/edit$/);
  const id = new URL(page.url()).pathname.split("/")[2];
  expect(id).toBeTruthy();
  return id;
}

/** Заповнює обов'язкові поля закляття в редакторі й чекає, що сервер підтвердив чернетку: «Збережено». */
export async function fillSpell(page: Page): Promise<void> {
  await page.getByLabel("Рівень", { exact: true }).fill("1");
  await page.getByLabel("Школа", { exact: true }).selectOption({ label: "Втілення" });
  await page.getByLabel("Час накладання").fill("1 дія");
  await page.getByLabel("Дистанція").fill("18 метрів");
  await page.getByLabel("Компоненти").fill("V, S");
  await page.getByLabel("Тривалість").fill("миттєва");
  await page.getByRole("group", { name: "Класи" }).getByRole("button", { name: "Маг", exact: true }).click();
  await page.getByLabel("Текст", { exact: true }).fill("Тестовий опис закляття для e2e-перевірки. Видаляється автоматично.");
  await expect(page.getByRole("status").filter({ hasText: /^Збережено$/ })).toBeVisible();
}

/** «Опублікувати» → вибір видимості → підтвердження; закінчує на картці `/e/<id>` із «Версія 1». */
export async function publishFromEditor(page: Page, id: string, visibility: Visibility | "default", version = 1): Promise<void> {
  await page.getByRole("button", { name: "Опублікувати" }).first().click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  if (visibility === "default") {
    // Нічого не чіпаємо: на першій публікації попередньо обрано «Публічний (у каталозі)».
    await expect(dialog.getByRole("radio", { name: VISIBILITY_RADIO.public })).toBeChecked();
  } else {
    await dialog.getByRole("radio", { name: VISIBILITY_RADIO[visibility] }).check();
  }
  await dialog.getByRole("button", { name: "Опублікувати" }).click();
  // Сервер може відмовити (422): тоді діалог закривається, а зверху з'являється перелік полів. Не чекаємо таймаут,
  // а одразу показуємо, чого бракує (текст сповіщення, помилки під полями й чернетку, якою вона є на сервері).
  const published = page.waitForURL(new RegExp(`/e/${id}$`)).then(() => "ok" as const);
  const refused = page.getByText("Запис ще не можна опублікувати").waitFor().then(() => "refused" as const);
  published.catch(() => undefined);
  refused.catch(() => undefined);
  if ((await Promise.race([published, refused])) === "refused") {
    const notice = await page.locator(".app-editor-notices").innerText();
    const fields = await page.locator(".vo-error").allInnerTexts();
    const draft = await page.context().request.get(`${BASE_URL}/api/v1/entries/${id}/draft`);
    throw new Error(
      `Публікацію відхилено (422).
Сповіщення: ${notice}
Помилки полів: ${JSON.stringify(fields)}
Чернетка на сервері: ${await draft.text()}`,
    );
  }
  await expect(page.getByText(`Версія ${version}`, { exact: true }).first()).toBeVisible();
}

/** Створює, заповнює й публікує закляття; `track` отримує id одразу після створення (до можливих збоїв). */
export async function createPublishedSpell(
  page: Page,
  name: string,
  visibility: Visibility,
  track: (id: string) => void,
): Promise<string> {
  const id = await createSpell(page, name);
  track(id);
  await fillSpell(page);
  await publishFromEditor(page, id, visibility);
  return id;
}

export interface PngInfo {
  status: number;
  contentType: string | null;
  cacheControl: string | null;
  signature: boolean;
  width: number;
  height: number;
}

/** PNG картки через fetch у контексті сторінки (cookies сесії йдуть самі); ширина/висота — з IHDR. */
export async function fetchCardPng(page: Page, id: string, n = 1): Promise<PngInfo> {
  return page.evaluate(
    async ({ id, n }) => {
      const response = await fetch(`/api/v1/entries/${encodeURIComponent(id)}/versions/${n}/card.png`, {
        credentials: "include",
      });
      const bytes = new Uint8Array(await response.arrayBuffer());
      const view = new DataView(bytes.buffer);
      const signature = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a].every((b, i) => bytes[i] === b);
      const ihdr = bytes.length >= 24;
      return {
        status: response.status,
        contentType: response.headers.get("content-type"),
        cacheControl: response.headers.get("cache-control"),
        signature,
        width: ihdr ? view.getUint32(16) : 0,
        height: ihdr ? view.getUint32(20) : 0,
      };
    },
    { id, n },
  );
}

export interface LibraryItem {
  id: string;
  origin: string;
  available: boolean;
}

export async function apiLibrary(context: BrowserContext): Promise<LibraryItem[]> {
  const response = await context.request.get(`${BASE_URL}/api/v1/library/me`);
  expect(response.status()).toBe(200);
  return ((await response.json()) as { items: LibraryItem[] }).items;
}

export async function apiMine(context: BrowserContext): Promise<{ id: string; state: string }[]> {
  const response = await context.request.get(`${BASE_URL}/api/v1/mine`);
  expect(response.status()).toBe(200);
  return ((await response.json()) as { entries: { id: string; state: string }[] }).entries;
}

export async function apiMe(context: BrowserContext): Promise<{ sub: string; name: string }> {
  const response = await context.request.get(`${BASE_URL}/api/v1/me`);
  expect(response.status(), "/api/v1/me (сесія жива?)").toBe(200);
  return (await response.json()) as { sub: string; name: string };
}

/** Назва для регулярного виразу. */
export const escapeRe = (text: string): RegExp => new RegExp(text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));

/** Усі id, створені тестами файлу: страхова мережа для `afterAll` (архів ідемпотентний). */
export function tracker(account: string) {
  const ids: string[] = [];
  return {
    add(id: string): string {
      ids.push(id);
      return id;
    },
    cleanup: (browser: Browser) => archiveAll(browser, account, ids),
  };
}

/** Чернетка закляття з усіма обов'язковими полями (як її збирає редактор). */
export function spellDraft(name: string): Record<string, unknown> {
  return {
    name_uk: name,
    name_en: null,
    text_uk: "Тестовий опис закляття для e2e-перевірки. Видаляється автоматично.",
    data: {
      level: 1,
      school: "evocation",
      ritual: false,
      concentration: false,
      casting_time: "1 дія",
      range: "18 метрів",
      components: "V, S",
      duration: "миттєва",
      classes: ["wizard"],
      at_higher_levels: null,
    },
    mechanics: null,
    features: [],
  };
}

/** Закляття через API (як це робить сам застосунок): створення → доступ → публікація. Рахується в бюджеті. */
export async function apiPublishedSpell(
  context: BrowserContext,
  name: string,
  options: { visibility?: Visibility; showAuthor?: boolean; track?: (id: string) => void } = {},
): Promise<{ id: string; n: number }> {
  spend(`API закляття: ${name}`);
  const created = await context.request.post(`${BASE_URL}/api/v1/entries`, { data: { category: "spell", draft: spellDraft(name) } });
  expect(created.status(), "POST /entries").toBe(201);
  const { id } = (await created.json()) as { id: string };
  options.track?.(id);
  const shared = await context.request.put(`${BASE_URL}/api/v1/entries/${id}/sharing`, {
    data: { visibility: options.visibility ?? "private", show_author: options.showAuthor ?? false },
  });
  expect(shared.status(), "PUT sharing").toBe(200);
  const published = await context.request.post(`${BASE_URL}/api/v1/entries/${id}/publish`);
  expect(published.status(), "POST publish").toBe(200);
  return { id, n: ((await published.json()) as { n: number }).n };
}

export async function setSharing(context: BrowserContext, id: string, visibility: Visibility, showAuthor: boolean): Promise<void> {
  const response = await context.request.put(`${BASE_URL}/api/v1/entries/${id}/sharing`, {
    data: { visibility, show_author: showAuthor },
  });
  expect(response.status(), "PUT sharing").toBe(200);
}

/** Відповідь анонімного контексту (свіжий, без кешу браузера): статус і заголовок кешу PNG. */
export async function anonPng(browser: Browser, id: string, n = 1): Promise<{ status: number; cacheControl: string | undefined }> {
  const anon = await anonContext(browser);
  try {
    const response = await anon.request.get(`${BASE_URL}/api/v1/entries/${id}/versions/${n}/card.png`);
    return { status: response.status(), cacheControl: response.headers()["cache-control"] };
  } finally {
    await anon.close();
  }
}
