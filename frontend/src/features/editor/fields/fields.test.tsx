import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { AbilityIncreasesField, BoolField, IntField, LowerField, normalizeLower, StrLowerField, TextField } from ".";

describe("fields", () => {
  it("normalizeLower gives what the contract wants: lowercase, sorted, no repeats, null when empty", () => {
    expect(normalizeLower(["Wizard", " sorcerer ", "wizard", ""])).toEqual(["sorcerer", "wizard"]);
    expect(normalizeLower([])).toBeNull();
  });

  it("LowerField adds a word on Enter and removes it with its button", async () => {
    const onChange = vi.fn();
    const { rerender } = render(<LowerField label="Класи" value={["wizard"]} onChange={onChange} />);

    await userEvent.type(screen.getByLabelText("Класи", { selector: "input" }), "Bard{Enter}");
    expect(onChange).toHaveBeenLastCalledWith(["bard", "wizard"]);

    rerender(<LowerField label="Класи" value={["wizard"]} onChange={onChange} />);
    await userEvent.click(screen.getByRole("button", { name: "Прибрати wizard" }));
    expect(onChange).toHaveBeenLastCalledWith(null);
  });

  it("LowerField with options toggles them", async () => {
    const onChange = vi.fn();
    render(
      <LowerField
        label="Навички"
        value={null}
        onChange={onChange}
        options={[
          { value: "stealth", label: "Непомітність" },
          { value: "insight", label: "Проникливість" },
        ]}
      />,
    );

    await userEvent.click(screen.getByRole("button", { name: "Непомітність" }));
    expect(onChange).toHaveBeenCalledWith(["stealth"]);
  });

  it("TextField saves blank as null; StrLowerField lowercases", async () => {
    const text = vi.fn();
    const lower = vi.fn();
    render(
      <>
        <TextField label="Дистанція" value="на дотик" onChange={text} />
        <StrLowerField label="Розмір" value={null} onChange={lower} />
      </>,
    );

    await userEvent.clear(screen.getByLabelText("Дистанція"));
    expect(text).toHaveBeenLastCalledWith(null);
    await userEvent.type(screen.getByLabelText("Розмір"), "M");
    expect(lower).toHaveBeenLastCalledWith("m");
  });

  it("IntField gives a whole number or null", async () => {
    const onChange = vi.fn();
    render(<IntField label="Рівень" value={2} onChange={onChange} />);

    await userEvent.clear(screen.getByLabelText("Рівень"));
    expect(onChange).toHaveBeenLastCalledWith(null);
  });

  it("BoolField is a checkbox", async () => {
    const onChange = vi.fn();
    render(<BoolField label="Ритуал" value={false} onChange={onChange} />);

    await userEvent.click(screen.getByRole("checkbox", { name: "Ритуал" }));
    expect(onChange).toHaveBeenCalledWith(true);
  });

  it("AbilityIncreasesField always gives all six keys in the contract's order", async () => {
    const onChange = vi.fn();
    render(<AbilityIncreasesField label="Бонуси характеристик" value={{ constitution: 2 }} onChange={onChange} />);

    await userEvent.type(screen.getByLabelText("Мудрість"), "1");

    expect(onChange).toHaveBeenLastCalledWith({
      strength: null,
      dexterity: null,
      constitution: 2,
      intelligence: null,
      wisdom: 1,
      charisma: null,
    });
    expect(Object.keys(onChange.mock.calls[0][0])).toEqual([
      "strength",
      "dexterity",
      "constitution",
      "intelligence",
      "wisdom",
      "charisma",
    ]);
  });
});
