import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { counterOf, description } from "../../../test/limits";
import { dataLimit, formatCount, fullness, lengthOf, MAX_NAME, MAX_SHORT, MAX_TEXT } from "../limits";
import { TOO_LONG } from "./Limit";
import { TextField } from "./TextField";

function Controlled({ initial = null, limit, maxLength }: { initial?: string | null; limit?: number; maxLength?: number }) {
  const [value, setValue] = useState<string | null>(initial);
  return <TextField label="Дистанція" hint="Наприклад: на дотик." value={value} onChange={setValue} limit={limit} maxLength={maxLength} />;
}

describe("limits", () => {
  it("mirror the server's", () => {
    expect([MAX_NAME, MAX_SHORT, MAX_TEXT]).toEqual([120, 300, 20_000]);
    expect(dataLimit("at_higher_levels")).toBe(MAX_TEXT);
    expect(dataLimit("casting_time")).toBe(MAX_SHORT);
  });

  it("count code points, as the server does", () => {
    expect(lengthOf("😀😀")).toBe(2);
    expect(lengthOf("е́")).toBe(2);
    expect(formatCount(20_000)).toBe("20 000");
    expect(formatCount(120)).toBe("120");
  });

  it("are near from 90 % and over past the limit", () => {
    expect([fullness(107, 120), fullness(108, 120), fullness(120, 120), fullness(121, 120)]).toEqual([
      "ok",
      "near",
      "near",
      "over",
    ]);
  });
});

describe("the counter of a limited field", () => {
  it("is there when the field is empty and says the limit in words", () => {
    render(<Controlled limit={300} />);
    const field = screen.getByLabelText("Дистанція");

    expect(counterOf(field).textContent).toContain("До 300 символів.");
    expect(counterOf(field).textContent).toContain("0 / 300");
    expect(description(field)).toContain("Наприклад: на дотик.");
    expect(counterOf(field).dataset.state).toBe("ok");
    expect(field).not.toHaveAttribute("aria-invalid");
  });

  it("counts as the author types, near the limit in the warning look", async () => {
    render(<Controlled initial={"я".repeat(268)} limit={300} />);
    const field = screen.getByLabelText("Дистанція");
    expect(counterOf(field).textContent).toContain("268 / 300");

    await userEvent.type(field, "ab");

    expect(counterOf(field).textContent).toContain("270 / 300");
    expect(counterOf(field).dataset.state).toBe("near");
  });

  it("over the limit says how many to cut, marks the field invalid and cuts nothing", async () => {
    render(<Controlled initial={"я".repeat(300)} limit={300} />);
    const field = screen.getByLabelText("Дистанція");

    await userEvent.type(field, "x".repeat(15));

    expect(field).toHaveValue("я".repeat(300) + "x".repeat(15));
    expect(field).not.toHaveAttribute("maxlength");
    expect(counterOf(field).textContent).toContain("315 / 300 — скоротіть на 15");
    expect(counterOf(field).dataset.state).toBe("over");
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(description(field)).toContain(TOO_LONG);
  });

  it("announces a change of state politely, not every keystroke", async () => {
    render(<Controlled initial={"я".repeat(100)} limit={120} />);
    const field = screen.getByLabelText("Дистанція");
    const live = () => counterOf(field).querySelector("[aria-live='polite']")!;
    expect(live().textContent).toBe("");

    await userEvent.type(field, "abc");
    expect(live().textContent).toBe("");
    await userEvent.type(field, "x".repeat(10));
    const near = live().textContent;
    await userEvent.type(field, "y");
    expect(near).not.toBe("");
    expect(live().textContent).toBe(near);
    await userEvent.type(field, "z".repeat(10));
    expect(live().textContent).not.toBe(near);
  });

  it("an emoji is one character", () => {
    render(<Controlled initial={"😀".repeat(120)} limit={120} />);

    expect(counterOf(screen.getByLabelText("Дистанція")).textContent).toContain("120 / 120");
  });

  it("shows the server's problem in place of its own", () => {
    render(<TextField label="Дистанція" value={"я".repeat(301)} onChange={() => {}} limit={300} error="Не довше 300 символів: зараз 301, скоротіть на 1" />);
    const field = screen.getByLabelText("Дистанція");

    expect(description(field)).toContain("Не довше 300 символів: зараз 301, скоротіть на 1");
    expect(description(field)).not.toContain(TOO_LONG);
  });

  it("an effect field keeps its maxlength and gets the counter for it", () => {
    render(<Controlled initial="Лють" maxLength={60} />);
    const field = screen.getByLabelText("Дистанція");

    expect(field).toHaveAttribute("maxlength", "60");
    expect(counterOf(field).textContent).toContain("4 / 60");
    expect(counterOf(field).textContent).toContain("До 60 символів.");
  });

  it("a select has no counter", () => {
    render(<TextField label="Школа" value={null} onChange={() => {}} limit={300} options={[{ value: "evocation", label: "Втілення" }]} />);

    expect(screen.getByLabelText("Школа").closest(".vo-field")!.querySelector(".app-counter")).toBeNull();
  });
});
