import { describe, expect, it } from "vitest";

import { givesOf } from "./gives";

const SENSE = { id: "dv", type: "sense", sense: "darkvision", range: 60 };
const block = (coverage = "full") => ({ format: 1, grants: [SENSE], coverage });
const feature = (text: string, effects?: object) => ({ name: "Уміння", level: 3, text, ...(effects ? { effects } : {}) });
const subclass = (...features: object[]) => ({ category: "subclass", name_uk: "Дозор", data: { homebrew: { format: 2, features } } });

describe("givesOf: the badge of a class, subclass or species (owner's ruling)", () => {
  it("is «full» only when every feature with text has a full block", () => {
    expect(givesOf(subclass(feature("Темний зір.", block()), feature("  ")), null)?.coverage).toBe("full");
    expect(givesOf(subclass(feature("Темний зір.", block()), feature("Лише текст.")), null)?.coverage).toBe("partial");
    expect(givesOf(subclass(feature("Темний зір.", block("partial"))), null)?.coverage).toBe("partial");
  });

  it("no block anywhere is text only: no section", () => {
    expect(givesOf(subclass(feature("Лише текст.")), null)).toBeNull();
  });

  it("an item is unchanged: its own block says it", () => {
    const item = { category: "item", name_uk: "Окуляри", data: { effects: block() } };
    expect(givesOf(item, null)?.coverage).toBe("full");
  });
});
