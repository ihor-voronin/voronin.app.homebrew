import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { type Feature, FeatureList } from "./FeatureList";

function renderList(initial: Feature[] = []) {
  let latest: Feature[] = initial;
  function Harness() {
    const [features, setFeatures] = useState<Feature[]>(initial);
    return (
      <FeatureList
        value={features}
        onChange={(next) => {
          latest = next;
          setFeatures(next);
        }}
      />
    );
  }
  render(<Harness />);
  return () => latest;
}

describe("FeatureList", () => {
  it("FeatureList adds a feature with uses 2 per long rest", async () => {
    const last = renderList();

    await userEvent.click(screen.getByRole("button", { name: "Додати вміння" }));
    const feature = within(screen.getByRole("group", { name: "Вміння 1" }));
    await userEvent.clear(feature.getByLabelText("Назва вміння"));
    await userEvent.type(feature.getByLabelText("Назва вміння"), "Друге дихання");
    await userEvent.clear(feature.getByLabelText("Рівень"));
    await userEvent.type(feature.getByLabelText("Рівень"), "2");
    await userEvent.type(feature.getByLabelText("Опис"), "Бонусною дією ви відновлюєте хіти.");
    await userEvent.click(feature.getByRole("checkbox", { name: "Обмежена кількість використань" }));
    expect(feature.getByLabelText("Скільки разів")).toHaveValue("number");
    await userEvent.clear(feature.getByLabelText("Число використань"));
    await userEvent.type(feature.getByLabelText("Число використань"), "2");
    await userEvent.selectOptions(feature.getByLabelText("До відпочинку"), "long");

    expect(last()).toEqual([
      { name: "Друге дихання", level: 2, text_uk: "Бонусною дією ви відновлюєте хіти.", uses: { count: 2, per: "long" } },
    ]);
  });

  it("uses can scale: the proficiency bonus or an ability modifier instead of a number", async () => {
    const last = renderList([{ name: "Натхнення", level: 1, text_uk: "", uses: { count: 3, per: "long" } }]);

    const count = screen.getByLabelText("Скільки разів");
    expect(within(count).getAllByRole("option").map((option) => option.textContent)).toEqual([
      "стале число",
      "бонус майстерності",
      "модифікатор Сили",
      "модифікатор Спритності",
      "модифікатор Статури",
      "модифікатор Інтелекту",
      "модифікатор Мудрості",
      "модифікатор Харизми",
    ]);

    await userEvent.selectOptions(count, "модифікатор Харизми");
    expect(last()[0].uses).toEqual({ count: "cha_mod", per: "long" });
    expect(screen.queryByLabelText("Число використань")).not.toBeInTheDocument();

    await userEvent.selectOptions(count, "бонус майстерності");
    await userEvent.selectOptions(screen.getByLabelText("До відпочинку"), "short");
    expect(last()[0].uses).toEqual({ count: "proficiency_bonus", per: "short" });

    await userEvent.selectOptions(count, "стале число");
    expect(last()[0].uses).toEqual({ count: 1, per: "short" });
    expect(screen.getByLabelText("Число використань")).toHaveValue(1);
  });

  it("shows a scaling a draft already has", () => {
    renderList([{ name: "Удача", level: 1, text_uk: "", uses: { count: "wis_mod", per: "long" } }]);

    expect(screen.getByLabelText("Скільки разів")).toHaveValue("wis_mod");
  });

  it("never gives a feature without a name (the server refuses one) and restores the name on leaving the field", async () => {
    const last = renderList([{ name: "Лють", level: 1, text_uk: "", uses: null }]);

    const name = screen.getByLabelText("Назва вміння");
    await userEvent.clear(name);
    expect(screen.getByText("Вміння без назви не збережеться.")).toBeInTheDocument();
    expect(last()[0].name).toBe("Лють");
    await userEvent.tab();
    expect(name).toHaveValue("Лють");
  });

  it("refuses a level above 20 with the contract's words and removes a feature", async () => {
    const last = renderList([{ name: "Лють", level: 1, text_uk: "", uses: { count: 1, per: "short" } }]);

    await userEvent.clear(screen.getByLabelText("Рівень"));
    await userEvent.type(screen.getByLabelText("Рівень"), "21");
    expect(screen.getByText("Рівень уміння має бути від 1 до 20")).toBeInTheDocument();
    expect(last()[0].level).toBe(2);

    await userEvent.click(screen.getByRole("button", { name: "Прибрати вміння «Лють»" }));
    expect(last()).toEqual([]);
  });
});
