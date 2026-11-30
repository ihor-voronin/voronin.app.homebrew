import type { Page } from "@playwright/test";

import { BASE_URL, hasState, missingMessage, statePath } from "../lib/env.ts";
import { apiPublishedSpell, archiveAll, e2eName } from "../lib/entries.ts";
import { expect, test } from "../lib/fixtures.ts";
import { watch } from "../lib/watch.ts";

/** Банер згоди перекриває кнопки внизу екрана: у тестах, що не про згоду, відповідаємо «Лише необхідні». */
async function declineConsent(page: Page): Promise<void> {
  const decline = page.getByRole("button", { name: "Лише необхідні" });
  if (await decline.isVisible()) await decline.click();
  await expect(decline).toHaveCount(0);
}

// Один спільний опублікований (приватний) запис для обох сценаріїв файлу.
let entryId = "";

test.describe("інтерфейс", () => {
  test.skip(!hasState("main"), missingMessage("main"));
  test.setTimeout(120_000);

  test.beforeAll(async ({ browser }) => {
    const context = await browser.newContext({ baseURL: BASE_URL, storageState: statePath("main") });
    try {
      await apiPublishedSpell(context, e2eName("інтерфейс"), {
        track: (id) => {
          entryId = id;
        },
      });
    } finally {
      await context.close();
    }
  });
  test.afterAll(async ({ browser }) => archiveAll(browser, "main", entryId ? [entryId] : []));

  test("мобільний 375×812: без горизонтального скролу, кнопки шапки не перекриваються", async ({ browser }) => {
    const context = await browser.newContext({
      baseURL: BASE_URL,
      storageState: statePath("main"),
      viewport: { width: 375, height: 812 },
      isMobile: true,
      hasTouch: true,
      locale: "uk-UA",
    });
    try {
      const page = await context.newPage();
      const watcher = await watch(page);
      for (const path of ["/", "/library", `/e/${entryId}`, `/e/${entryId}/edit`]) {
        await page.goto(path);
        await declineConsent(page);
        await page.waitForLoadState("networkidle");
        await expect(page.locator("main").first()).toBeVisible();
        await expect(page.locator(".vo-header").first()).toBeVisible();

        const overflow = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, inner: window.innerWidth }));
        expect(overflow.scroll, `${path}: scrollWidth ${overflow.scroll} > innerWidth ${overflow.inner}`).toBeLessThanOrEqual(overflow.inner);

        const overlaps = await overlappingHeaderControls(page);
        expect(overlaps, `${path}: перекриття елементів шапки`).toEqual([]);
      }
      expect(watcher.problems, "помилки консолі / CSP на мобільному").toEqual([]);
    } finally {
      await context.close();
    }
  });

  test("«Додати до персонажа» веде на dnd.voronin.app/add?hb=<id>@<n>", async ({ page }) => {
    // Лише адреса: dnd не відкриваємо по-справжньому, відповідь підставляє тест.
    await page.route("https://dnd.voronin.app/**", (route) =>
      route.fulfill({ status: 200, contentType: "text/html", body: "<!doctype html><title>dnd (stub)</title>" }),
    );
    await page.goto(`/e/${entryId}`);
    await declineConsent(page);
    await page.getByRole("button", { name: "Додати до персонажа" }).click();
    await page.waitForURL(/^https:\/\/dnd\.voronin\.app\/add\?/);
    expect(page.url()).toBe(`https://dnd.voronin.app/add?hb=${entryId}@1`);
  });
});

/** Пари видимих посилань і кнопок шапки, чиї рамки перетинаються (вкладені один в одного не рахуються). */
async function overlappingHeaderControls(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const items = [...document.querySelectorAll<HTMLElement>(".vo-header a, .vo-header button")]
      .map((element) => ({ element, box: element.getBoundingClientRect() }))
      .filter(({ box }) => box.width > 0 && box.height > 0);
    const found: string[] = [];
    for (let i = 0; i < items.length; i++) {
      for (let j = i + 1; j < items.length; j++) {
        const a = items[i];
        const b = items[j];
        if (a.element.contains(b.element) || b.element.contains(a.element)) continue;
        const width = Math.min(a.box.right, b.box.right) - Math.max(a.box.left, b.box.left);
        const height = Math.min(a.box.bottom, b.box.bottom) - Math.max(a.box.top, b.box.top);
        if (width > 1 && height > 1) found.push(`«${a.element.innerText.trim()}» × «${b.element.innerText.trim()}»`);
      }
    }
    return found;
  });
}
