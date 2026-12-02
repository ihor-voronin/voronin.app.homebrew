import { describe, expect, it } from "vitest";

import { catalogQuery, type CatalogParams } from "../../api/catalog";
import { paramsOf } from "./CatalogPage";
import { FILTER_DEFS, ownFiltersOf } from "./filters";
import { phraseFilters } from "./phrases";

const BASE: CatalogParams = { q: "", kind: null, level: null, rarity: null, page: 1 };

describe("the kind's own filters in the address", () => {
  it("keeps a known value of a filter the kind takes, per kind", () => {
    expect(paramsOf(new URLSearchParams("kind=spell&school=evocation&class=wizard&ritual=1&concentration=0&cast=bonus"))).toMatchObject({
      school: "evocation",
      class: "wizard",
      ritual: "1",
      concentration: "0",
      cast: "bonus",
    });
    expect(paramsOf(new URLSearchParams("kind=item&type=wondrous+item"))).toMatchObject({ type: "wondrous item" });
    expect(paramsOf(new URLSearchParams("kind=subclass&class=homebrew/class/hb-abcdefgh23"))).toMatchObject({
      class: "homebrew/class/hb-abcdefgh23",
    });
    expect(paramsOf(new URLSearchParams("kind=species&subrace=sub&size=small&speed=25&darkvision=1"))).toMatchObject({
      subrace: "sub",
      size: "small",
      speed: "25",
      darkvision: "1",
    });
    expect(paramsOf(new URLSearchParams("kind=feat&prerequisite=0&ability=wis"))).toMatchObject({ prerequisite: "0", ability: "wis" });
    expect(paramsOf(new URLSearchParams("kind=optionalfeature&feature_type=maneuver"))).toMatchObject({ feature_type: "maneuver" });
    expect(paramsOf(new URLSearchParams("kind=background&skill=engineering"))).toMatchObject({ skill: "engineering" });
  });

  it("drops an unknown value, and a filter the kind does not take", () => {
    expect(paramsOf(new URLSearchParams("kind=spell&school=pyromancy&class=jester&ritual=yes&cast=1+дія"))).toMatchObject({
      school: null,
      class: null,
      ritual: null,
      cast: null,
    });
    expect(paramsOf(new URLSearchParams("kind=item&school=evocation&size=small&type=car"))).toMatchObject({
      school: null,
      size: null,
      type: null,
    });
    expect(paramsOf(new URLSearchParams("kind=species&speed=030&size=colossal"))).toMatchObject({ speed: null, size: null });
    expect(paramsOf(new URLSearchParams("kind=species&speed=125"))).toMatchObject({ speed: null });
    expect(paramsOf(new URLSearchParams("kind=species&speed=120"))).toMatchObject({ speed: "120" });
    expect(paramsOf(new URLSearchParams("kind=spell&class=homebrew/class/hb-x"))).toMatchObject({ class: null });
    expect(paramsOf(new URLSearchParams("kind=spell&class=homebrew/class/hb-abcdefgh23"))).toMatchObject({ class: null });
    expect(paramsOf(new URLSearchParams("kind=background&skill=stealthiness&ability=str"))).toMatchObject({ skill: null, ability: null });
    expect(paramsOf(new URLSearchParams("school=evocation&darkvision=1"))).toMatchObject({ school: null, darkvision: null });
  });

  it("source, system and author go with any kind and without one; author only well-shaped", () => {
    expect(paramsOf(new URLSearchParams("source=open&system=a5e&author=aabcdefgh23"))).toMatchObject({
      source: "open",
      system: "a5e",
      author: "aabcdefgh23",
    });
    expect(paramsOf(new URLSearchParams("kind=feat&source=players&system=5e-2024"))).toMatchObject({ source: "players", system: "5e-2024" });
    expect(paramsOf(new URLSearchParams("source=homebrew&system=4e&author=user-1"))).toMatchObject({
      source: null,
      system: null,
      author: null,
    });
  });

  it("the request sends only what the kind takes, in a stable order", () => {
    const params = { ...BASE, kind: "spell", school: "evocation", size: "small", source: "open", author: "aabcdefgh23" } as CatalogParams;
    expect(catalogQuery(params)).toBe("?kind=spell&school=evocation&source=open&author=aabcdefgh23");
    expect(catalogQuery({ ...params, kind: "item" })).toBe("?kind=item&source=open&author=aabcdefgh23");
  });

  it("each kind's own section: its filters, then source and system", () => {
    expect(ownFiltersOf("spell")).toEqual(["school", "class", "ritual", "concentration", "cast", "source", "system"]);
    expect(ownFiltersOf("item")).toEqual(["type", "source", "system"]);
    expect(ownFiltersOf("subclass")).toEqual(["class", "source", "system"]);
    expect(ownFiltersOf("species")).toEqual(["subrace", "size", "speed", "darkvision", "source", "system"]);
    expect(ownFiltersOf("feat")).toEqual(["prerequisite", "ability", "source", "system"]);
    expect(ownFiltersOf("optionalfeature")).toEqual(["feature_type", "source", "system"]);
    expect(ownFiltersOf("background")).toEqual(["skill", "source", "system"]);
    expect(ownFiltersOf("class")).toEqual(["source", "system"]);
    expect(ownFiltersOf(null)).toEqual(["source", "system"]);
  });

  it("the words of the values: the casting times, the sources, the systems", () => {
    const words = (name: keyof typeof FILTER_DEFS) => FILTER_DEFS[name].options.map((option) => option.label);
    expect(words("cast")).toEqual(["Дія", "Бонусна дія", "Реакція", "Довше (хвилини, години)", "Інше"]);
    expect(words("source")).toEqual(["Відкриті матеріали", "Гравці"]);
    expect(words("system")).toEqual(["5e (2014)", "Advanced 5th Edition", "5e (2024)"]);
    expect(FILTER_DEFS.class.options.map((option) => option.value)).toContain("artificer");
    expect(FILTER_DEFS.type.options).toHaveLength(13);
    expect(FILTER_DEFS.skill.options).toHaveLength(20);
  });
});

