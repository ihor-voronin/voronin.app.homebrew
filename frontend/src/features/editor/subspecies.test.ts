import { describe, expect, it } from "vitest";

import { parentEntryId, parentLines } from "./subspecies";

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
};

describe("subspecies", () => {
  it("parentEntryId reads the entry id of a homebrew species reference", () => {
    expect(parentEntryId("homebrew/species/hb-abcdefgh23")).toBe("hb-abcdefgh23");
    expect(parentEntryId("dwarf")).toBeNull();
    expect(parentEntryId(null)).toBeNull();
  });

  it("parentLines says the parent's numbers in Ukrainian, leaving out empty lists", () => {
    expect(parentLines(HALFLING)).toEqual([
      { label: "Розмір", value: "Малий" },
      { label: "Швидкість", value: "25 футів" },
      { label: "Бонуси характеристик", value: "Спритність +2" },
      { label: "Темнозір", value: "немає" },
      { label: "Мови", value: "common, halfling" },
    ]);
  });

  it("parentLines says a bonus to choose, the counts to choose and skills by their names", () => {
    const lines = parentLines({
      size: ["medium", "small"],
      speed: 30,
      ability_fixed: { cha: 2 },
      ability_choice: { count: 2, amount: 1, from: ["str", "dex"] },
      darkvision: 60,
      resistances: ["fire"],
      languages: ["common"],
      languages_any_standard: 1,
      skill_proficiencies: ["perception"],
      skill_any: 2,
      tool_proficiencies: [],
      tools_any: 1,
    });

    expect(lines).toEqual([
      { label: "Розмір", value: "Середній або Малий" },
      { label: "Швидкість", value: "30 футів" },
      { label: "Бонуси характеристик", value: "Харизма +2" },
      { label: "Бонус на вибір", value: "+1 до характеристик на вибір: 2 (з: Сила, Спритність)" },
      { label: "Темнозір", value: "60 футів" },
      { label: "Опори", value: "fire" },
      { label: "Мови", value: "common; ще 1 на вибір" },
      { label: "Навички", value: "Уважність; ще 2 на вибір" },
      { label: "Інструменти", value: "ще 1 на вибір" },
    ]);
  });

  it("parentLines lists the parent's own languages by their Ukrainian names and its hinted picks", () => {
    const lines = parentLines({
      languages: ["common"],
      languages_any_standard: 1,
      languages_custom: [{ name_en: "Machine Speech", name_uk: "машинна мова" }],
      languages_custom_any: [{ count: 2, text_uk: "мертві мови" }],
    });

    expect(lines).toContainEqual({ label: "Мови", value: "common, машинна мова; ще 1 на вибір; ще 2 на вибір (мертві мови)" });
  });
});
