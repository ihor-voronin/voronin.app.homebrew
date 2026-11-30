import type { Page } from "@playwright/test";

import { hasState, missingMessage } from "../lib/env.ts";
import { archive, createEntryUi, e2eName, fetchCardPng, publishFromEditor, tracker } from "../lib/entries.ts";
import { expect, test } from "../lib/fixtures.ts";

const created = tracker("main");

/** Кожен тип запису через UI: мінімум, якого вимагає R19 (completeness.py) і контракт. */
interface KindCase {
  /** Підпис типу в списку `/new` і на картці. */
  label: string;
  name: string;
  fill: (page: Page) => Promise<void>;
}

const text = "Тестовий опис для e2e-перевірки. Видаляється автоматично.";

const CASES: KindCase[] = [
  {
    label: "Клас",
    name: "клас",
    fill: async (page) => {
      await page.getByLabel("Опис класу").fill(text);
      await page.getByLabel("Кістка хітів", { exact: true }).selectOption({ label: "к8" });
      const saves = page.getByRole("group", { name: "Рятівні кидки" });
      await saves.getByRole("button", { name: "Статура", exact: true }).click();
      await saves.getByRole("button", { name: "Мудрість", exact: true }).click();
    },
  },
  {
    label: "Підклас",
    name: "підклас",
    fill: async (page) => {
      await page.getByLabel("Опис підкласу").fill(text);
      // Книжковий клас: не потрібен окремий опублікований клас (економить бюджет створення).
      await page.getByLabel("Клас", { exact: true }).fill("fighter");
      await page.getByLabel("Рівень", { exact: true }).fill("3");
    },
  },
  {
    label: "Вид",
    name: "вид",
    fill: async (page) => {
      await page.getByLabel("Опис виду").fill(text);
      await page.getByLabel("Розмір", { exact: true }).selectOption({ label: "Середній" });
      await page.getByLabel("Швидкість", { exact: true }).fill("30");
    },
  },
  {
    label: "Вид",
    name: "підвид",
    fill: async (page) => {
      await page.getByLabel("Опис виду").fill(text);
      // Підвид — той самий редактор виду з полем «Основний вид» (книжкова назва).
      await page.getByLabel("Основний вид", { exact: true }).fill("dwarf");
      await page.getByLabel("Розмір", { exact: true }).selectOption({ label: "Середній" });
      await page.getByLabel("Швидкість", { exact: true }).fill("25");
    },
  },
  {
    label: "Передісторія",
    name: "передісторія",
    fill: async (page) => {
      await page.getByLabel("Особливість", { exact: true }).fill("Тестова особливість");
      await page.getByLabel("Текст", { exact: true }).fill(text);
    },
  },
  {
    label: "Риса",
    name: "риса",
    fill: async (page) => {
      await page.getByLabel("Текст", { exact: true }).fill(text);
    },
  },
  {
    label: "Додаткова риса",
    name: "додаткова риса",
    fill: async (page) => {
      await page.getByLabel("Текст", { exact: true }).fill(text);
    },
  },
  {
    label: "Предмет",
    name: "предмет",
    fill: async (page) => {
      await page.getByLabel("Тип", { exact: true }).selectOption({ label: "Зілля" });
      await page.getByLabel("Текст", { exact: true }).fill(text);
    },
  },
];

test.describe("усі типи записів через UI (закляття — у main.spec.ts)", () => {
  test.skip(!hasState("main"), missingMessage("main"));
  test.setTimeout(150_000);
  test.afterAll(async ({ browser }) => created.cleanup(browser));

  for (const kind of CASES) {
    test(`${kind.name}: створення, публікація «Приватний», картка, PNG`, async ({ page, context }) => {
      const name = e2eName(kind.name);
      const id = created.add(await createEntryUi(page, kind.label, name));
      await kind.fill(page);
      await expect(page.getByRole("status").filter({ hasText: /^Збережено$/ })).toBeVisible();
      await publishFromEditor(page, id, "private");

      await expect(page.locator(".app-card-meta").getByText(kind.label, { exact: true })).toBeVisible();
      const png = await fetchCardPng(page, id);
      expect(png.status).toBe(200);
      expect(png.contentType).toContain("image/png");
      expect([png.width, png.height]).toEqual([750, 1050]);

      expect(await archive(context, id)).toBe(204);
    });
  }
});
