import { describe, expect, it } from "vitest";

import { emptyDraft } from "./draft";
import { inheritFromParent, parentEntryId } from "./subspecies";

const PARENT = {
  compendium: {
    data: {
      ability_increases: { strength: null, dexterity: 2, constitution: null, intelligence: null, wisdom: null, charisma: null },
      size: "medium",
      speed: 30,
      subrace_of: null,
    },
  },
  mechanics: {
    name_en: "Elfish",
    source_id: "homebrew",
    edition: "classic",
    srd: false,
    basic_rules: false,
    subrace_of: null,
    size: ["medium"],
    speed: 30,
    ability_fixed: { dex: 2 },
    darkvision: 60,
    languages: ["common", "elvish"],
  },
};

describe("subspecies", () => {
  it("parentEntryId reads the entry id of an own species reference", () => {
    expect(parentEntryId("homebrew/species/hb-abcdefgh23")).toBe("hb-abcdefgh23");
    expect(parentEntryId("dwarf")).toBeNull();
    expect(parentEntryId(null)).toBeNull();
  });

  it("takes the parent's mechanics (over the draft's defaults) and data, keeps the subspecies' own name, text, features and parent", () => {
    const draft = {
      ...emptyDraft("species", "Лісовий"),
      text_uk: "Свій текст.",
      features: [{ name: "Маска дикої природи", level: 1, text_uk: "", uses: null }],
      data: { ...(emptyDraft("species").data as object), subrace_of: "homebrew/species/hb-abcdefgh23" },
    };

    const next = inheritFromParent(draft, PARENT);

    expect(next.name_uk).toBe("Лісовий");
    expect(next.text_uk).toBe("Свій текст.");
    expect(next.features).toEqual(draft.features);
    expect(next.mechanics).toMatchObject({
      subrace_of: "homebrew/species/hb-abcdefgh23",
      size: ["medium"],
      speed: 30,
      ability_fixed: { dex: 2 },
      darkvision: 60,
      languages: ["common", "elvish"],
      resistances: [],
    });
    expect(next.mechanics).not.toHaveProperty("name_en");
    expect(next.mechanics).not.toHaveProperty("source_id");
    expect(next.data).toEqual({ ...PARENT.compendium.data, subrace_of: "homebrew/species/hb-abcdefgh23" });
  });
});
