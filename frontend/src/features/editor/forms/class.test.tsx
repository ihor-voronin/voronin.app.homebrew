import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { stubApi } from "../../../test/api";
import { renderForm } from "../../../test/form";
import { cellAt } from "../../../test/levels";
import { readRepoJson, sharedFixture } from "../../../test/repo";
import { emptyDraft } from "../draft";

const TABLES = readRepoJson("src/homebrew/authoring/domain/slot_tables.json");
const mech = (draft: Record<string, unknown>) => draft.mechanics as Record<string, unknown>;

beforeEach(() => {
  stubApi({
    "GET /api/v1/meta/slot-tables": { status: 200, body: TABLES },
    "GET /api/v1/mine": { status: 200, body: { entries: [] } },
  });
});

async function feature(index: number, name: string, level: number, text: string) {
  await userEvent.click(screen.getByRole("button", { name: "Додати вміння" }));
  const group = within(screen.getByRole("group", { name: `Вміння ${index}` }));
  await userEvent.clear(group.getByLabelText("Назва вміння"));
  await userEvent.type(group.getByLabelText("Назва вміння"), name);
  await userEvent.clear(group.getByLabelText("Рівень"));
  await userEvent.type(group.getByLabelText("Рівень"), String(level));
  await userEvent.type(group.getByLabelText("Опис"), text);
  return group;
}

describe("ClassForm", () => {
  it("Class form: caster type «1/2» shows level 2 slots 2", async () => {
    renderForm("class");

    await userEvent.selectOptions(screen.getByLabelText("Тип заклинача"), "1/2");

    await screen.findByRole("columnheader", { name: "1-й" });
    expect(cellAt(2, "1-й")).toBe("2");
    expect(cellAt(1, "1-й")).toBe("–");
    expect(screen.queryByRole("columnheader", { name: "6-й" })).not.toBeInTheDocument();
  });

  it("marks the hit die and the saving throws as required (R19)", () => {
    renderForm("class");

    expect(screen.getByLabelText("Кістка хітів")).toHaveAttribute("aria-required", "true");
    expect(screen.getByRole("group", { name: "Рятівні кидки" })).toHaveClass("app-required");
  });

  it("takes exactly two saving throws, in the contract's order", async () => {
    const form = renderForm("class");
    const saves = within(screen.getByRole("group", { name: "Рятівні кидки" }));

    await userEvent.click(saves.getByRole("button", { name: "Мудрість" }));
    await userEvent.click(saves.getByRole("button", { name: "Статура" }));

    expect(mech(form.last()).saving_throws).toEqual(["con", "wis"]);
    expect(saves.getByRole("button", { name: "Сила" })).toBeDisabled();
  });

  it("asks the spellcasting details only of a caster and clears them for a non-caster", async () => {
    const form = renderForm("class");
    expect(screen.queryByLabelText("Характеристика заклять")).not.toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText("Тип заклинача"), "full");
    await userEvent.selectOptions(screen.getByLabelText("Характеристика заклять"), "int");
    await userEvent.type(await screen.findByLabelText("Замовляння на 1-му рівні"), "3");
    expect(screen.getByLabelText("Відомі закляття на 1-му рівні")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("checkbox", { name: /^Готує закляття/ }));
    expect(screen.queryByLabelText("Відомі закляття на 1-му рівні")).not.toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText("Тип заклинача"), "none");
    expect(mech(form.last())).toMatchObject({
      caster_progression: "none",
      spellcasting_ability: null,
      prepares_spells: false,
      cantrips_known: [],
      spells_known: [],
    });
  });

  it("a pact caster has spells known even when it prepares", async () => {
    renderForm("class");

    await userEvent.selectOptions(screen.getByLabelText("Тип заклинача"), "pact");
    await userEvent.click(screen.getByRole("checkbox", { name: /^Готує закляття/ }));

    expect(await screen.findByLabelText("Відомі закляття на 1-му рівні")).toBeInTheDocument();
    expect(await screen.findByRole("columnheader", { name: "Комірки" })).toBeInTheDocument();
  });

  it("the whole form gives the draft the backend builds into a valid class record", async () => {
    const form = renderForm("class");

    await userEvent.type(screen.getByLabelText("Назва українською"), "Вартовий бурі");
    await userEvent.type(screen.getByLabelText(/Назва англійською/), "Storm Warden");
    await userEvent.type(screen.getByLabelText("Опис класу"), "Вартові бурі кличуть блискавку коротким словом.");
    await userEvent.selectOptions(screen.getByLabelText("Кістка хітів"), "10");
    const saves = within(screen.getByRole("group", { name: "Рятівні кидки" }));
    await userEvent.click(saves.getByRole("button", { name: "Статура" }));
    await userEvent.click(saves.getByRole("button", { name: "Мудрість" }));

    await userEvent.type(screen.getByLabelText("Скільки навичок обрати"), "2");
    const skills = within(screen.getByRole("group", { name: "Навички на вибір" }));
    for (const skill of ["Атлетика", "Природа", "Уважність", "Виживання"]) {
      await userEvent.click(skills.getByRole("button", { name: skill }));
    }
    const training = within(screen.getByRole("group", { name: "Володіння" }));
    for (const armor of ["Легкі", "Середні", "Щити"]) await userEvent.click(training.getByRole("button", { name: armor }));
    await userEvent.type(training.getByLabelText("Зброя"), "simple{Enter}martial{Enter}");

    await userEvent.selectOptions(screen.getByLabelText("Тип заклинача"), "1/2");
    await userEvent.selectOptions(screen.getByLabelText("Характеристика заклять"), "wis");
    await userEvent.click(screen.getByRole("checkbox", { name: /^Готує закляття/ }));
    await userEvent.type(await screen.findByLabelText("Замовляння на 2-му рівні"), "2");

    await userEvent.type(screen.getByLabelText("Назва підкласів"), "Клятва бурі");
    await userEvent.type(screen.getByLabelText("Рівень підкласу"), "3");

    const multiclass = within(screen.getByRole("group", { name: "Мультиклас" }));
    await userEvent.click(multiclass.getByRole("button", { name: "Додати вимогу" }));
    await userEvent.selectOptions(multiclass.getByLabelText("Характеристика 1"), "con");
    await userEvent.click(multiclass.getByRole("button", { name: "Додати вимогу" }));
    await userEvent.selectOptions(multiclass.getByLabelText("Характеристика 2"), "wis");
    for (const armor of ["Легкі", "Щити"]) await userEvent.click(multiclass.getByRole("button", { name: armor }));
    await userEvent.type(multiclass.getByLabelText("Зброя"), "martial{Enter}");

    await userEvent.click(screen.getByRole("button", { name: "Додати предмет" }));
    await userEvent.type(screen.getByLabelText("Предмет 1"), "explorer's pack");

    const breath = await feature(1, "Подих грози", 1, "Бонусною дією ви оточуєте себе вітром.");
    await userEvent.click(breath.getByRole("checkbox", { name: "Обмежена кількість використань" }));
    await userEvent.clear(breath.getByLabelText("Число використань"));
    await userEvent.type(breath.getByLabelText("Число використань"), "2");
    await userEvent.selectOptions(breath.getByLabelText("До відпочинку"), "short");
    await feature(2, "Удар блискавки", 2, "Витратьте комірку й завдайте 2к8 шкоди блискавкою.");

    expect(form.last()).toEqual(sharedFixture("tests/authoring/fixtures/class-from-editor.json", form.last()));
    expect(mech(form.last())).toMatchObject({
      hit_die: 10,
      saving_throws: ["con", "wis"],
      skill_choices: [{ count: 2, from: ["athletics", "nature", "perception", "survival"] }],
      caster_progression: "1/2",
      multiclass_requirements: [{ con: 13, wis: 13 }],
    });
    expect(cellAt(2, "Вміння")).toBe("Удар блискавки");
  }, 30_000);
});