describe("search words as a filter (D8)", () => {
  const only = (q: string, kind: CatalogParams["kind"] = null) => phraseFilters(q, kind).map(({ label, patch }) => ({ label, patch }));

  it("«темний зір»: a species' darkvision, the sense grant for anything else", () => {
    expect(only("темний зір", "species")).toEqual([{ label: "темний зір", patch: { q: "", darkvision: "1" } }]);
    expect(only("кільце темного зору", "item")).toEqual([{ label: "дає чуття", patch: { q: "кільце", effect: "sense" } }]);
    expect(only("темний зір")).toEqual([{ label: "дає чуття", patch: { q: "", effect: "sense" } }]);
  });

  it("«опір вогню», «політ», «швидкість», «заряди», «налаштування»", () => {
    expect(only("плащ опір вогню")).toEqual([{ label: "опори й імунітети (будь-яка шкода)", patch: { q: "плащ", effect: "defense" } }]);
    expect(only("опору кислоті")).toEqual([{ label: "опори й імунітети (будь-яка шкода)", patch: { q: "", effect: "defense" } }]);
    expect(only("амулет опір")).toEqual([{ label: "опори й імунітети", patch: { q: "амулет", effect: "defense" } }]);
    expect(only("чоботи польоту")).toEqual([{ label: "дає швидкість (будь-яка)", patch: { q: "чоботи", effect: "speed" } }]);
    expect(only("літання", "feat")).toEqual([{ label: "дає швидкість (будь-яка)", patch: { q: "", effect: "speed" } }]);
    expect(only("швидкість", "species")).toEqual([{ label: "дає швидкість", patch: { q: "", effect: "speed" } }]);
    expect(only("жезл заряди", "item")).toEqual([{ label: "із зарядами", patch: { q: "жезл", charges: "1" } }]);
    expect(only("заряди")).toEqual([{ label: "тег «Заряди»", patch: { q: "", tag: "charges" } }]);
    expect(only("налаштування")).toEqual([{ label: "предмети з налаштуванням", patch: { q: "", kind: "item", attunement: "1" } }]);
  });

  it("a spell's words: ritual, concentration, bonus action, reaction; they pick spells when no kind is chosen", () => {
    expect(only("ритуал")).toEqual([{ label: "закляття-ритуали", patch: { q: "", kind: "spell", ritual: "1" } }]);
    expect(only("концентрація", "spell")).toEqual([{ label: "з концентрацією", patch: { q: "", concentration: "1" } }]);
    expect(only("щит бонусна дія", "spell")).toEqual([{ label: "бонусна дія", patch: { q: "щит", cast: "bonus" } }]);
    expect(only("реакція")).toEqual([{ label: "закляття-реакції", patch: { q: "", kind: "spell", cast: "reaction" } }]);
  });

  it("nothing for a kind that cannot take it, inside another word, or already set", () => {
    expect(only("ритуал", "item")).toEqual([]);
    expect(only("налаштування", "spell")).toEqual([]);
    expect(only("політика")).toEqual([]);
    expect(only("вогонь")).toEqual([]);
    expect(phraseFilters("ритуал", "spell", { ritual: "1" })).toEqual([]);
  });

  it("two phrases: two chips, each removing only its own", () => {
    expect(only("ритуал концентрація", "spell")).toEqual([
      { label: "закляття-ритуали", patch: { q: "концентрація", ritual: "1" } },
      { label: "з концентрацією", patch: { q: "ритуал", concentration: "1" } },
    ]);
  });
});
