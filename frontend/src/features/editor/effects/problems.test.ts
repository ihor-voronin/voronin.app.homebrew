import { describe, expect, it } from "vitest";

import { inDraftPaths, shownInFeatures } from "./problems";

const DRAFT = {
  features: [
    { name: "Пізнє", level: 7, text_uk: "", uses: null, effects: { format: 1, grants: [], coverage: "full" } },
    { name: "Раннє", level: 3, text_uk: "", uses: null },
  ],
};

describe("problem paths", () => {
  it("moves a record feature's problem to the draft's feature it was built from (the record lists them by level)", () => {
    const problems = [
      { path: "data.homebrew.features.0.name", message: "Назва" },
      { path: "data.homebrew.features.1.effects.grants.0.value", message: "Значення", code: "effect_invalid" },
      { path: "features.0.effects.grants.0.level", message: "Рівень", code: "effect_invalid" },
      { path: "data.effects.grants.2.choose", message: "Вибір", code: "effect_invalid" },
      { path: "data.homebrew.features.9.name", message: "Немає такого" },
    ];
    expect(inDraftPaths(problems, DRAFT).map((problem) => problem.path)).toEqual([
      "features.1.name",
      "features.0.effects.grants.0.value",
      "features.0.effects.grants.0.level",
      "data.effects.grants.2.choose",
      "data.homebrew.features.9.name",
    ]);
  });

  it("shows a feature's effects problems where the feature has a block", () => {
    expect(shownInFeatures(DRAFT, "features.0.effects.grants.0.value")).toBe(true);
    expect(shownInFeatures(DRAFT, "features.0.effects")).toBe(true);
    expect(shownInFeatures(DRAFT, "features.1.effects.grants.0")).toBe(false);
    expect(shownInFeatures(DRAFT, "features.0.name")).toBe(false);
  });
});