describe("ClassForm: a long multiclass proficiency", () => {
  it("is named once, under its own word list", () => {
    const long = "довга зброя ".repeat(30).trim();
    const draft = emptyDraft("class");
    const mechanics = { ...(draft.mechanics as Record<string, unknown>), multiclass_gained: { armor: [], weapons: ["simple", long], tools: [] } };
    const message = "Пункт 2 («довга зброя довга зброя…»): не довше 300 символів: зараз 359, скоротіть на 59";
    renderForm("class", { ...draft, mechanics }, { "mechanics.multiclass_gained.weapons.1": message });

    expect(screen.getAllByText(message)).toHaveLength(1);
    const multiclass = within(screen.getByRole("group", { name: "Мультиклас" }));
    expect(multiclass.getByLabelText("Зброя", { selector: "input" })).toHaveAccessibleDescription(new RegExp(`^${message.slice(0, 8)}`));
  });
});

describe("ClassForm: a problem of multiclass_gained as a whole", () => {
  it("shows on the multiclass fieldset", () => {
    renderForm("class", emptyDraft("class"), { "mechanics.multiclass_gained.skills": "Зайве поле: формат dnd-sheet його не знає" });

    expect(within(screen.getByRole("group", { name: "Мультиклас" })).getByText("Зайве поле: формат dnd-sheet його не знає")).toBeInTheDocument();
  });
});
