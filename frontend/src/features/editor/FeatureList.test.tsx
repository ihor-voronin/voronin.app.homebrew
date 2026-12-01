import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { stubApi } from "../../test/api";
import { REFERENCE_KEYS } from "../../test/referenceKeys";
import { renderAt } from "../../test/render";
import type { Errors } from "./draft";
import { type Feature, FeatureList } from "./FeatureList";

function renderList(initial: Feature[] = [], errors: Errors = {}) {
  let latest: Feature[] = initial;
  function Harness() {
    const [features, setFeatures] = useState<Feature[]>(initial);
    return (
      <FeatureList
        value={features}
        errors={errors}
        source="від підкласу «Шлях бурі»"
        onChange={(next) => {
          latest = next;
          setFeatures(next);
        }}
      />
    );
  }
  renderAt(<Harness />);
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

  it("gives each feature its own effects, from its level, with ids unique across the features", async () => {
    stubApi({ "GET /api/v1/reference/keys": { status: 200, body: REFERENCE_KEYS } });
    const last = renderList([
      {
        name: "Лють",
        level: 1,
        text_uk: "",
        uses: null,
        effects: { format: 1, grants: [{ id: "defense-1", type: "defense", mode: "resistance", damage: ["cold"] }], coverage: "full" },
      },
      { name: "Буря", level: 6, text_uk: "", uses: null },
    ]);

    const storm = within(screen.getByRole("group", { name: "Вміння 2" }));
    await userEvent.click(storm.getByRole("button", { name: "+ Додати ефект" }));
    await userEvent.click(within(storm.getByRole("list", { name: "Який ефект додати" })).getByRole("button", { name: "Опори й імунітети" }));
    expect(last()[1].effects).toEqual({
      format: 1,
      grants: [{ id: expect.stringMatching(/^defense-[a-z0-9]{4}$/), type: "defense", mode: "resistance" }],
      coverage: "full",
    });
    expect(storm.getByText("Опір: (не обрано) — від підкласу «Шлях бурі»")).toBeInTheDocument();
    await userEvent.click(storm.getByText("З якого рівня"));
    expect(storm.getByLabelText(/З рівня/)).toHaveAccessibleDescription(expect.stringContaining("з рівня вміння (6)"));

    await userEvent.click(storm.getByRole("button", { name: "Прибрати ефект 1: Опір чи імунітет" }));
    expect(last()[1]).not.toHaveProperty("effects");
    expect(last()[0].effects?.grants).toHaveLength(1);
  });

  it("shows a feature's effects problems on its cards", () => {
    renderList(
      [
        {
          name: "Лють",
          level: 3,
          text_uk: "",
          uses: null,
          effects: { format: 1, grants: [{ id: "bonus-1", type: "bonus", value: 1 }], coverage: "full" },
        },
      ],
      { "features.0.effects.grants.0.target": "Немає обовʼязкового поля" },
    );
    const card = within(screen.getByRole("group", { name: "Ефект 1: Бонус" }));
    expect(card.getByLabelText("До чого")).toHaveAccessibleDescription(expect.stringContaining("Немає обовʼязкового поля"));
  });
});
