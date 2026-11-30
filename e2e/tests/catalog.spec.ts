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
/** Слово у назві запису: форма «іскри» й помилка «іскар» мають його знаходити. */
const WORD = "Вогняна іскра";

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
        .poll(async () => (await catalog(anon, q("іскра"))).ids, { message: "анонім: запис у каталозі", timeout: 30_000 })
        .toContain(publicId);
      await expect
        .poll(async () => (await catalog(context, q("іскра"))).ids, { message: "користувач: запис у каталозі", timeout: 30_000 })
        .toContain(publicId);

      // Той самий запис на сторінці `/catalog`: анонімові й користувачу, з посиланням на картку.
      const anonPage = await anon.newPage();
      const watcher = await watch(anonPage, { ignore: (m) => /status of 401/.test(m.text()) });
      await anonPage.goto(`/catalog?kind=spell&q=${encodeURIComponent("іскра")}`);
      await expect(anonPage.getByRole("link", { name: new RegExp(name.split(" ")[1]) })).toHaveAttribute("href", `/e/${publicId}`);
      expect(watcher.problems).toEqual([]);
    } finally {
      await anon.close();
    }
    await page.goto(`/catalog?kind=spell&q=${encodeURIComponent("іскра")}`);
    await expect(page.getByRole("link", { name: new RegExp(name.split(" ")[1]) })).toHaveAttribute("href", `/e/${publicId}`);
  });

  test("пошук: словоформа й одруківка знаходять запис; запит не потрапляє в адресу сторінки GA", async ({ page, browser }) => {
    const anon = await anonContext(browser);
    try {
      for (const query of ["іскри", "іскрою", "іскар", "вогнянна"]) {
        const answer = await catalog(anon, q(query));
        expect(answer.ids, `API: пошук «${query}»`).toContain(publicId);
      }
    } finally {
      await anon.close();
    }

    // Через інтерфейс: вкладка «Закляття», рядок «Пошук», слово з одруківкою.
    await page.goto("/catalog");
    await page.getByRole("button", { name: "Закляття", exact: true }).click();
    await page.getByLabel("Пошук").fill("іскар");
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
    await page.getByLabel("Пошук").fill("іскри");
    await page.getByRole("button", { name: "Шукати" }).click();
    await expect(page).toHaveURL(/[?&]q=/);
    await page.goto(`/catalog?kind=spell&q=${encodeURIComponent("іскри")}`);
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
    const leaking = hits.filter((hit) => text(hit).includes("іскри") || /[?&]q=/.test(new URL(hit.url).searchParams.get("dl") ?? ""));
    expect(leaking.map((hit) => hit.url.slice(0, 200)), "запити з текстом пошуку").toEqual([]);
    const locations = hits.map((hit) => new URL(hit.url).searchParams.get("dl")).filter(Boolean) as string[];
    expect(locations.some((dl) => dl.endsWith("/catalog")), `page_location /catalog серед: ${locations.join(", ")}`).toBe(true);
  });

  test("публічна картка індексується (без noindex), каталог із запитом і картка за посиланням — ні", async ({ browser, context }) => {
    linkId = (await apiPublishedSpell(context, e2eName("за посиланням"), { visibility: "link", track: created.add })).id;
    const anon = await anonContext(browser);
    try {
      const robots = async (path: string) => {
        const page = await anon.newPage();
        try {
          const response = await page.goto(path);
          const header = response?.headers()["x-robots-tag"] ?? "";
          const meta = (await page.locator('meta[name="robots"]').first().getAttribute("content").catch(() => null)) ?? "";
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
      // Запис «за посиланням» має те саме слово в назві? Ні: шукаємо за його власною назвою і за загальним словом.
      const mine = await catalog(anon, q("за посиланням"));
      expect(mine.ids).not.toContain(linkId);
      expect((await catalog(context, q("іскра"))).ids).not.toContain(linkId);
      // Публічний і далі на місці (каталог не зламався): порівнюємо в одному запиті.
      expect((await catalog(anon, q("іскра"))).ids).toContain(publicId);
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
      await expect(page.getByRole("link", { name: "Увійти" }).first()).toBeVisible();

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
    await setSharing(context, publicId, "private", false);
    const anon = await anonContext(browser);
    try {
      await expect
        .poll(async () => (await catalog(anon, q("іскра"))).ids, { message: "після «Приватний»", timeout: 30_000 })
        .not.toContain(publicId);
      expect((await catalog(context, q("іскра"))).ids).not.toContain(publicId);
      expect((await anon.request.get(`${BASE_URL}/api/v1/entries/${publicId}`)).status()).toBe(404);
    } finally {
      await anon.close();
    }

    // Назад у публічний, потім архів: запису в каталозі знову немає.
    await setSharing(context, publicId, "public", false);
    await expect.poll(async () => (await catalog(context, q("іскра"))).ids, { timeout: 30_000 }).toContain(publicId);
    expect(await archive(context, publicId)).toBe(204);
    await expect.poll(async () => (await catalog(context, q("іскра"))).ids, { timeout: 30_000 }).not.toContain(publicId);
    await page.goto("/catalog");
    await expect(page.getByRole("heading", { name: "Каталог", level: 1 })).toBeVisible();
    expect(await archive(context, linkId)).toBe(204);
  });
});
