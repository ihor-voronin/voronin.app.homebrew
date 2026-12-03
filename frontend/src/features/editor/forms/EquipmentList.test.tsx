import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { counterOf, description } from "../../../test/limits";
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

/** A group the list shows read-only, by the start of its text. */
const groupOf = (text: RegExp) => within(screen.getByText(text).closest("li") as HTMLElement);

describe("EquipmentList", () => {
  it("an item's name has the one-line limit: its counter, and the field invalid past it", () => {
    renderList([{ _: [{ item: "torch", quantity: 1 }, { item: "x".repeat(305), quantity: 1 }] }]);

    expect(counterOf(screen.getByLabelText("Предмет 1")).textContent).toContain("5 / 300");
    expect(description(screen.getByLabelText("Предмет 1"))).toContain("До 300 символів.");
    const long = screen.getByLabelText("Предмет 2");
    expect(counterOf(long).textContent).toContain("305 / 300 — скоротіть на 5");
    expect(long).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Предмет 1")).not.toHaveAttribute("aria-invalid");
  });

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

  it("never saves on its own when a list is opened, even with names that are not dnd's (an older draft's «Torch»)", () => {
    // A save on opening would go through the editor's edit and drop a pending «restore the local copy» offer: the
    // author fixes such a name with one blur, or the publish names its row.
    const initial = [{ _: [{ item: "Torch", quantity: 1 }] }, { a: [{ item: " rope ", quantity: 1 }], b: [{ item: "Dagger", quantity: 1 }] }];
    const latest = renderList(initial);

    expect(screen.getByLabelText("Предмет 1")).toHaveValue("Torch");
    expect(latest()).toBe(initial);
  });

  it("shows a problem inside a pick under that pick, naming the option and the item, once", () => {
    const pick = { a: [{ item: "x".repeat(305), quantity: 1 }], b: [{ item: "torch", quantity: 1 }] };
    const message = "Не довше 300 символів: зараз 305, скоротіть на 5";
    renderList([{ _: [{ item: "pouch", quantity: 1 }] }, pick], { "mechanics.starting_equipment.1.a.0.item": message });

    const group = groupOf(/^Вибір: а\) x+/);
    expect(group.getByText("Варіант а, предмет 1: не довше 300 символів: зараз 305, скоротіть на 5")).toBeInTheDocument();
    expect(screen.getAllByText(/не довше 300 символів|Не довше 300 символів/)).toHaveLength(1);
    // The group's button is described by what blocks it.
    expect(screen.getByRole("button", { name: "Прибрати вибір 1" })).toHaveAccessibleDescription(/предмет 1: не довше 300/);
  });

  it("says an over-long text of a pick before any publish, the way the server will", () => {
    const pick = { a: [{ special: "x", text_uk: "я".repeat(310) }], b: [{ item: "torch", quantity: 1 }] };
    renderList([pick]);

    expect(groupOf(/^Вибір: а\) я+/).getByText("Варіант а, предмет 1: не довше 300 символів: зараз 310, скоротіть на 10")).toBeInTheDocument();
  });

  it("numbers picks and «Також» groups each on their own, and leaves a group's own text as its name", () => {
    renderList([{ _: [{ item: "pouch", quantity: 1 }] }, PRAYER, { _: [{ item: "rope", quantity: 1 }] }, TOOLS]);

    expect(screen.getAllByRole("button", { name: /^Прибрати (вибір|«Також») \d$/ }).map((button) => button.getAttribute("aria-label"))).toEqual([
      "Прибрати вибір 1",
      "Прибрати «Також» 1",
      "Прибрати вибір 2",
    ]);
    expect(screen.getByText("Також: rope").closest("li")).not.toHaveAttribute("aria-label");
  });

  it("a pick taken out can be put back until the next change of the list", async () => {
    const original = [{ _: [{ item: "pouch", quantity: 1 }] }, PRAYER, TOOLS];
    const latest = renderList(original);

    await userEvent.click(screen.getByRole("button", { name: "Прибрати вибір 1" }));
    expect(latest()).toEqual([{ _: [{ item: "pouch", quantity: 1 }] }, TOOLS]);
    expect(screen.getByText(/Вибір прибрано/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Повернути" }));
    expect(latest()).toEqual(original);
    expect(screen.queryByText(/Вибір прибрано/)).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Прибрати вибір 2" }));
    await userEvent.type(screen.getByLabelText("Предмет 1"), "s");
    expect(screen.queryByRole("button", { name: "Повернути" })).not.toBeInTheDocument();
  });

  it("two removals in a row are both put back by one «Повернути»", async () => {
    const original = [{ _: [{ item: "pouch", quantity: 1 }] }, PRAYER, TOOLS];
    const latest = renderList(original);

    await userEvent.click(screen.getByRole("button", { name: "Прибрати вибір 1" }));
    await userEvent.click(screen.getByRole("button", { name: "Прибрати вибір 1" })); // now TOOLS
    expect(latest()).toEqual([{ _: [{ item: "pouch", quantity: 1 }] }]);
    expect(screen.getByText(/Прибрано груп: 2/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Повернути" }));
    expect(latest()).toEqual(original);
  });

  it("a group's button keeps its group: the button under a second click is the next group's own, not a reused one", async () => {
    renderList([{ _: [{ item: "pouch", quantity: 1 }] }, PRAYER, TOOLS]);
    const tools = screen.getByRole("button", { name: "Прибрати вибір 2" });

    await userEvent.click(screen.getByRole("button", { name: "Прибрати вибір 1" }));

    expect(screen.getByRole("button", { name: "Прибрати вибір 1" })).toBe(tools); // the same element, renumbered
  });

  it("moves focus to «Повернути» after a removal, and back to the group's button after it", async () => {
    renderList([{ _: [{ item: "pouch", quantity: 1 }] }, PRAYER, TOOLS]);

    await userEvent.click(screen.getByRole("button", { name: "Прибрати вибір 2" }));
    expect(screen.getByRole("button", { name: "Повернути" })).toHaveFocus();

    await userEvent.keyboard("{Enter}");
    expect(screen.getByRole("button", { name: "Прибрати вибір 2" })).toHaveFocus();
  });

  it("names the row of a publish error", () => {
    renderList([PRAYER, { _: [{ item: "torch", quantity: 1 }, { money: { gp: 5 } }, { item: "Rope ", quantity: 1 }] }], {
      "mechanics.starting_equipment.0": "Варіанти вибору — a, b, c… поспіль",
      "mechanics.starting_equipment.1._.2": "Назва предмета — як у довіднику dnd",
    });

    expect(screen.getByText("Варіанти вибору — a, b, c… поспіль Рядок 3: Назва предмета — як у довіднику dnd")).toBeInTheDocument();
  });
});
