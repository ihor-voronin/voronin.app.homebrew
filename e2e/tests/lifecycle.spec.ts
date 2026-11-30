import type { Browser } from "@playwright/test";

import { spend } from "../lib/budget.ts";
import { BASE_URL, hasState, missingMessage } from "../lib/env.ts";
import {
  anonContext,
  anonPng,
  apiMe,
  apiMine,
  apiPublishedSpell,
  archive,
  e2eName,
  escapeRe,
  fetchCardPng,
  publishFromEditor,
  setSharing,
  tracker,
} from "../lib/entries.ts";
import { expect, test } from "../lib/fixtures.ts";

const created = tracker("main");

/** Відкриває картку в свіжому анонімному контексті (без кешу браузера): статус документа і текст сторінки. */
async function anonCard(browser: Browser, id: string): Promise<{ status: number; text: string }> {
  const anon = await anonContext(browser);
  try {
    const page = await anon.newPage();
    const response = await page.goto(`/e/${id}`);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    return { status: response?.status() ?? 0, text: await page.locator("main").innerText() };
  } finally {
    await anon.close();
  }
}

test.describe("життєвий цикл запису", () => {
  test.skip(!hasState("main"), missingMessage("main"));
  test.setTimeout(150_000);
  // Анонімні 404 пишуться в консоль браузера як помилки завантаження: тут вони очікувані (анонімні вікна не під наглядом).
  test.afterAll(async ({ browser }) => created.cleanup(browser));

  test("версії: зміна, «Є зміни», «Версія 2»; публікація без змін версії не створює", async ({ page, context }) => {
    const name = e2eName("версії");
    const { id, n } = await apiPublishedSpell(context, name, { track: created.add });
    expect(n).toBe(1);

    // Без змін: сервер повертає ту саму версію й `changed: false`.
    const again = await context.request.post(`${BASE_URL}/api/v1/entries/${id}/publish`);
    expect(await again.json()).toEqual({ n: 1, changed: false });

    // Правка в редакторі: стан «Є зміни».
    await page.goto(`/e/${id}/edit`);
    await page.getByLabel("Текст", { exact: true }).fill("Змінений текст для другої версії.");
    await expect(page.getByRole("status").filter({ hasText: /^Збережено$/ })).toBeVisible();
    expect((await apiMine(context)).find((entry) => entry.id === id)?.state).toBe("changed");
    await page.goto("/library");
    await expect(page.getByRole("link", { name: escapeRe(name) })).toContainText("Є зміни");

    // Публікація через діалог: «Версія 2»; стара версія досі віддається.
    await page.goto(`/e/${id}/edit`);
    await publishFromEditor(page, id, "private", 2);
    expect((await fetchCardPng(page, id, 1)).status).toBe(200);
    const second = await fetchCardPng(page, id, 2);
    expect(second.status).toBe(200);
    expect([second.width, second.height]).toEqual([750, 1050]);
    expect((await apiMine(context)).find((entry) => entry.id === id)?.state).toBe("published");

    expect(await archive(context, id)).toBe(204);
  });

  test("доступ: приватний, за посиланням, знову приватний; ім'я автора на картці", async ({ page, context, browser }) => {
    const name = e2eName("доступ");
    const me = await apiMe(context);
    const { id } = await apiPublishedSpell(context, name, { visibility: "private", track: created.add });

    // Приватний: анонімові і картка, і PNG дають 404.
    expect((await anonCard(browser, id)).status).toBe(404);
    expect((await anonPng(browser, id)).status).toBe(404);

    // За посиланням: відкривається, ім'я автора приховане.
    await setSharing(context, id, "link", false);
    const open = await anonCard(browser, id);
    expect(open.status).toBe(200);
    expect(open.text).toContain("Версія 1");
    expect(open.text).not.toContain("Автор:");
    expect((await anonPng(browser, id)).status).toBe(200);

    // «Показувати ім'я автора»: на картці з'являється «Автор: …» (анонімові й власникові).
    await setSharing(context, id, "link", true);
    expect((await anonCard(browser, id)).text).toContain(`Автор: ${me.name}`);
    await page.goto(`/e/${id}`);
    await expect(page.getByText(`Автор: ${me.name}`)).toBeVisible();
    await setSharing(context, id, "link", false);
    expect((await anonCard(browser, id)).text).not.toContain("Автор:");

    // Назад у приватний: знову 404 (картка й PNG), автор бачить свою картку.
    await setSharing(context, id, "private", false);
    expect((await anonCard(browser, id)).status).toBe(404);
    expect((await anonPng(browser, id)).status).toBe(404);
    await page.goto(`/e/${id}`);
    await expect(page.getByText("Версія 1", { exact: true }).first()).toBeVisible();

    expect(await archive(context, id)).toBe(204);
  });

  test("форк (лише API, кнопки в UI немає): окремий запис із копією чернетки; архів обох", async ({ page, context }) => {
    const name = e2eName("форк");
    const { id } = await apiPublishedSpell(context, name, { track: created.add });

    spend(`форк: ${name}`);
    const forked = await context.request.post(`${BASE_URL}/api/v1/entries/${id}/fork`);
    expect(forked.status()).toBe(201);
    const fork = ((await forked.json()) as { id: string }).id;
    created.add(fork);
    expect(fork).not.toBe(id);

    // Форк: окремий запис без опублікованих версій і з тим самим вмістом чернетки.
    const draft = await context.request.get(`${BASE_URL}/api/v1/entries/${fork}/draft`);
    expect(draft.status()).toBe(200);
    const body = (await draft.json()) as { category: string; latest_version: number; draft: { name_uk: string } };
    expect(body.category).toBe("spell");
    expect(body.latest_version).toBe(0);
    expect(body.draft.name_uk).toBe(name);
    const mine = await apiMine(context);
    expect(mine.map((entry) => entry.id)).toEqual(expect.arrayContaining([id, fork]));
    expect(mine.find((entry) => entry.id === fork)?.state).toBe("unpublished");

    await page.goto("/library");
    await expect(page.getByText(name)).toHaveCount(2);

    expect(await archive(context, fork)).toBe(204);
    expect(await archive(context, id)).toBe(204);
    await page.reload();
    await expect(page.getByRole("heading", { name: "Моє homebrew", level: 1 })).toBeVisible();
    await expect(page.getByText(name)).toHaveCount(0);
  });
});
