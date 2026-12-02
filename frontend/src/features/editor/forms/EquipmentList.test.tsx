import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { renderAt } from "../../../test/render";
import { EquipmentList } from "./EquipmentList";

/** The list with its own state, the way a form drives it; `latest()` is the last value it saved. */
function renderList(initial: unknown[]) {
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
});
