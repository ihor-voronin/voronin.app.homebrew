import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { stubApi } from "../../../test/api";
import { mine } from "../../../test/fixtures";
import { renderForm } from "../../../test/form";
import { sharedFixture } from "../../../test/repo";

const CLASS = "hb-stormwarda";
const data = (draft: Record<string, unknown>) => draft.data as Record<string, unknown>;

beforeEach(() => {
  stubApi({
    "GET /api/v1/mine": {
      status: 200,
      body: { entries: [mine({ id: CLASS, category: "class", name_uk: "Вартовий бурі" })] },
    },
  });
});

describe("SubclassForm", () => {
  it("marks the class and the level as required (R19)", () => {
    renderForm("subclass");

    expect(screen.getByLabelText("Клас")).toHaveAttribute("aria-required", "true");
    expect(screen.getByLabelText("Рівень")).toHaveAttribute("aria-required", "true");
  });

  it("offers the book classes and the author's own classes and names the chosen one", async () => {
    const form = renderForm("subclass");

    expect(await screen.findByRole("option", { name: "Вартовий бурі (ваш клас)", hidden: true })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Воїн", hidden: true })).toHaveAttribute("value", "fighter");

    await userEvent.type(screen.getByLabelText("Клас"), "Fighter");
    expect(data(form.last()).class).toBe("fighter");
    expect(screen.getByText("Книжковий клас «Воїн».")).toBeInTheDocument();

    await userEvent.clear(screen.getByLabelText("Клас"));
    expect(data(form.last()).class).toBeNull();
    await userEvent.type(screen.getByLabelText("Клас"), `homebrew/class/${CLASS}`);
    expect(screen.getByText("Ваш клас «Вартовий бурі».")).toBeInTheDocument();
  });

  it("refuses a level above 20 with the contract's words", async () => {
    renderForm("subclass");

    await userEvent.type(screen.getByLabelText("Рівень"), "21");

    expect(screen.getByText("Рівень підкласу має бути від 1 до 20")).toBeInTheDocument();
  });

  it("the whole form gives the draft the backend builds into a valid subclass record", async () => {
    const form = renderForm("subclass");

    await userEvent.type(screen.getByLabelText("Назва українською"), "Майстер щита");
    await userEvent.type(screen.getByLabelText("Опис підкласу"), "Майстри щита бачать у щиті зброю.");
    await userEvent.type(screen.getByLabelText("Клас"), "fighter");
    await userEvent.type(screen.getByLabelText("Рівень"), "3");
    await userEvent.click(screen.getByRole("button", { name: "Додати вміння" }));
    await userEvent.clear(screen.getByLabelText("Назва вміння"));
    await userEvent.type(screen.getByLabelText("Назва вміння"), "Стіна щитів");
    await userEvent.type(screen.getByLabelText("Опис"), "Реакцією ви даєте союзнику +2 до КЗ.");

    expect(form.last()).toEqual(sharedFixture("tests/authoring/fixtures/subclass-from-editor.json", form.last()));
    expect(form.last().features).toEqual([
      { name: "Стіна щитів", level: 3, text_uk: "Реакцією ви даєте союзнику +2 до КЗ.", uses: null },
    ]);
  }, 30_000);
});
