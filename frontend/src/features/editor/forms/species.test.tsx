import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { stubApi } from "../../../test/api";
import { mine } from "../../../test/fixtures";
import { renderForm } from "../../../test/form";
import { REFERENCE_KEYS } from "../../../test/referenceKeys";
import { emptyDraft } from "../draft";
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
/** dnd's halfling as `GET /reference/species` gives it. */
const HALFLING = {
  key: "halfling",
  name_uk: "Напіврослик",
  name_en: "Halfling",
  subrace_of: null,
  size: ["small"],
  speed: 25,
  ability_fixed: { dex: 2 },
  ability_choice: null,
  skill_proficiencies: [],
  skill_any: 0,
  weapon_proficiencies: [],
  tool_proficiencies: [],
  tools_any: 0,
  languages: ["common", "halfling"],
  languages_any_standard: 0,
  darkvision: 0,
  resistances: [],
  shared_cantrips: [],
  cantrip_choice: null,
  granted_spells: [],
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
    [`GET /api/v1/entries/${PARENT}`]: { status: 200, body: { id: PARENT, category: "species", latest_version: 2 } },
    [`GET /api/v1/entries/${PARENT}/versions/2`]: { status: 200, body: PARENT_VERSION },
    "GET /api/v1/reference/species": { status: 200, body: [HALFLING] },
    "GET /api/v1/reference/keys": { status: 200, body: REFERENCE_KEYS },
    "GET /api/v1/reference/spells": { status: 200, body: [] },
  });
});

