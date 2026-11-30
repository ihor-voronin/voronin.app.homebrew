import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import type { SlotTables } from "../../api/client";
import { cellAt } from "../../test/levels";
import { readRepoJson } from "../../test/repo";
import { LevelTable, type LevelTableProps } from "./LevelTable";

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
    expect(cantrips()).toEqual([]);
  });
});
