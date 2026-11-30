import { describe, expect, it } from "vitest";

import { readRepoJson } from "../../test/repo";
import { SIZES } from "../card/facts";
import { RULES, SIZE_OPTIONS } from "./rules";
import { SKILLS } from "./skills";

const contract = readRepoJson<{ rules: Record<string, unknown> }>("contract/mechanics-format.json");

describe("rules", () => {
  it("are the contract's rules", () => {
    for (const [key, value] of Object.entries(RULES)) {
      expect(contract.rules[key], key).toEqual(value);
    }
  });

  it("the skills are the contract's", () => {
    expect(SKILLS.map((skill) => skill.key)).toEqual(contract.rules.skills);
  });

  it("the sizes are named as on the card", () => {
    expect(SIZE_OPTIONS.map((size) => size.value)).toEqual(RULES.sizes);
    for (const size of SIZE_OPTIONS) expect(SIZES[size.value]).toBe(size.label);
  });
});
