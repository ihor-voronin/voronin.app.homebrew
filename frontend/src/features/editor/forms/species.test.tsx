import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { stubApi } from "../../../test/api";
import { mine } from "../../../test/fixtures";
import { renderForm } from "../../../test/form";
import { sharedFixture } from "../../../test/repo";

const PARENT = "hb-parentaaaa";
const PARENT_VERSION = {
  compendium: {
    category: "species",
    name_uk: "Інеєрод",
    data: {
      ability_increases: { strength: null, dexterity: null, constitution: 2, intelligence: null, wisdom: 1, charisma: null },
      size: "medium",
      speed: 30,
      subrace_of: null,
    },
  },
  mechanics: {
    name_en: "Frostborn",
    source_id: "homebrew",
    edition: "classic",
    srd: false,
    basic_rules: false,
    subrace_of: null,
    size: ["medium"],
    speed: 30,
    ability_fixed: { con: 2, wis: 1 },
    ability_choice: null,
    skill_proficiencies: ["survival"],
    skill_any: 0,
    weapon_proficiencies: [],
    tool_proficiencies: [],
    languages: ["common"],
    languages_any_standard: 1,
    darkvision: 60,
    resistances: ["cold"],
    shared_cantrips: [],
    cantrip_choice: null,
    granted_spells: [],
  },
};
const data = (draft: Record<string, unknown>) => draft.data as Record<string, unknown>;
const mech = (draft: Record<string, unknown>) => draft.mechanics as Record<string, unknown>;

beforeEach(() => {
  stubApi({
    "GET /api/v1/mine": {
      status: 200,
      body: {
        entries: [
          mine({ id: PARENT, category: "species", name_uk: "Інеєрод", latest_version: 2 }),
          mine({ id: "hb-draftonlya", category: "species", name_uk: "Чернетка", latest_version: 0, state: "unpublished" }),
          mine({ id: "hb-aspellaaaa", category: "spell", name_uk: "Закляття" }),
        ],
      },
    },
    [`GET /api/v1/entries/${PARENT}/versions/2`]: { status: 200, body: PARENT_VERSION },
  });
});

describe("SpeciesForm", () => {
  it("Species form refuses speed 130 with the contract message", async () => {
    const form = renderForm("species");

    await userEvent.type(screen.getByLabelText("Швидкість"), "130");

    expect(screen.getByText("Швидкість має бути від 0 до 120")).toBeInTheDocument();
    expect(data(form.last()).speed).toBe(13);
    expect(mech(form.last()).speed).toBe(13);
  });

  it("writes size and speed to data and mechanics from one field each (P3.3)", async () => {
    const form = renderForm("species");

    await userEvent.selectOptions(screen.getByLabelText("Розмір"), "small");
    await userEvent.type(screen.getByLabelText("Швидкість"), "25");

    expect(data(form.last())).toMatchObject({ size: "small", speed: 25 });
    expect(mech(form.last())).toMatchObject({ size: ["small"], speed: 25 });
  });

  it("marks size and speed as required (R19)", () => {
    renderForm("species");

    expect(screen.getByLabelText("Розмір")).toHaveAttribute("aria-required", "true");
    expect(screen.getByLabelText("Швидкість")).toHaveAttribute("aria-required", "true");
  });

  it("takes the fields of the author's own parent species into a subspecies (P3.2)", async () => {
    const form = renderForm("species");

    expect(screen.queryByRole("button", { name: "Взяти поля з основного виду" })).not.toBeInTheDocument();
    await screen.findByRole("option", { name: "Інеєрод", hidden: true });
    await userEvent.type(screen.getByLabelText("Основний вид"), `homebrew/species/${PARENT}`);
    expect(screen.getByText("Ваш вид «Інеєрод».")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Взяти поля з основного виду" }));

    expect(await screen.findByText(/Поля взято з «Інеєрод»/)).toBeInTheDocument();
    const { name_en: _n, source_id: _s, edition: _e, srd: _r, basic_rules: _b, ...fields } = PARENT_VERSION.mechanics;
    expect(mech(form.last())).toEqual({ ...fields, subrace_of: `homebrew/species/${PARENT}` });
    expect(data(form.last())).toEqual({ ...PARENT_VERSION.compendium.data, subrace_of: `homebrew/species/${PARENT}` });
    expect(screen.getByLabelText("Темнозір")).toHaveValue(60);
  });

  it("offers only the author's published species as parents", async () => {
    renderForm("species");

    await screen.findByRole("option", { name: "Інеєрод", hidden: true });
    expect(screen.queryByRole("option", { name: "Чернетка", hidden: true })).not.toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Закляття", hidden: true })).not.toBeInTheDocument();
  });

  it("the whole form gives the draft the backend builds into a valid species record", async () => {
    const form = renderForm("species");

    await userEvent.type(screen.getByLabelText("Назва українською"), "Попелорід");
    await userEvent.type(screen.getByLabelText(/Назва англійською/), "Ashborn");
    await userEvent.type(screen.getByLabelText("Опис виду"), "Попелороди народжуються біля згаслих вулканів.");
    await userEvent.selectOptions(screen.getByLabelText("Розмір"), "medium");
    await userEvent.type(screen.getByLabelText("Швидкість"), "30");
    await userEvent.type(screen.getByLabelText("Статура"), "2");
    await userEvent.click(screen.getByRole("checkbox", { name: /^Ще бонус на вибір/ }));
    const choice = within(screen.getByRole("group", { name: "Бонус на вибір" }));
    await userEvent.click(choice.getByRole("button", { name: "Сила" }));
    await userEvent.click(choice.getByRole("button", { name: "Спритність" }));
    await userEvent.clear(screen.getByLabelText("Темнозір"));
    await userEvent.type(screen.getByLabelText("Темнозір"), "60");
    await userEvent.type(screen.getByLabelText("Опори"), "fire{Enter}");
    await userEvent.type(screen.getByLabelText("Мови"), "common{Enter}ignan{Enter}");
    await userEvent.click(screen.getByRole("button", { name: "Виживання" }));
    await userEvent.type(screen.getByLabelText("Зброя"), "light hammer{Enter}");
    await userEvent.click(screen.getByRole("button", { name: "Додати вміння" }));
    await userEvent.clear(screen.getByLabelText("Назва вміння"));
    await userEvent.type(screen.getByLabelText("Назва вміння"), "Подих попелу");
    await userEvent.type(screen.getByLabelText("Опис"), "Дією ви видихаєте хмару попелу.");
    await userEvent.click(screen.getByRole("checkbox", { name: "Обмежена кількість використань" }));
    await userEvent.selectOptions(screen.getByLabelText("До відпочинку"), "short");

    expect(form.last()).toEqual(sharedFixture("tests/authoring/fixtures/species-from-editor.json", form.last()));
    expect(mech(form.last())).toMatchObject({
      size: ["medium"],
      speed: 30,
      ability_fixed: { con: 2 },
      ability_choice: { count: 1, amount: 1, from: ["str", "dex"] },
      darkvision: 60,
      resistances: ["fire"],
      languages: ["common", "ignan"],
    });
    expect(data(form.last()).ability_increases).toMatchObject({ constitution: 2, strength: null });
  }, 30_000);
});
