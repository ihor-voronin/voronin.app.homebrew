import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { renderAt } from "../../../test/render";
import type { Errors } from "../draft";
import { EquipmentList } from "./EquipmentList";

/** The list with its own state, the way a form drives it; `latest()` is the last value it saved. */
function renderList(initial: unknown[], errors: Errors = {}) {
  let latest: unknown[] = initial;
  function Harness() {
    const [value, setValue] = useState(initial);
    return (
      <EquipmentList
        value={value}
        onChange={(next) => {
          latest = next;
          setValue(next);
        }}
        errors={errors}
      />
    );
  }
  renderAt(<Harness />);
  return () => latest;
}

const PRAYER = {
  a: [{ special: "prayer book", text_uk: "молитовник", quantity: 1 }],
  b: [{ special: "prayer wheel", text_uk: "prayer wheel", quantity: 1 }],
  c: [{ item: "dagger", quantity: 1 }],
};
const TOOLS = {
  a: [{ equipment_type: "toolArtisan", except: ["alchemist's supplies"], quantity: 1, text_uk: "будь-які ремісничі інструменти, крім алхімічних" }],
  b: [{ item: "torch", quantity: 10 }],
};

describe("EquipmentList", () => {
  it("edits the plain list and keeps every choice group as it was", async () => {
    const latest = renderList([{ _: [{ item: "common clothes", quantity: 1 }] }, PRAYER, TOOLS]);

    await userEvent.clear(screen.getByLabelText("Предмет 1"));
    await userEvent.type(screen.getByLabelText("Предмет 1"), "robes");
    await userEvent.click(screen.getByRole("button", { name: "Додати предмет" }));
    await userEvent.type(screen.getByLabelText("Предмет 2"), "pouch");

    expect(latest()).toEqual([{ _: [{ item: "robes", quantity: 1 }, { item: "pouch", quantity: 1 }] }, PRAYER, TOOLS]);
  });

  it("lists a choice group read-only with Ukrainian letters, text_uk first, else the item or the special", () => {
    renderList([{ _: [{ item: "common clothes", quantity: 1 }] }, PRAYER, TOOLS]);

    expect(screen.getByText("Вибір: а) молитовник б) prayer wheel в) dagger")).toBeInTheDocument();
    expect(screen.getByText("Вибір: а) будь-які ремісничі інструменти, крім алхімічних б) 10 × torch")).toBeInTheDocument();
    expect(screen.queryByLabelText("Предмет 2")).not.toBeInTheDocument();
  });

  it("keeps the plain list's money and specials, in their place, when an item is edited", async () => {
    const special = { special: "letter of introduction", text_uk: "рекомендаційний лист", quantity: 1 };
    const money = { money: { gp: 10 } };
    const latest = renderList([PRAYER, { _: [{ item: "pouch", quantity: 1 }, special, money] }, { _: [{ item: "torch", quantity: 1 }] }]);

    expect(screen.getByText("рекомендаційний лист")).toBeInTheDocument();
    expect(screen.getByText("10 зм")).toBeInTheDocument();
    await userEvent.tripleClick(screen.getByLabelText("Кількість 1"));
    await userEvent.keyboard("2");

    // Only the first plain group is the list; the later one stays as it was, like the choice before it.
    expect(latest()).toEqual([PRAYER, { _: [{ item: "pouch", quantity: 2 }, special, money] }, { _: [{ item: "torch", quantity: 1 }] }]);
    expect(screen.queryByDisplayValue("torch")).not.toBeInTheDocument();
  });

  it("drops the plain group once it is empty and puts a new one first", async () => {
    const latest = renderList([{ _: [{ item: "pouch", quantity: 1 }] }, PRAYER]);

    await userEvent.click(screen.getByRole("button", { name: "Прибрати предмет 1" }));
    expect(latest()).toEqual([PRAYER]);

    await userEvent.click(screen.getByRole("button", { name: "Додати предмет" }));
    await userEvent.type(screen.getByLabelText("Предмет 1"), "Torch");
    expect(latest()).toEqual([{ _: [{ item: "torch", quantity: 1 }] }, PRAYER]);
  });

  it("trims an item name when the field is left, never while it is typed", async () => {
    const latest = renderList([]);

    await userEvent.click(screen.getByRole("button", { name: "Додати предмет" }));
    await userEvent.type(screen.getByLabelText("Предмет 1"), " Common clothes ");
    expect(latest()).toEqual([{ _: [{ item: " common clothes ", quantity: 1 }] }]);
    await userEvent.tab();

    expect(latest()).toEqual([{ _: [{ item: "common clothes", quantity: 1 }] }]);
  });

  it("fixes the item names of an older draft when it is loaded, in every group", () => {
    const latest = renderList([
      { _: [{ item: "Torch", quantity: 2 }, { special: "Letter", text_uk: "Лист", quantity: 1 }, { money: { gp: 5 } }] },
      { a: [{ item: " rope ", quantity: 1 }], b: [{ item: "Dagger", quantity: 1 }] },
    ]);

    expect(screen.getByLabelText("Предмет 1")).toHaveValue("torch");
    expect(latest()).toEqual([
      { _: [{ item: "torch", quantity: 2 }, { special: "Letter", text_uk: "Лист", quantity: 1 }, { money: { gp: 5 } }] },
      { a: [{ item: "rope", quantity: 1 }], b: [{ item: "dagger", quantity: 1 }] },
    ]);
  });

  it("leaves a loaded list that needs no fix as it is", () => {
    const initial = [{ _: [{ item: "torch", quantity: 1 }] }, PRAYER];
    const latest = renderList(initial);

    expect(latest()).toBe(initial);
  });

  it("names the row of a publish error", () => {
    renderList([PRAYER, { _: [{ item: "torch", quantity: 1 }, { money: { gp: 5 } }, { item: "Rope ", quantity: 1 }] }], {
      "mechanics.starting_equipment.0": "Варіанти вибору — a, b, c… поспіль",
      "mechanics.starting_equipment.1._.2": "Назва предмета — як у довіднику dnd",
    });

    expect(screen.getByText("Варіанти вибору — a, b, c… поспіль Рядок 3: Назва предмета — як у довіднику dnd")).toBeInTheDocument();
  });
});
