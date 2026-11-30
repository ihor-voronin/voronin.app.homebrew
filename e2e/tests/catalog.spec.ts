import type { BrowserContext } from "@playwright/test";

import { BASE_URL, hasState, missingMessage } from "../lib/env.ts";
import {
  anonContext,
  apiPublishedSpell,
  archive,
  createSpell,
  e2eName,
  fillSpell,
  publishFromEditor,
  setSharing,
  tracker,
} from "../lib/entries.ts";
import { expect, test } from "../lib/fixtures.ts";
import { watch } from "../lib/watch.ts";

/**
 * Публічний каталог (`/catalog`, `GET /api/v1/catalog`). Поки каталог не розгорнуто на проді, API відповідає 404:
 * тоді сценарії ПРОПУСКАЮТЬСЯ з поясненням (а не падають). Сценарії йдуть підряд (serial): перший створює запис,
 * решта працюють із ним; усе створене архівується в `afterAll`.
 */

const created = tracker("main");
/**
 * Вигадане слово лише для e2e-записів (у справжньому каталозі його немає), але з нормальною українською
 * відміною: «зорепрядка», «зорепрядки», «зорепрядкою». Тому перша сторінка видачі містить тільки наші записи,
 * а словоформи й одруківки («зорепрядга», «зоропрядка») мають сенс.
 */
const WORD = "Зорепрядка";

let catalogStatus = 0;
let name = "";
let publicId = "";
let linkId = "";

interface CatalogAnswer {
  status: number;
  code?: string;
  ids: string[];
  pages: number;
  total: number;
}

/** Відповідь API каталогу для контексту (анонімного чи з сесією). */
async function catalog(context: BrowserContext, query: string): Promise<CatalogAnswer> {
  const response = await context.request.get(`${BASE_URL}/api/v1/catalog${query}`);
  const body = (await response.json().catch(() => ({}))) as { items?: { id: string }[]; pages?: number; total?: number; code?: string };
  return { status: response.status(), code: body.code, ids: (body.items ?? []).map((item) => item.id), pages: body.pages ?? 0, total: body.total ?? 0 };
}

const q = (text: string): string => `?kind=spell&q=${encodeURIComponent(text)}`;

