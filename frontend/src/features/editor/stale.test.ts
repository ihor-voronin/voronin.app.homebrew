import { describe, expect, it } from "vitest";

import type { Draft } from "../../api/client";
import { standing } from "./stale";

const draft = (groups: unknown[], features: unknown[] = []): Draft => ({
  name_uk: "Перевізник",
  name_en: null,
  text_uk: "",
  data: {},
  mechanics: { starting_equipment: groups },
  features,
});
const A = { a: [{ item: "chain mail" }], b: [{ item: "leather armor" }] };
const B = { a: [{ item: "lute" }], b: [{ item: "drum" }] };
const C = { a: [{ item: "Rope" }], b: [{ item: "torch" }] };

describe("standing", () => {
  it("drops a problem of any kind once the list it is in has lost or gained an item before it", () => {
    const problem = { path: "mechanics.starting_equipment.2.a.0.item", message: "Назва предмета — як у довіднику dnd" };
    const refused = draft([A, B, C]);

    // Group 1 taken out: index 2 is now nothing; the problem was C's, and C moved to 1.
    expect(standing([problem], refused, draft([A, C]))).toEqual([]);
    // Unchanged list: it stays.
    expect(standing([problem], refused, draft([A, B, C]))).toEqual([problem]);
  });

  it("keeps a problem when the list only grew after it (its item is where it was)", () => {
    const problem = { path: "features.0.effects.grants.0.target", message: "Немає обовʼязкового поля", code: "effect_invalid" };
    const feature = { name: "Лють", level: 1, text_uk: "", uses: null };
    const refused = draft([], [feature]);

    expect(standing([problem], refused, draft([], [feature, { ...feature, name: "Друге" }]))).toEqual([problem]);
  });

  it("keeps a problem when the list grew after its item and then the item itself was edited", () => {
    const problem = { path: "features.0.effects.grants.0.target", message: "Немає обовʼязкового поля", code: "effect_invalid" };
    const feature = { name: "Лють", level: 1, text_uk: "", uses: null };
    const refused = draft([], [feature]);

    const grown = draft([], [{ ...feature, name: "Шал" }, { ...feature, name: "Друге" }]);
    expect(standing([problem], refused, grown)).toEqual([problem]);
  });

  it("drops a problem whose item is gone from the end of its list", () => {
    const problem = { path: "mechanics.starting_equipment.1.a.0.item", message: "Назва предмета — як у довіднику dnd" };

    expect(standing([problem], draft([A, B]), draft([A]))).toEqual([]);
  });

  it("keeps a problem whose own item was edited but not moved, as before (only a length problem goes then)", () => {
    const problem = { path: "mechanics.starting_equipment.0.a.0.item", message: "Назва предмета — як у довіднику dnd" };

    expect(standing([problem], draft([A]), draft([{ ...A, b: [] }]))).toEqual([problem]);
  });
});
