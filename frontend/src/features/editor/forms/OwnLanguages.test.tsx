import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { counterOf } from "../../../test/limits";
import { renderAt } from "../../../test/render";
import type { Errors } from "../draft";
import { HintedLanguagePicks, OwnLanguages } from "./OwnLanguages";

function renderList(Component: typeof OwnLanguages | typeof HintedLanguagePicks, initial: unknown[] | undefined, errors?: Errors) {
  let latest: unknown[] | undefined = initial;
  function Harness() {
    const [value, setValue] = useState(initial);
    return (
      <Component
        value={value ?? []}
        errors={errors}
        path="mechanics.languages_custom"
        onChange={(next) => {
          latest = next;
          setValue(next);
        }}
      />
    );
  }
  renderAt(<Harness />);
  return () => latest;
}

describe("OwnLanguages («Свої мови»)", () => {
  it("counts a name as the server does: without the spaces at its ends (dnd's rule)", () => {
    renderList(OwnLanguages, [
      { name_en: "Machine Speech", name_uk: `  ${"м".repeat(58)}  ` },
      { name_en: "Void Speech", name_uk: ` ${"м".repeat(62)} ` },
    ]);
    const within_ = (n: number) => within(screen.getByRole("group", { name: `Своя мова ${n}` }));

    const fits = within_(1).getByLabelText("Назва українською");
    expect(counterOf(fits).textContent).toContain("58 / 60");
    expect(counterOf(fits).textContent).toContain("До 60 символів.");
    expect(fits).not.toHaveAttribute("aria-invalid");
    const over = within_(2).getByLabelText("Назва українською");
    expect(counterOf(over).textContent).toContain("62 / 60 — скоротіть на 2"); // as the server's «зараз 62»
    expect(over).toHaveAttribute("aria-invalid", "true");
  });

  it("counts a pick's hint the same way", () => {
    renderList(HintedLanguagePicks, [{ count: 1, text_uk: `   ${"м".repeat(60)}   ` }]);

    expect(counterOf(screen.getByLabelText("Підказка")).textContent).toContain("60 / 60");
  });

  it("adds a language of the record's own by its Ukrainian and English names", async () => {
    const last = renderList(OwnLanguages, undefined);

    await userEvent.click(screen.getByRole("button", { name: "Додати свою мову" }));
    const row = within(screen.getByRole("group", { name: "Своя мова 1" }));
    await userEvent.type(row.getByLabelText("Назва українською"), "машинна мова");
    await userEvent.type(row.getByLabelText("Назва англійською"), "Machine Speech");

    expect(last()).toEqual([{ name_uk: "машинна мова", name_en: "Machine Speech" }]);
    expect(counterOf(row.getByLabelText("Назва англійською")).textContent).toContain("14 / 60");
  });

  it("takes a language out, and the field out of the draft with the last one", async () => {
    const last = renderList(OwnLanguages, [
      { name_en: "Machine Speech", name_uk: "машинна мова" },
      { name_en: "Void Speech", name_uk: "мова Порожнечі" },
    ]);

    await userEvent.click(screen.getByRole("button", { name: "Прибрати свою мову 1" }));
    expect(last()).toEqual([{ name_en: "Void Speech", name_uk: "мова Порожнечі" }]);
    expect(within(screen.getByRole("group", { name: "Своя мова 1" })).getByLabelText("Назва українською")).toHaveValue("мова Порожнечі");
    await userEvent.click(screen.getByRole("button", { name: "Прибрати свою мову 1" }));
    expect(last()).toBeUndefined();
  });

  it("shows the server's problem in place of the hint, a row's named «Рядок N»", () => {
    renderList(OwnLanguages, [{ name_en: "a", name_uk: "x" }, { name_en: "b", name_uk: "" }], {
      "mechanics.languages_custom": "Забагато.",
      "mechanics.languages_custom.1.name_uk": "Не може бути порожнім.",
      "mechanics.languages_custom_any.0.count": "Чуже.",
    });

    expect(screen.getByText("Забагато. Рядок 2: Не може бути порожнім.")).toBeInTheDocument();
    expect(screen.queryByText(/Мова, якої немає серед мов dnd/)).not.toBeInTheDocument();
  });
});

describe("HintedLanguagePicks («Мови на вибір із підказкою»)", () => {
  it("adds how many languages the player picks and the book's hint", async () => {
    const last = renderList(HintedLanguagePicks, undefined);

    await userEvent.click(screen.getByRole("button", { name: "Додати мови на вибір" }));
    expect(last()).toEqual([{ count: 1, text_uk: "" }]);
    const row = within(screen.getByRole("group", { name: "Мови на вибір 1" }));
    await userEvent.clear(row.getByLabelText("Скільки мов"));
    await userEvent.type(row.getByLabelText("Скільки мов"), "3");
    await userEvent.type(row.getByLabelText("Підказка"), "мертві мови");

    expect(last()).toEqual([{ count: 3, text_uk: "мертві мови" }]);
  });

  it("keeps a count from 1 to 10 and the book's English hint as it is", async () => {
    const last = renderList(HintedLanguagePicks, [{ count: 2, text_uk: "мертві мови", text_en: "dead languages" }]);
    const row = within(screen.getByRole("group", { name: "Мови на вибір 1" }));

    await userEvent.clear(row.getByLabelText("Скільки мов"));
    await userEvent.type(row.getByLabelText("Скільки мов"), "12");
    expect(row.getByText("Скільки мов має бути від 1 до 10")).toBeInTheDocument();
    expect(last()).toEqual([{ count: 1, text_uk: "мертві мови", text_en: "dead languages" }]);

    await userEvent.click(screen.getByRole("button", { name: "Прибрати мови на вибір 1" }));
    expect(last()).toBeUndefined();
  });
});
