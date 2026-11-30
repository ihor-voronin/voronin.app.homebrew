import { screen, within } from "@testing-library/react";

/** The text of the LevelTable's cell at a class level under a column (an input's value for an editable one). */
export function cellAt(level: number, column: string): string {
  const table = screen.getByRole("table", { name: /за рівнями/ });
  const headers = within(table)
    .getAllByRole("columnheader")
    .map((header) => header.textContent);
  const row = within(table).getByRole("rowheader", { name: String(level) }).closest("tr")!;
  const cell = row.children[headers.indexOf(column)];
  const input = cell.querySelector("input");
  return input ? input.value : (cell.textContent ?? "");
}
