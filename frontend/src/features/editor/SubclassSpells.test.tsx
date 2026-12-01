import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it } from "vitest";

import { stubApi } from "../../test/api";
import { renderAt } from "../../test/render";
import type { Errors } from "./draft";
import { SubclassSpells, type SubclassSpellsValue } from "./SubclassSpells";

const HB_SPELL = "hb-stormbolta";
const OLD_SPELL = "hb-oldspellaa";
const REFERENCE_SPELLS = [
  { name_uk: "Благословення", name_en: "Bless" },
  { name_uk: "Лікування ран", name_en: "Cure Wounds" },
  { name_uk: null, name_en: "Blade Ward" },
  { name_uk: "Духовна зброя", name_en: "Spiritual Weapon" },
];
const CATALOG_SPELLS = {
  items: [
    { id: HB_SPELL, kind: "spell", name_uk: "Блискавичний болт", name_en: "Storm Bolt", line: "Закляття, 1-й рівень", author: null, version: 1 },
  ],
  page: 1,
  pages: 1,
  total: 1,
};

function renderSpells(initial: SubclassSpellsValue | null = null, errors: Errors = {}) {
  let latest: SubclassSpellsValue | null = initial;
  function Harness() {
    const [value, setValue] = useState(initial);
    return (
      <SubclassSpells
        value={value}
        firstLevel={1}
        errors={errors}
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

beforeEach(() => {
  stubApi({
    "GET /api/v1/reference/spells": { status: 200, body: REFERENCE_SPELLS },
    "GET /api/v1/catalog": { status: 200, body: CATALOG_SPELLS },
    [`GET /api/v1/entries/${OLD_SPELL}`]: { status: 200, body: { id: OLD_SPELL, category: "spell", latest_version: 3 } },
    [`GET /api/v1/entries/${OLD_SPELL}/versions/3`]: {
      status: 200,
      body: { compendium: { category: "spell", name_uk: "Давнє закляття" }, mechanics: null },
    },
  });
});

describe("SubclassSpells", () => {
  it("gives no subclass_spells until the subclass gives spells, then a mode and a first level", async () => {
    const last = renderSpells();

    expect(screen.queryByRole("group", { name: "Ці закляття" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("checkbox", { name: /Підклас дає закляття/ }));

    expect(last()).toEqual({ mode: "prepared", by_level: { "1": [] } });
    const mode = within(screen.getByRole("group", { name: "Ці закляття" }));
    expect(mode.getByRole("radio", { name: /завжди підготовлені/ })).toBeChecked();
    await userEvent.click(mode.getByRole("radio", { name: /додаються до списку класу/ }));
    expect(last()?.mode).toBe("expanded");

    await userEvent.click(screen.getByRole("checkbox", { name: /Підклас дає закляття/ }));
    expect(last()).toBeNull();
  });

  it("picks dnd's spells by either name and published homebrew spells from the catalog", async () => {
    const last = renderSpells({ mode: "prepared", by_level: { "1": [] } });

    const level = within(screen.getByRole("group", { name: "Закляття 1-го рівня" }));
    await userEvent.type(level.getByLabelText("Знайти закляття для 1-го рівня"), "благосл");
    await userEvent.click(await level.findByRole("button", { name: "Благословення (Bless)" }));
    expect(last()?.by_level).toEqual({ "1": [{ name_en: "Bless" }] });
    expect(level.getByLabelText("Знайти закляття для 1-го рівня")).toHaveValue("");

    await userEvent.type(level.getByLabelText("Знайти закляття для 1-го рівня"), "bl");
    expect(await level.findByRole("button", { name: "Blade Ward" })).toBeInTheDocument();
    // Bless is picked already: not offered again.
    expect(level.queryByRole("button", { name: "Благословення (Bless)" })).not.toBeInTheDocument();
    await userEvent.click(await level.findByRole("button", { name: "Блискавичний болт · homebrew" }));

    expect(last()?.by_level).toEqual({ "1": [{ name_en: "Bless" }, { homebrew: HB_SPELL }] });
    const picked = within(level.getByRole("list", { name: "Закляття 1-го рівня" }));
    expect(picked.getByText("Благословення (Bless)")).toBeInTheDocument();
    expect(picked.getByText("Блискавичний болт · homebrew")).toBeInTheDocument();

    await userEvent.click(level.getByRole("button", { name: "Прибрати «Благословення (Bless)» з 1-го рівня" }));
    expect(last()?.by_level).toEqual({ "1": [{ homebrew: HB_SPELL }] });
  });

  it("says dnd's list is unavailable when it could not be loaded, and still finds homebrew spells", async () => {
    stubApi({
      "GET /api/v1/reference/spells": { status: 503, body: { status: 503, title: "Сервіс тимчасово недоступний" }, contentType: "application/problem+json" },
      "GET /api/v1/catalog": { status: 200, body: { items: [], page: 1, pages: 0, total: 0 } },
    });
    renderSpells({ mode: "prepared", by_level: { "1": [] } });

    await userEvent.type(screen.getByLabelText("Знайти закляття для 1-го рівня"), "bless");

    expect(await screen.findByText("Список заклять із книги зараз недоступний. У каталозі homebrew нічого не знайдено.")).toBeInTheDocument();
    expect(screen.queryByText(/У книзі такого закляття немає/)).not.toBeInTheDocument();
  });

  it("asks before dropping the picked spells, and keeps them on «Залишити»", async () => {
    const last = renderSpells({ mode: "prepared", by_level: { "1": [{ name_en: "Bless" }], "3": [{ name_en: "Spiritual Weapon" }] } });

    await userEvent.click(screen.getByRole("checkbox", { name: /Підклас дає закляття/ }));
    expect(screen.getByText("Прибрати всі закляття підкласу (2)? Їх доведеться обирати знову.")).toBeInTheDocument();
    expect(last()?.by_level).toEqual({ "1": [{ name_en: "Bless" }], "3": [{ name_en: "Spiritual Weapon" }] });
    await userEvent.click(screen.getByRole("button", { name: "Залишити" }));
    expect(screen.queryByText(/Прибрати всі закляття/)).not.toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: /Підклас дає закляття/ })).toBeChecked();

    await userEvent.click(screen.getByRole("checkbox", { name: /Підклас дає закляття/ }));
    await userEvent.click(screen.getByRole("button", { name: "Прибрати закляття" }));
    expect(last()).toBeNull();
  });

  it("the question takes the focus on «Залишити», Escape keeps the spells, and the focus comes back to the checkbox", async () => {
    const last = renderSpells({ mode: "prepared", by_level: { "1": [{ name_en: "Bless" }] } });
    const toggle = screen.getByRole("checkbox", { name: /Підклас дає закляття/ });

    await userEvent.click(toggle);
    expect(screen.getByRole("alert")).toHaveTextContent("Прибрати всі закляття підкласу (1)?");
    expect(screen.getByRole("button", { name: "Залишити" })).toHaveFocus(); // not the destructive one
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(toggle).toHaveFocus();
    expect(last()?.by_level).toEqual({ "1": [{ name_en: "Bless" }] });

    await userEvent.click(toggle);
    await userEvent.click(screen.getByRole("button", { name: "Залишити" }));
    expect(toggle).toHaveFocus();

    await userEvent.click(toggle);
    await userEvent.click(screen.getByRole("button", { name: "Прибрати закляття" }));
    expect(last()).toBeNull();
    expect(screen.getByRole("checkbox", { name: /Підклас дає закляття/ })).toHaveFocus();
  });

  it("closes the question when the last pick is removed meanwhile", async () => {
    renderSpells({ mode: "prepared", by_level: { "1": [{ name_en: "Bless" }] } });

    await userEvent.click(screen.getByRole("checkbox", { name: /Підклас дає закляття/ }));
    expect(screen.getByRole("alert")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Прибрати «.*Bless.*» з 1-го рівня/ }));

    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("names a homebrew spell picked earlier by its published name", async () => {
    renderSpells({ mode: "expanded", by_level: { "3": [{ homebrew: OLD_SPELL }, { name_en: "Spiritual Weapon" }] } });

    expect(await screen.findByText("Давнє закляття · homebrew")).toBeInTheDocument();
    expect(await screen.findByText("Духовна зброя (Spiritual Weapon)")).toBeInTheDocument();
  });

  it("adds levels two apart, moves a level, removes one, keeping the levels in order", async () => {
    const last = renderSpells({ mode: "prepared", by_level: { "1": [{ name_en: "Bless" }] } });

    await userEvent.click(screen.getByRole("button", { name: "Додати рівень" }));
    expect(Object.keys(last()!.by_level)).toEqual(["1", "3"]);

    const third = within(screen.getByRole("group", { name: "Закляття 3-го рівня" }));
    await userEvent.selectOptions(third.getByLabelText("Рівень класу"), "5-й");
    expect(last()?.by_level).toEqual({ "1": [{ name_en: "Bless" }], "5": [] });

    await userEvent.click(screen.getByRole("button", { name: "Прибрати 1-й рівень заклять" }));
    expect(last()?.by_level).toEqual({ "5": [] });
  });

  it("shows the publish's problems on the level they are about (subclass_spell_unavailable)", () => {
    renderSpells(
      { mode: "prepared", by_level: { "1": [{ name_en: "Bless" }], "3": [{ homebrew: HB_SPELL }] } },
      { "data.subclass_spells.by_level.3": "Закляття hb-stormbolta не опубліковане для всіх" },
    );

    const third = within(screen.getByRole("group", { name: "Закляття 3-го рівня" }));
    expect(third.getByText("Закляття hb-stormbolta не опубліковане для всіх")).toBeInTheDocument();
    const first = within(screen.getByRole("group", { name: "Закляття 1-го рівня" }));
    expect(first.queryByText(/не опубліковане/)).not.toBeInTheDocument();
  });
});
