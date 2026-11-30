import type { LibraryItem, MineEntry } from "../api/client";

export const ID = "hb-aaaaaaaaaa";

/** `tests/authoring/fixtures/spell.json` of the backend: a draft the server accepts for publishing. */
export const SPELL_DRAFT = {
  name_uk: "Іскристий ланцюг",
  name_en: "Sparking Chain",
  text_uk: "Ланцюг іскор перескакує між трьома істотами, яких ви бачите в межах дії.",
  data: {
    level: 2,
    school: "evocation",
    ritual: false,
    concentration: false,
    casting_time: "1 дія",
    range: "18 метрів",
    components: "V, S, M (мідний дріт)",
    duration: "Миттєва",
    classes: ["sorcerer", "wizard"],
    at_higher_levels: null,
  },
  mechanics: null,
  features: [],
};

export function draftState(draft: Record<string, unknown> = SPELL_DRAFT, rev = 1) {
  return {
    category: "spell",
    draft,
    draft_rev: rev,
    latest_version: 0,
    visibility: "link",
    show_author: true,
  };
}

export function mine(over: Partial<MineEntry> & Pick<MineEntry, "id">): MineEntry {
  return {
    category: "spell",
    name_uk: "Запис",
    visibility: "link",
    show_author: true,
    latest_version: 1,
    draft_rev: 1,
    state: "published",
    ...over,
  };
}

export function libraryItem(over: Partial<LibraryItem> & Pick<LibraryItem, "id">): LibraryItem {
  return {
    category: "spell",
    name_uk: "Запис",
    author_name: "Ігор",
    latest_version: 1,
    origin: "saved",
    available: true,
    ...over,
  };
}

export const PROBLEM = "application/problem+json";
export function problemBody(status: number, code: string, title: string, extra: object = {}) {
  return { type: "about:blank", status, title, detail: "", instance: "/api/v1/x", code, ...extra };
}
