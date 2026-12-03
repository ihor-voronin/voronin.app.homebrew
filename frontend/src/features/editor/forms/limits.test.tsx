import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";

import type { Category } from "../../../api/client";
import { stubApi } from "../../../test/api";
import { renderForm } from "../../../test/form";
import { counterOf } from "../../../test/limits";
import { REFERENCE_KEYS } from "../../../test/referenceKeys";
import { emptyDraft } from "../draft";

/** By the label's whole text, a note included («необов'язково»). */
const NAMES = { "Назва українською": "120", "Назва англійською необов'язково": "120" };
const FEATURE = { "Назва вміння": "120", Опис: "20\u00a0000" };

/** Every field of a form the author types into, with the limit its counter states (selects have none). */
const LIMITED: Record<Category, Record<string, string>> = {
  spell: {
    ...NAMES,
    "Час накладання": "300",
    Дистанція: "300",
    Компоненти: "300",
    Тривалість: "300",
    Текст: "20\u00a0000",
    "На вищих рівнях необов'язково": "20\u00a0000",
  },
  item: {
    ...NAMES,
    Вага: "300",
    Вартість: "300",
    Текст: "20\u00a0000",
    Шкода: "300",
    Властивості: "300",
    "Клас захисту": "300",
    "Вимога до сили": "300",
    Прихованість: "300",
    "Базовий предмет": "300",
    Група: "300",
  },
  feat: { ...NAMES, "Передумова необов'язково": "300", Текст: "20\u00a0000" },
  optionalfeature: { ...NAMES, "Передумова необов'язково": "300", Текст: "20\u00a0000" },
  background: { ...NAMES, Особливість: "300", Текст: "20\u00a0000" },
  class: { ...NAMES, "Опис класу": "20\u00a0000", "Назва підкласів": "300", ...FEATURE },
  subclass: { ...NAMES, "Опис підкласу": "20\u00a0000", Клас: "300", ...FEATURE },
  species: { ...NAMES, "Опис виду": "20\u00a0000", "Основний вид": "300", ...FEATURE },
};

beforeEach(() => {
  stubApi({
    "GET /api/v1/mine": { status: 200, body: { entries: [] } },
    "GET /api/v1/reference/keys": { status: 200, body: REFERENCE_KEYS },
    "GET /api/v1/reference/species": { status: 200, body: [] },
    "GET /api/v1/reference/spells": { status: 200, body: [] },
  });
});

describe("every limited field of every form", () => {
  it.each(Object.keys(LIMITED) as Category[])("%s: shows its counter, also when empty, and states the limit", (category) => {
    const draft = emptyDraft(category);
    const feature = { name: "Нове вміння", level: 1, text_uk: "", uses: null };
    renderForm(category, "Назва вміння" in LIMITED[category] ? { ...draft, features: [feature] } : draft);

    for (const [label, limit] of Object.entries(LIMITED[category])) {
      const counter = counterOf(screen.getByLabelText(label, { exact: true, selector: "input, textarea" }));
      expect(counter.textContent, label).toContain(`До ${limit} символів.`);
      expect(counter.textContent, label).toMatch(new RegExp(`\\d+ / ${limit}`));
    }
  });
});
