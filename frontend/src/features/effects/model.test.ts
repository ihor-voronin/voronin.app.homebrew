import { describe, expect, it } from "vitest";

import { effectsOf, ID_PATTERN, isBlank, newGrant, nextId, notePlaceOf, parseDice, patchGrant } from "./model";

describe("effects model", () => {
  it("makes ids from the type and a random suffix that no grant of the record has, in the contract's pattern", () => {
    expect(nextId("armor_class", [])).toMatch(/^armor-class-[a-z0-9]{4}$/);
    // the first draws give a taken id: the next one is used
    const draws = [0, 0, 0, 0, 0.5, 0.5, 0.5, 0.5];
    const random = () => draws.shift() ?? 0.9;
    expect(nextId("ability", ["ability-aaaa"], random)).toBe("ability-ssss");
    expect(ID_PATTERN.test(nextId("spell_list", []))).toBe(true);
  });

  it("puts a grant's keys in the contract's order, choose last, and takes out what is set to undefined", () => {
    const grant = patchGrant(newGrant("ability", "asi"), { choose: { count: 1, from: ["str"] }, level: 4 });
    expect(Object.keys(grant)).toEqual(["id", "type", "level", "mode", "value", "choose"]);
    expect(patchGrant(grant, { level: undefined, ability: "dex", choose: undefined })).toEqual({
      id: "asi",
      type: "ability",
      ability: "dex",
      mode: "bonus",
      value: 1,
    });
    expect(patchGrant(newGrant("action", "a"), { damage: { dice: "1d6", add: undefined } }).damage).toEqual({ dice: "1d6" });
  });

  it("reads a block whatever the draft holds", () => {
    expect(effectsOf(null)).toBeNull();
    expect(effectsOf({ format: 1, grants: [{ id: "a", type: "note" }, 3], coverage: "full" })?.grants).toEqual([{ id: "a", type: "note" }]);
    expect(isBlank({ format: 1, grants: [], coverage: "full" })).toBe(true);
    expect(isBlank({ format: 1, grants: [], coverage: "full", charges: { max: 1, recharge: { on: "never" } } })).toBe(false);
    expect(isBlank({ format: 1, active: "carried", grants: [], coverage: "full" })).toBe(true); // a condition alone applies nothing
  });

  it("puts a conditional bonus's note where its target is, or its first pick's (dnd e78fb62)", () => {
    expect(notePlaceOf({ id: "a", type: "bonus", target: "saving_throws:wis", value: 1 })).toBe("saving_throws");
    expect(notePlaceOf({ id: "b", type: "bonus", value: 1, choose: { count: 1, from: ["attack:melee", "initiative"] } })).toBe("attacks");
    expect(notePlaceOf({ id: "c", type: "bonus", value: 1, choose: { count: 1, from: [] } })).toBe("skills");
  });

  it("takes dice as the author types them, in the contract's notation", () => {
    expect(parseDice("1к6 + 1")).toBe("1d6+1");
    expect(parseDice("2D8")).toBe("2d8");
    expect(parseDice("1d7")).toBeNull();
    expect(parseDice("d6")).toBeNull();
  });
});
