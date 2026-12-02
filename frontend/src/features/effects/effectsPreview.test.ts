import { describe, expect, it } from "vitest";

import { REFERENCE_KEYS } from "../../test/referenceKeys";
import { chargesWord, chipText, effectsPreview, grantText, sourceLabel } from "./effectsPreview";
import type { Effects } from "./model";

const STAFF: Effects = {
  format: 1,
  active: "attuned",
  charges: { max: 7, recharge: { on: "dawn", amount: "1d6+1" }, on_empty: "Киньте к20." },
  grants: [
    { id: "ac", type: "armor_class", mode: "bonus", value: 1 },
    { id: "dv", type: "sense", sense: "darkvision", range: 60 },
    { id: "fb", type: "spell", spell: { name_en: "Fireball" }, cost: { charges: 3 }, dc: 15 },
    { id: "breath", type: "action", name: "Подих", text: "…", activation: "bonus", uses: 3, per: "dawn", level: 5 },
  ],
  coverage: "partial",
};

describe("effectsPreview", () => {
  it("gives the sheet's rows, each with its source, the charges first", () => {
    const rows = effectsPreview(STAFF, sourceLabel("item", "Посох"), { keys: REFERENCE_KEYS });
    expect(rows).toEqual([
      "Заряди: 7 (на світанку: 1к6+1) — від предмета «Посох»",
      "КЗ +1 — від предмета «Посох»",
      "Темний зір 60 фт — від предмета «Посох»",
      "Закляття: Fireball (3 заряди, КС 15) — від предмета «Посох»",
      "Дія «Подих» (бонусна дія; 3/3, світанок) (з 5-го рівня) — від предмета «Посох»",
    ]);
  });

  it("is empty without a block", () => {
    expect(effectsPreview(null, "від риси")).toEqual([]);
  });

  it("names keys by dnd's labels and says what the player picks", () => {
    const labels = { keys: REFERENCE_KEYS };
    expect(grantText({ id: "a", type: "ability", mode: "bonus", value: 1, choose: { count: 1, from: ["str", "dex"] } }, labels)).toBe(
      "Характеристика (1 на вибір: Сила, Спритність) +1",
    );
    expect(grantText({ id: "b", type: "proficiency", category: "skill", keys: ["stealth"], degree: "expertise" }, labels)).toBe(
      "Компетентність: Скритність",
    );
    expect(grantText({ id: "c", type: "defense", mode: "immunity", damage: ["fire"], conditions: ["poisoned"] }, labels)).toBe(
      "Імунітет: вогонь; стани: отруєний",
    );
    expect(grantText({ id: "d", type: "bonus", target: "saving_throws", value: "proficiency_bonus" }, labels)).toBe(
      "Рятівні кидки + бонус майстерності",
    );
    expect(grantText({ id: "e", type: "advantage", on: "saving_throws:con", against: "проти отрути" }, labels)).toBe(
      "Перевага: Рятівні кидки: Статура (проти отрути)",
    );
    expect(grantText({ id: "f", type: "speed", movement: "fly", mode: "equal_walk" }, labels)).toBe(
      "Швидкість (політ) дорівнює швидкості ходьби",
    );
    expect(grantText({ id: "g", type: "armor_class", mode: "base", value: 13, add: ["dex"], max_dex: 2, when: ["unarmored"] }, labels)).toBe(
      "КЗ 13 + Спритність (Спритність не більше +2), без обладунку",
    );
    expect(grantText({ id: "h", type: "note", place: "armor_class", text: "+2 проти дальніх атак" }, labels)).toBe(
      "Примітка (Клас броні): +2 проти дальніх атак",
    );
  });

  it("says what is not chosen yet", () => {
    expect(grantText({ id: "a", type: "bonus", value: 1 })).toBe("(не обрано) +1");
  });

  it("names a bonus whose target the player picks (dnd e78fb62), the common part of the targets once", () => {
    const labels = { keys: REFERENCE_KEYS };
    const passives = ["passive:perception", "passive:investigation", "passive:insight"];
    const aid = { id: "a", type: "bonus" as const, value: 2, choose: { count: 1, from: passives } };
    expect(grantText(aid, labels)).toBe("Пасивна навичка (1 на вибір: Спостережливість, Розслідування, Проникливість) +2");
    expect(grantText({ ...aid, choose: { count: 1, from: ["initiative", "passive:perception"] } }, labels)).toBe(
      "Бонус (1 на вибір: Ініціатива, Пасивна навичка: Спостережливість) +2",
    );
    expect(grantText({ ...aid, choose: { count: 1, from: [] } }, labels)).toBe("Бонус (1 на вибір) +2");
    expect(chipText(aid, labels)).toBe("Пасивна навичка на вибір: Спостережливість, Розслідування… +2");
    expect(chipText({ ...aid, choose: { count: 1 } }, labels)).toBe("Бонус на вибір +2");
  });

  it("names the source by the category", () => {
    expect(sourceLabel("feat", "Пильність")).toBe("від риси «Пильність»");
    expect(sourceLabel("subclass", " ")).toBe("від підкласу");
  });

  it("names an own language on a chip by its Ukrainian name (dnd 528a87b)", () => {
    const labels = { keys: REFERENCE_KEYS };
    const own = { custom: { name_uk: "мова порожнечі" } };
    expect(chipText({ id: "a", type: "proficiency", category: "language", keys: [own] }, labels)).toBe("Володіння: мова порожнечі");
    expect(chipText({ id: "b", type: "proficiency", category: "language", keys: ["abyssal", own] }, labels)).toBe(
      "Володіння: безодні, мова порожнечі",
    );
  });

  it("counts charges in Ukrainian", () => {
    expect([1, 2, 5, 11, 21, 22].map(chargesWord)).toEqual(["1 заряд", "2 заряди", "5 зарядів", "11 зарядів", "21 заряд", "22 заряди"]);
  });
});