test.describe.serial("каталог", () => {
  test.skip(!hasState("main"), missingMessage("main"));
  test.setTimeout(150_000);
  // Анонімні 401 (друга сторінка) браузер пише в консоль: тут вони очікувані.
  test.use({ watchOptions: { ignore: (m) => /status of 401/.test(m.text()) } });

  test.beforeAll(async ({ playwright }) => {
    const probe = await playwright.request.newContext();
    try {
      catalogStatus = (await probe.get(`${BASE_URL}/api/v1/catalog`)).status();
    } finally {
      await probe.dispose();
    }
  });
  test.beforeEach(() => {
    test.skip(catalogStatus === 404, "каталог ще не розгорнуто на цьому сервері (GET /api/v1/catalog → 404)");
  });
  test.afterAll(async ({ browser }) => created.cleanup(browser));

  test("перша публікація: за замовчуванням «Публічний», запис у каталозі для анонімного й для користувача", async ({
    page,
    context,
    browser,
  }) => {
    name = e2eName(WORD);
    publicId = created.add(await createSpell(page, name));
    await fillSpell(page);
    // "default": нічого не обираємо, діалог мусить сам запропонувати «Публічний (у каталозі)».
    await publishFromEditor(page, publicId, "default");
    await expect(page.locator(".app-card-meta").getByText("Публічний (у каталозі)")).toBeVisible();

    // Запис потрапляє в каталог (можлива коротка затримка фонового оновлення).
    const anon = await anonContext(browser);
    try {
      await expect
        .poll(async () => (await catalog(anon, q("зорепрядка"))).ids, { message: "анонім: запис у каталозі", timeout: 30_000 })
        .toContain(publicId);
      await expect
        .poll(async () => (await catalog(context, q("зорепрядка"))).ids, { message: "користувач: запис у каталозі", timeout: 30_000 })
        .toContain(publicId);

      // Той самий запис на сторінці `/catalog`: анонімові й користувачу, з посиланням на картку.
      const anonPage = await anon.newPage();
      const watcher = await watch(anonPage, { ignore: (m) => /status of 401/.test(m.text()) });
      await anonPage.goto(`/catalog?kind=spell&q=${encodeURIComponent("зорепрядка")}`);
      await expect(anonPage.getByRole("link", { name: new RegExp(name.split(" ")[1]) })).toHaveAttribute("href", `/e/${publicId}`);
      expect(watcher.problems).toEqual([]);
    } finally {
      await anon.close();
    }
    await page.goto(`/catalog?kind=spell&q=${encodeURIComponent("зорепрядка")}`);
    await expect(page.getByRole("link", { name: new RegExp(name.split(" ")[1]) })).toHaveAttribute("href", `/e/${publicId}`);
  });

  test("пошук: словоформа й одруківка знаходять запис; запит не потрапляє в адресу сторінки GA", async ({ page, browser }) => {
    const anon = await anonContext(browser);
    try {
      for (const query of ["зорепрядки", "зорепрядкою", "зорепрядга", "зоропрядка"]) {
        const answer = await catalog(anon, q(query));
        expect(answer.ids, `API: пошук «${query}»`).toContain(publicId);
      }
    } finally {
      await anon.close();
    }

    // Через інтерфейс: вкладка «Закляття», рядок «Пошук», слово з одруківкою.
    await page.goto("/catalog");
    await page.getByRole("button", { name: "Закляття", exact: true }).click();
    await page.getByLabel("Пошук").fill("зорепрядга");
    await expect(page.getByRole("link", { name: new RegExp(name.split(" ")[1]) })).toBeVisible();
  });

  test("GA: сторінка каталогу без тексту запиту", async ({ page, context }) => {
    await context.clearCookies({ name: "vo_consent" });
    const hits: { url: string; body: string }[] = [];
    context.on("request", (request) => {
      if (/google-analytics\.com|googletagmanager\.com|analytics\.google\.com/.test(request.url())) {
        hits.push({ url: request.url(), body: request.postData() ?? "" });
      }
    });
    await page.goto("/catalog");
    await page.getByRole("button", { name: "Дозволити аналітику" }).click();
    await page.getByLabel("Пошук").fill("зорепрядки");
    await page.getByRole("button", { name: "Шукати" }).click();
    await expect(page).toHaveURL(/[?&]q=/);
    await page.goto(`/catalog?kind=spell&q=${encodeURIComponent("зорепрядки")}`);
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(3000);

    const text = (hit: { url: string; body: string }): string => {
      const raw = `${hit.url} ${hit.body}`;
      return (raw + " " + raw.replace(/\+/g, " ").replace(/(?:%[0-9a-fA-F]{2})+/g, (c) => {
        try {
          return decodeURIComponent(c);
        } catch {
          return c;
        }
      })).toLowerCase();
    };
    expect(hits.length, "запити до Google після згоди").toBeGreaterThan(0);
    // Подія catalog_search несе щонайбільше {kind}: жодних інших параметрів події (ep.* / epn.*).
    for (const hit of hits) {
      const query = new URL(hit.url).searchParams;
      if (query.get("en") !== "catalog_search") continue;
      const extra = [...query.keys()].filter((key) => /^epn?\./.test(key) && key !== "ep.kind");
      expect(extra, "параметри catalog_search").toEqual([]);
    }
    const leaking = hits.filter((hit) => text(hit).includes("зорепрядки") || /[?&]q=/.test(new URL(hit.url).searchParams.get("dl") ?? ""));
    expect(leaking.map((hit) => hit.url.slice(0, 200)), "запити з текстом пошуку").toEqual([]);
    const locations = hits.map((hit) => new URL(hit.url).searchParams.get("dl")).filter(Boolean) as string[];
    expect(locations.some((dl) => dl.endsWith("/catalog")), `page_location /catalog серед: ${locations.join(", ")}`).toBe(true);
  });

  test("публічна картка індексується (без noindex), каталог із запитом і картка за посиланням — ні", async ({ browser, context }) => {
    linkId = (await apiPublishedSpell(context, e2eName(`${WORD} (за посиланням)`), { visibility: "link", track: created.add })).id;
    const anon = await anonContext(browser);
    try {
      const robots = async (path: string) => {
        const page = await anon.newPage();
        try {
          const response = await page.goto(path);
          const header = response?.headers()["x-robots-tag"] ?? "";
          // Без автоочікування: на індексованій сторінці meta robots немає взагалі.
          const meta = await page.evaluate(() => document.querySelector('meta[name="robots"]')?.getAttribute("content") ?? "");
          return `${header} ${meta}`.toLowerCase();
        } finally {
          await page.close();
        }
      };
      expect(await robots(`/e/${publicId}`), "публічна картка").not.toContain("noindex");
      expect(await robots(`/e/${linkId}`), "картка за посиланням").toContain("noindex");
      expect(await robots("/catalog?q=test"), "/catalog із запитом").toContain("noindex");
    } finally {
      await anon.close();
    }
  });

  test("«За посиланням» ніколи не потрапляє в каталог", async ({ context, browser }) => {
    const anon = await anonContext(browser);
    try {
      // Обидва записи мають слово в назві: якби «за посиланням» протік, той самий запит повернув би обох.
      expect((await catalog(anon, q("зорепрядка"))).ids).toEqual([publicId]);
      expect((await catalog(context, q("зорепрядка"))).ids).toEqual([publicId]);
      expect((await catalog(anon, "")).ids).not.toContain(linkId);
    } finally {
      await anon.close();
    }
  });

  test("анонімові сторінка 2 недоступна: 401 і пропозиція увійти; повний лічильник — «Увійдіть, щоб побачити всі N»", async ({ browser }) => {
    const anon = await anonContext(browser);
    try {
      const second = await catalog(anon, "?page=2");
      expect(second.status).toBe(401);
      expect(second.code).toBe("sign_in_required");

      const page = await anon.newPage();
      const watcher = await watch(page, { ignore: (m) => /status of 401/.test(m.text()) });
      await page.goto("/catalog?page=2");
      // Саме стан «Потрібно увійти» з кнопкою, а не посилання в шапці.
      await expect(page.getByText("Потрібно увійти", { exact: true })).toBeVisible();
      await expect(page.getByText("Увійдіть, щоб переглянути всі записи каталогу.")).toBeVisible();
      await expect(page.getByRole("link", { name: "До перших записів" })).toBeVisible();

      // Якщо в каталозі більше однієї сторінки, на першій замість пейджера стоїть запрошення увійти.
      const first = await catalog(anon, "");
      if (first.pages > 1) {
        await page.goto("/catalog");
        await expect(page.getByRole("link", { name: `Увійдіть, щоб побачити всі ${first.total}` })).toBeVisible();
        await expect(page.getByRole("navigation", { name: "Сторінки" })).toHaveCount(0);
      }
      expect(watcher.problems).toEqual([]);
    } finally {
      await anon.close();
    }
  });

  test("перемикання на «Приватний» прибирає запис із каталогу; архів теж", async ({ context, browser, page }) => {
    // «Приватний» через інтерфейс: налаштування на картці автора (SharingSettings), кнопка «Застосувати».
    await page.goto(`/e/${publicId}`);
    const settings = page.locator("form#entry-sharing");
    await settings.getByRole("radio", { name: /Приватний/ }).check();
    await settings.getByRole("button", { name: "Застосувати" }).click();
    await expect(settings.getByText("Збережено", { exact: true })).toBeVisible();
    const anon = await anonContext(browser);
    try {
      await expect
        .poll(async () => (await catalog(anon, q("зорепрядка"))).ids, { message: "після «Приватний»", timeout: 30_000 })
        .not.toContain(publicId);
      expect((await catalog(context, q("зорепрядка"))).ids).not.toContain(publicId);
      expect((await anon.request.get(`${BASE_URL}/api/v1/entries/${publicId}`)).status()).toBe(404);
    } finally {
      await anon.close();
    }

    // Назад у публічний, потім архів: запису в каталозі знову немає.
    await setSharing(context, publicId, "public", false);
    await expect.poll(async () => (await catalog(context, q("зорепрядка"))).ids, { timeout: 30_000 }).toContain(publicId);
    expect(await archive(context, publicId)).toBe(204);
    await expect.poll(async () => (await catalog(context, q("зорепрядка"))).ids, { timeout: 30_000 }).not.toContain(publicId);
    await page.goto("/catalog");
    await expect(page.getByRole("heading", { name: "Каталог", level: 1 })).toBeVisible();
    expect(await archive(context, linkId)).toBe(204);
  });
});