describe("SpeciesForm", () => {
  it("puts the effects of traits written as text in data.effects, from the species (dnd 42ce73b)", async () => {
    const form = renderForm("species", { ...emptyDraft("species"), name_uk: "Ерина" });

    await userEvent.click(screen.getByRole("button", { name: "+ Додати ефект" }));
    await userEvent.click(within(screen.getByRole("list", { name: "Який ефект додати" })).getByRole("button", { name: "Клас захисту" }));

    expect(data(form.last()).effects).toMatchObject({
      format: 1,
      grants: [{ id: expect.stringMatching(/^armor-class-[a-z0-9]{4}$/), type: "armor_class" }],
      coverage: "full",
    });
    expect(screen.getByText("КЗ +1 — від виду «Ерина»")).toBeInTheDocument();
    expect(form.last().features).toEqual([]);
  });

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

  it("a subspecies of a homebrew species shows the parent's numbers read-only and copies none into the draft", async () => {
    const form = renderForm("species");

    expect(screen.queryByRole("region", { name: /від батьківського виду/ })).not.toBeInTheDocument();
    await screen.findByRole("option", { name: "Інеєрод (ваш вид)", hidden: true });
    await userEvent.type(screen.getByLabelText("Основний вид"), `homebrew/species/${PARENT}`);
    expect(screen.getByText("Ваш вид «Інеєрод».")).toBeInTheDocument();

    const parent = within(await screen.findByRole("region", { name: "від батьківського виду Інеєрод" }));
    expect(parent.getByText("Статура +2, Мудрість +1")).toBeInTheDocument();
    expect(parent.getByText("60 футів")).toBeInTheDocument();
    expect(parent.getByText("cold")).toBeInTheDocument();
    expect(parent.getByText("common; ще 1 на вибір")).toBeInTheDocument();
    expect(parent.getByText("Виживання")).toBeInTheDocument();
    // The draft keeps the subspecies' own numbers only: the builder merges the parent's.
    const { subrace_of: _m, ...ownMechanics } = mech(form.last());
    const { subrace_of: _d, ...ownData } = data(form.last());
    const empty = emptyDraft("species");
    const { subrace_of: _em, ...emptyMechanics } = empty.mechanics as Record<string, unknown>;
    const { subrace_of: _ed, ...emptyData } = empty.data as Record<string, unknown>;
    expect(ownMechanics).toEqual(emptyMechanics);
    expect(ownData).toEqual(emptyData);
    expect(mech(form.last()).subrace_of).toBe(`homebrew/species/${PARENT}`);
    expect(screen.getByLabelText("Темнозір")).toHaveValue(0);
  });

  it("a subspecies of dnd's species shows dnd's numbers, and its size and speed are its own or the parent's", async () => {
    renderForm("species");

    expect(await screen.findByRole("option", { name: "Напіврослик", hidden: true })).toHaveAttribute("value", "halfling");
    expect(screen.getByLabelText("Розмір")).toHaveAttribute("aria-required", "true");
    await userEvent.type(screen.getByLabelText("Основний вид"), "halfling");

    expect(screen.getByText("Книжковий вид «Напіврослик».")).toBeInTheDocument();
    const parent = within(await screen.findByRole("region", { name: "від батьківського виду Напіврослик" }));
    expect(parent.getByText("Малий")).toBeInTheDocument();
    expect(parent.getByText("25 футів")).toBeInTheDocument();
    expect(parent.getByText("Спритність +2")).toBeInTheDocument();
    expect(screen.getByLabelText("Розмір")).not.toHaveAttribute("aria-required");
    expect(screen.getByLabelText("Швидкість")).not.toHaveAttribute("aria-required");
    expect(screen.getByLabelText("Швидкість")).toHaveAccessibleDescription(/як у батьківського виду \(25 футів\)/);
  });

  it("shows the publish's problem of the parent (data.subrace_of) on the parent field", () => {
    const draft = { ...emptyDraft("species"), data: { ...(emptyDraft("species").data as object), subrace_of: "homebrew/species/hb-goneaaaaaa" } };
    renderForm("species", draft, { "data.subrace_of": "Батьківський вид недоступний" });

    const field = screen.getByLabelText("Основний вид");
    expect(field).toHaveAccessibleDescription(/Батьківський вид недоступний/);
    expect(field).toHaveAttribute("aria-invalid", "true");
  });

  it("says a homebrew parent it cannot load is unavailable", async () => {
    renderForm("species");

    await userEvent.type(screen.getByLabelText("Основний вид"), "homebrew/species/hb-goneaaaaaa");

    expect(await screen.findByText(/Батьківський вид недоступний/)).toBeInTheDocument();
  });

  it("the subspecies form gives the draft the backend merges with dnd's halfling into a valid record", async () => {
    const form = renderForm("species");

    await userEvent.type(screen.getByLabelText("Назва українською"), "Болотяний напіврослик");
    await userEvent.type(screen.getByLabelText("Опис виду"), "Болотяні напіврослики живуть у плавнях.");
    await screen.findByRole("option", { name: "Напіврослик", hidden: true });
    await userEvent.type(screen.getByLabelText("Основний вид"), "halfling");
    await userEvent.type(screen.getByLabelText("Статура"), "1");
    await userEvent.type(screen.getByLabelText("Мови"), "primordial{Enter}");
    await userEvent.click(screen.getByRole("button", { name: "Додати вміння" }));
    await userEvent.clear(screen.getByLabelText("Назва вміння"));
    await userEvent.type(screen.getByLabelText("Назва вміння"), "Дихання під водою");
    await userEvent.type(screen.getByLabelText("Опис"), "Ви можете затримати подих на годину.");

    expect(form.last()).toEqual(sharedFixture("tests/authoring/fixtures/subspecies-from-editor.json", form.last()));
    expect(data(form.last())).toMatchObject({ subrace_of: "halfling", size: null, speed: null });
    expect(mech(form.last())).toMatchObject({ subrace_of: "halfling", size: [], speed: null, ability_fixed: { con: 1 }, languages: ["primordial"] });
  }, 30_000);

  it("offers the author's published species and dnd's species as parents", async () => {
    renderForm("species");

    await screen.findByRole("option", { name: "Інеєрод (ваш вид)", hidden: true });
    expect(screen.queryByRole("option", { name: /Чернетка/, hidden: true })).not.toBeInTheDocument();
    expect(screen.queryByRole("option", { name: /Закляття/, hidden: true })).not.toBeInTheDocument();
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
    await userEvent.type(screen.getByLabelText("Мови"), "common{Enter}primordial{Enter}");
    await userEvent.click(screen.getByRole("button", { name: "Додати свою мову" }));
    const own = within(screen.getByRole("group", { name: "Своя мова 1" }));
    await userEvent.type(own.getByLabelText("Назва українською"), "мова попелу");
    await userEvent.type(own.getByLabelText("Назва англійською"), "Ashspeech");
    await userEvent.click(screen.getByRole("button", { name: "Додати мови на вибір" }));
    await userEvent.type(within(screen.getByRole("group", { name: "Мови на вибір 1" })).getByLabelText("Підказка"), "мова вулкана");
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
      languages: ["common", "primordial"],
      languages_custom: [{ name_uk: "мова попелу", name_en: "Ashspeech" }],
      languages_custom_any: [{ count: 1, text_uk: "мова вулкана" }],
    });
    expect(data(form.last()).ability_increases).toMatchObject({ constitution: 2, strength: null });
  }, 30_000);
});
