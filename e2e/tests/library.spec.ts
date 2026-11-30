import { BASE_URL, hasState, missingMessage } from "../lib/env.ts";
import { expect, test } from "../lib/fixtures.ts";

/** Порядок вкладок і підписи: `KINDS` у frontend/src/features/kinds.ts. */
const TABS = [
  ["spell", "Закляття"],
  ["item", "Предмети"],
  ["feat", "Риси"],
  ["optionalfeature", "Додаткові риси"],
  ["background", "Передісторії"],
  ["class", "Класи"],
  ["subclass", "Підкласи"],
  ["species", "Види"],
] as const;

test.describe("бібліотека", () => {
  test.skip(!hasState("main"), missingMessage("main"));

  test("вкладки: клавіатура (стрілки, Home, End) і лічильники за типами", async ({ page, context }) => {
    // Очікувані числа з API так само, як їх рахує сторінка: свої записи + збережені чужі (без повторів).
    const mine = ((await (await context.request.get(`${BASE_URL}/api/v1/mine`)).json()) as { entries: { id: string; category: string }[] }).entries;
    const library = ((await (await context.request.get(`${BASE_URL}/api/v1/library/me`)).json()) as { items: { id: string; category: string }[] }).items;
    const own = new Set(mine.map((entry) => entry.id));
    const all = [...mine, ...library.filter((item) => !own.has(item.id))];

    await page.goto("/library");
    const tabs = page.getByRole("tablist", { name: "Тип запису" }).getByRole("tab");
    await expect(tabs).toHaveCount(TABS.length);

    for (const [index, [category, label]] of TABS.entries()) {
      const tab = tabs.nth(index);
      await expect(tab).toContainText(label);
      const shown = ((await tab.innerText()).match(/(\d+)\s*$/) ?? [])[1];
      expect(Number(shown ?? 0), `лічильник вкладки «${label}»`).toBe(all.filter((entry) => entry.category === category).length);
    }

    const selected = async () => tabs.evaluateAll((nodes) => nodes.findIndex((node) => node.getAttribute("aria-selected") === "true"));
    await tabs.first().click();
    await expect.poll(selected).toBe(0);
    await page.keyboard.press("ArrowRight");
    await expect.poll(selected).toBe(1);
    await expect(tabs.nth(1)).toBeFocused();
    await page.keyboard.press("ArrowRight");
    await expect.poll(selected).toBe(2);
    await page.keyboard.press("ArrowLeft");
    await expect.poll(selected).toBe(1);
    await page.keyboard.press("End");
    await expect.poll(selected).toBe(TABS.length - 1);
    await expect(tabs.last()).toBeFocused();
    await page.keyboard.press("Home");
    await expect.poll(selected).toBe(0);
    await expect(tabs.first()).toBeFocused();
  });
});
