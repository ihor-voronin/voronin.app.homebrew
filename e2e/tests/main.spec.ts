import { expect, test } from "../lib/fixtures.ts";
import { hasState, missingMessage } from "../lib/env.ts";
import {
  anonContext,
  apiMe,
  apiMine,
  archive,
  archiveAll,
  createPublishedSpell,
  e2eName,
  fetchCardPng,
} from "../lib/entries.ts";
import { watch } from "../lib/watch.ts";

const created: string[] = [];
const track = (id: string) => created.push(id);

test.describe("акаунт main", () => {
  test.skip(!hasState("main"), missingMessage("main"));
  // Створення, публікація й архів — довгі UI-сценарії.
  test.setTimeout(150_000);

  test.afterAll(async ({ browser }) => {
    await archiveAll(browser, "main", created);
  });

  test("сесія жива: /me 200, у шапці ім'я користувача", async ({ page, context }) => {
    const me = await apiMe(context);
    await page.goto("/");
    await expect(page.locator(".app-user-name")).toHaveText(me.name);
    await expect(page.getByRole("button", { name: "Вийти" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Увійти" })).toHaveCount(0);
  });

  test("приватне закляття: створення, публікація, PNG, бібліотека, архів", async ({ page, context, browser }) => {
    const name = e2eName("приватне");
    const id = await createPublishedSpell(page, name, "private", track);

    // Картка: тег «Приватний».
    await expect(page.getByText("Приватний", { exact: true }).first()).toBeVisible();

    // PNG з сесією автора.
    const png = await fetchCardPng(page, id);
    expect(png.status).toBe(200);
    expect(png.contentType).toContain("image/png");
    expect(png.signature, "підпис PNG").toBe(true);
    expect([png.width, png.height]).toEqual([750, 1050]);
    expect(png.cacheControl).toBe("private, no-store");

    // Той самий PNG без сесії: приватне недоступне.
    const anon = await anonContext(browser);
    try {
      const response = await anon.request.get(`/api/v1/entries/${id}/versions/1/card.png`);
      expect(response.status()).toBe(404);
    } finally {
      await anon.close();
    }

    // «Моє homebrew» показує запис (вкладка «Закляття» відкрита за замовчуванням).
    await page.goto("/library");
    await expect(page.getByText(name)).toBeVisible();

    // Архів: запису більше немає ні в API, ні в списку.
    expect(await archive(context, id)).toBe(204);
    await page.reload();
    await expect(page.getByRole("heading", { name: "Моє homebrew", level: 1 })).toBeVisible();
    await expect(page.getByText(name)).toHaveCount(0);
    expect((await apiMine(context)).map((entry) => entry.id)).not.toContain(id);
  });

  test("запис «За посиланням»: відкривається анонімно, PNG публічний", async ({ page, context, browser }) => {
    const name = e2eName("за посиланням");
    const id = await createPublishedSpell(page, name, "link", track);

    const anon = await anonContext(browser);
    try {
      const anonPage = await anon.newPage();
      const watcher = await watch(anonPage, { ignore: (m) => /status of 401/.test(m.text()) });
      await anonPage.goto(`/e/${id}`);
      await expect(anonPage.getByText("Версія 1").first()).toBeVisible();
      await expect(anonPage.getByRole("heading", { level: 1 })).toContainText(name);

      const png = await fetchCardPng(anonPage, id);
      expect(png.status).toBe(200);
      expect(png.contentType).toContain("image/png");
      expect([png.width, png.height]).toEqual([750, 1050]);
      expect(png.cacheControl).toMatch(/public/);
      expect(png.cacheControl).toMatch(/max-age=3600/);
      expect(watcher.problems, "помилки консолі / CSP в анонімному вікні").toEqual([]);
    } finally {
      await anon.close();
    }

    expect(await archive(context, id)).toBe(204);
  });
});
