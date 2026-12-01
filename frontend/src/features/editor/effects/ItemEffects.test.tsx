import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { stubApi } from "../../../test/api";
import { renderForm } from "../../../test/form";
import { REFERENCE_KEYS } from "../../../test/referenceKeys";
import { emptyDraft } from "../draft";

beforeEach(() => {
  stubApi({
    "GET /api/v1/reference/keys": { status: 200, body: REFERENCE_KEYS },
    "GET /api/v1/reference/spells": { status: 200, body: [] },
  });
});

describe("the item form's effects", () => {
  it("base type, base from dnd's list and magic bonus; a plain item has neither key", async () => {
    const { last } = renderForm("item");
    expect(screen.queryByLabelText("Магічний бонус")).not.toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText("Базовий тип"), "armor");
    await screen.findByRole("option", { name: "Латна броня" });
    await userEvent.selectOptions(screen.getByLabelText("Базовий обладунок"), "plate");
    await userEvent.selectOptions(screen.getByLabelText("Магічний бонус"), "2");
    expect(last().data).toMatchObject({ item_base: { kind: "armor", key: "plate" }, magic_bonus: 2 });

    await userEvent.selectOptions(screen.getByLabelText("Базовий тип"), "shield");
    expect(last().data).toMatchObject({ item_base: { kind: "shield", key: "shield" }, magic_bonus: 2 });

    await userEvent.selectOptions(screen.getByLabelText("Базовий тип"), "ammunition");
    expect(screen.queryByLabelText("Магічний бонус")).not.toBeInTheDocument();
    expect(last().data).not.toHaveProperty("magic_bonus");

    await userEvent.selectOptions(screen.getByLabelText("Базовий тип"), "");
    expect(last().data).not.toHaveProperty("item_base");
  });

  it("puts the effects in data.effects with the item's name as the source, attuned when it needs attunement", async () => {
    const { last } = renderForm("item", { ...emptyDraft("item"), name_uk: "Плащ захисту" });

    await userEvent.click(screen.getByRole("checkbox", { name: "Потрібне налаштування" }));
    expect(screen.getByLabelText("Діє, коли")).toHaveValue("attuned");
    await userEvent.click(screen.getByRole("button", { name: "+ Додати ефект" }));
    await userEvent.click(within(screen.getByRole("list", { name: "Який ефект додати" })).getByRole("button", { name: "Клас захисту" }));

    expect(last().data).toMatchObject({ effects: { format: 1, grants: [{ id: "armor-class-1", type: "armor_class" }], coverage: "full" } });
    expect(screen.getByText("КЗ +1 — від предмета «Плащ захисту»")).toBeInTheDocument();
    expect(screen.getByText("Діє, коли налаштовано.")).toBeInTheDocument();
  });

  it("shows the problems of the base and the magic bonus", () => {
    renderForm(
      "item",
      { ...emptyDraft("item"), data: { ...emptyDraft("item").data as object, magic_bonus: 1 } },
      { "data.magic_bonus": "Магічний бонус дають обладунку, щиту чи зброї: оберіть базовий предмет" },
    );
    expect(screen.getByText(/оберіть базовий предмет/)).toBeInTheDocument();
  });
});

describe("the feat form's effects", () => {
  it("names the feat as the source", async () => {
    renderForm("feat", { ...emptyDraft("feat"), name_uk: "Пильність" });
    expect(screen.queryByLabelText("Діє, коли")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "+ Додати ефект" }));
    await userEvent.click(within(screen.getByRole("list", { name: "Який ефект додати" })).getByRole("button", { name: "Бонуси" }));
    expect(screen.getByText("(не обрано) +1 — від риси «Пильність»")).toBeInTheDocument();
  });
});
