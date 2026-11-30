import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import type { SlotTables } from "../../api/client";
import { cellAt } from "../../test/levels";
import { readRepoJson } from "../../test/repo";
import { LevelTable, type LevelTableProps, setAtLevel } from "./LevelTable";

const TABLES = readRepoJson<SlotTables>("src/homebrew/authoring/domain/slot_tables.json");

function renderTable(props: Partial<LevelTableProps>) {
  let cantrips: number[] = [];
  function Harness() {
    const [value, setValue] = useState<number[]>([]);
    return (
      <LevelTable
        progression="full"
        tables={TABLES}
        features={[]}
        cantrips={value}
        spellsKnown={null}
        onCantrips={(next) => {
          cantrips = next;
          setValue(next);
        }}
        onSpellsKnown={() => {}}
        {...props}
      />
    );
  }
  render(<Harness />);
  return () => cantrips;
}

describe("LevelTable", () => {
  it("shows the slots of the caster type read-only, a dash for none", () => {
    renderTable({ progression: "full" });

    expect(cellAt(1, "1-й")).toBe("2");
    expect(cellAt(1, "2-й")).toBe("–");
    expect(cellAt(20, "9-й")).toBe("1");
  });

  it("pact magic has its slots and their level", () => {
    renderTable({ progression: "pact" });

    expect(cellAt(11, "Комірки")).toBe("3");
    expect(cellAt(11, "Рівень комірок")).toBe("5-й");
    expect(screen.queryByRole("columnheader", { name: "1-й" })).not.toBeInTheDocument();
  });

  it("puts the features in their level's row", () => {
    renderTable({
      progression: "none",
      cantrips: null,
      features: [
        { name: "Лють", level: 1 },
        { name: "Безрозсудна атака", level: 2 },
        { name: "Відчуття небезпеки", level: 2 },
      ],
    });

    expect(cellAt(2, "Вміння")).toBe("Безрозсудна атака, Відчуття небезпеки");
    expect(screen.queryByRole("columnheader", { name: "Замовляння" })).not.toBeInTheDocument();
  });

  it("cantrips known: a number for a level fills the later levels that had fewer; all zeros are []", async () => {
    const cantrips = renderTable({ progression: "full" });

    await userEvent.type(screen.getByLabelText("Замовляння на 1-му рівні"), "3");
    await userEvent.clear(screen.getByLabelText("Замовляння на 10-му рівні"));
    await userEvent.type(screen.getByLabelText("Замовляння на 10-му рівні"), "5");
    expect(cantrips()).toEqual([...Array(9).fill(3), ...Array(11).fill(5)]);

    for (const level of Array.from({ length: 20 }, (_, i) => i + 1)) {
      await userEvent.clear(screen.getByLabelText(`Замовляння на ${level}-му рівні`));
    }
    await userEvent.tab();
    expect(cantrips()).toEqual([]);
  });

  it("lowering a level lowers the later levels that had its old number, and leaves larger ones", async () => {
    const cantrips = renderTable({ progression: "full" });
    await userEvent.type(screen.getByLabelText("Замовляння на 1-му рівні"), "3");
    await userEvent.clear(screen.getByLabelText("Замовляння на 10-му рівні"));
    await userEvent.type(screen.getByLabelText("Замовляння на 10-му рівні"), "5");

    await userEvent.clear(screen.getByLabelText("Замовляння на 1-му рівні"));
    await userEvent.type(screen.getByLabelText("Замовляння на 1-му рівні"), "2");

    expect(cantrips()).toEqual([...Array(9).fill(2), ...Array(11).fill(5)]);
  });

  it("a cleared count stays empty while typing and is 0 only on leaving the field", async () => {
    const cantrips = renderTable({ progression: "full" });
    const first = screen.getByLabelText("Замовляння на 1-му рівні");
    await userEvent.type(first, "4");
    await userEvent.clear(screen.getByLabelText("Замовляння на 5-му рівні"));
    await userEvent.type(screen.getByLabelText("Замовляння на 5-му рівні"), "6");

    await userEvent.clear(first);
    expect(first).toHaveValue(null);
    expect(cantrips()).toEqual([...Array(4).fill(4), ...Array(16).fill(6)]);

    await userEvent.tab();
    expect(first).toHaveValue(0);
    expect(cantrips()).toEqual([...Array(4).fill(0), ...Array(16).fill(6)]);
  });

  it("setAtLevel raises later levels below the new number and lowers those that had the old one", () => {
    const start = [2, 2, 3, 3, ...Array(16).fill(4)];

    expect(setAtLevel(start, 2, 3)).toEqual([2, 3, 3, 3, ...Array(16).fill(4)]);
    expect(setAtLevel(start, 3, 1)).toEqual([2, 2, 1, 1, ...Array(16).fill(4)]);
    expect(setAtLevel(Array(20).fill(1), 1, 0)).toEqual([]);
  });

  it("is a focusable, named region that says it scrolls sideways when it has slot columns", () => {
    renderTable({ progression: "full" });

    const region = screen.getByRole("region", { name: "Таблиця класу за рівнями" });
    expect(region).toHaveAttribute("tabindex", "0");
    expect(screen.getByText("Гортайте вбік, щоб побачити комірки.")).toBeInTheDocument();
  });

  it("needs no scrolling hint without slot columns", () => {
    renderTable({ progression: "none", cantrips: null });

    expect(screen.queryByText("Гортайте вбік, щоб побачити комірки.")).not.toBeInTheDocument();
  });
});
