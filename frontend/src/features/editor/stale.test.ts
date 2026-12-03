import { afterEach, describe, expect, it, vi } from "vitest";

import type { Draft, FieldProblem } from "../../api/client";
import { follow } from "./stale";

const draft = (groups: unknown[], features: unknown[] = [], data: Record<string, unknown> = {}): Draft => ({
  name_uk: "Перевізник",
  name_en: null,
  text_uk: "",
  data,
  mechanics: { starting_equipment: groups },
  features,
});
const A = { a: [{ item: "chain mail" }], b: [{ item: "leather armor" }] };
const B = { a: [{ item: "lute" }], b: [{ item: "drum" }] };
const C = { a: [{ item: "Rope" }], b: [{ item: "torch" }] };
const D = { a: [{ item: "pouch" }], b: [{ item: "sack" }] };
const MESSAGE = "Назва предмета — як у довіднику dnd";
const at = (group: number): FieldProblem => ({ path: `mechanics.starting_equipment.${group}.a.0.item`, message: MESSAGE });

/** The problems after each draft in turn, each step from the one before (as the editor's `onChange` does). */
function through(problems: FieldProblem[], ...drafts: Draft[]): FieldProblem[] {
  let shown = problems;
  for (let step = 1; step < drafts.length; step += 1) shown = follow(shown, drafts[step - 1], drafts[step]);
  return shown;
}

describe("follow: a list that kept its length (an edit in place)", () => {
  it("keeps every problem at its index", () => {
    const edited = { ...B, b: [{ item: "flute" }] };
    expect(follow([at(0), at(1), at(2)], draft([A, B, C]), draft([A, edited, C]))).toEqual([at(0), at(1), at(2)]);
  });

  it("keeps a problem of any other kind when its own field is edited (only a length problem goes then)", () => {
    const edited = { a: [{ item: "lute and drum" }], b: B.b };
    expect(follow([at(1)], draft([A, B]), draft([A, edited]))).toEqual([at(1)]);
  });

  it("keeps problems whose path holds no list, or nothing at all in the draft", () => {
    const problems = [
      { path: "data.casting_time", message: "Немає поля" },
      { path: "data.homebrew.features.1.text", message: "Текст уміння порожній" },
      { path: "id", message: "Id має бути homebrew/spell/hb-…" },
    ];
    expect(follow(problems, draft([A]), draft([A, B], [], { casting_time: "1 дія" }))).toEqual(problems);
  });
});

describe("follow: one item taken out", () => {
  it("drops the problems of the item taken out, never puts them on the item that slid into its place", () => {
    expect(follow([at(1)], draft([A, B, C]), draft([A, C]))).toEqual([]);
  });

  it("an earlier item taken out: later problems move down with their item and stay", () => {
    expect(follow([at(0), at(2), at(3)], draft([A, B, C, D]), draft([A, C, D]))).toEqual([at(0), at(1), at(2)]);
  });

  it("the last item taken out: the problems before it stay where they are", () => {
    expect(follow([at(0), at(1)], draft([A, B]), draft([A]))).toEqual([at(0)]);
  });

  it("an identical copy taken out: the copies' problems are taken for one another", () => {
    // [A, B, B] → [A, B]: whichever copy went, one B and its problem are left at 1.
    expect(follow([at(1)], draft([A, B, { ...B }]), draft([A, B]))).toEqual([at(1)]);
  });
});

describe("follow: one item put in", () => {
  it("put in before a problem's item: the problem moves up with its item", () => {
    expect(follow([at(1)], draft([A, B]), draft([A, D, B]))).toEqual([at(2)]);
    expect(follow([at(0), at(1)], draft([A, B]), draft([D, A, B]))).toEqual([at(1), at(2)]);
  });

  it("appended: every problem stays where it is", () => {
    expect(follow([at(0), at(1)], draft([A, B]), draft([A, B, C]))).toEqual([at(0), at(1)]);
  });

  it("put in right after a problem's item: the problem stays", () => {
    expect(follow([at(0)], draft([A, B]), draft([A, D, B]))).toEqual([at(0)]);
  });
});

describe("follow: anything else drops that list's problems only", () => {
  const feature = { name: "Лють", level: 1, text_uk: "", uses: null };
  const onFeature = { path: "features.0.name", message: "Немає назви" };

  it("several taken out at once", () => {
    expect(follow([at(0), at(3), onFeature], draft([A, B, C, D], [feature]), draft([A, D], [feature]))).toEqual([onFeature]);
  });

  it("several put back at once («Повернути» after two removals)", () => {
    expect(follow([at(0), at(1), onFeature], draft([A, D], [feature]), draft([A, B, C, D], [feature]))).toEqual([onFeature]);
  });

  it("one taken out while another one was changed", () => {
    expect(follow([at(0), at(2)], draft([A, B, C]), draft([{ ...A, b: [] }, C]))).toEqual([]);
  });

  it("the list itself gone", () => {
    const gone: Draft = { ...draft([A, B]), mechanics: { starting_equipment: null } };
    expect(follow([at(1)], draft([A, B]), gone)).toEqual([]);
  });

  it("one group put back by «Повернути» is a single insert: the others' problems move up with their group", () => {
    // [A, B, C] → B taken out (its problem goes) → put back: C's problem follows C back to 2; B's is not recovered.
    expect(through([at(1), at(2)], draft([A, B, C]), draft([A, C]), draft([A, B, C]))).toEqual([at(2)]);
  });
});

describe("follow: the owner's cases", () => {
  const effects = (target: string | null) => ({ format: 1, grants: [{ id: "bonus-1", type: "bonus", value: 1, target }], coverage: "full" });
  const first = { name: "Перше", level: 3, text_uk: "", uses: null, effects: effects(null) };
  const second = { name: "Друге", level: 6, text_uk: "", uses: null, effects: effects(null) };
  const onEffects = (index: number) => ({
    path: `features.${index}.effects.grants.0.target`,
    message: "Немає обовʼязкового поля",
    code: "effect_invalid",
  });

  it("Q1: feature 1 taken out, then feature 2 renamed: feature 1's problem never shows on the renamed one", () => {
    const before = draft([], [first, second]);
    const removed = draft([], [second]);
    const renamed = draft([], [{ ...second, name: "Друге, нове" }]);

    expect(through([onEffects(0)], before, removed, renamed)).toEqual([]);
    // Feature 2's own problem follows it to index 0 and stays through the rename.
    expect(through([onEffects(0), onEffects(1)], before, removed, renamed)).toEqual([onEffects(0)]);
  });

  it("Q2: a plain row with a problem taken out, then «Додати предмет»: the problem does not show under the next row", () => {
    const rows = (...items: unknown[]) => draft([{ _: items }, A]);
    const r1 = { item: "lantern", quantity: 1 };
    const r2 = { item: "Torch", quantity: 1 };
    const r3 = { item: "rope", quantity: 1 };
    const onRow = (row: number) => ({ path: `mechanics.starting_equipment.0._.${row}.item`, message: MESSAGE });
    const before = rows(r1, r2, r3);
    const removed = rows(r1, r3);
    const added = rows(r1, r3, { item: "", quantity: 1 });

    expect(through([onRow(1)], before, removed, added)).toEqual([]);
    // A later row's problem moves up with its row and stays («Рядок 2» is now rope's place).
    expect(through([onRow(1), onRow(2)], before, removed, added)).toEqual([onRow(1)]);
  });
});

describe("follow: nested lists", () => {
  const grant = (id: string) => ({ id, type: "bonus", value: 1 });
  const feature = (name: string, ...ids: string[]) => ({
    name,
    level: 1,
    text_uk: "",
    uses: null,
    effects: { format: 1, grants: ids.map(grant), coverage: "full" },
  });
  const onGrant = (index: number, at: number) => ({ path: `features.${index}.effects.grants.${at}.target`, message: "Немає поля" });

  it("the outer list first, then the inner one of the same item", () => {
    const f1 = feature("Перше", "a");
    const f2 = feature("Друге", "b", "c", "d");
    const step1 = draft([], [f1, f2]);
    const step2 = draft([], [f2]); // feature 1 taken out
    const step3 = draft([], [feature("Друге", "c", "d")]); // then its first grant taken out

    expect(through([onGrant(0, 0), onGrant(1, 0), onGrant(1, 2)], step1, step2, step3)).toEqual([onGrant(0, 1)]);
  });

  it("an inner list changed in several places drops that inner list's problems only", () => {
    const f1 = feature("Перше", "a", "b");
    const f2 = feature("Друге", "c", "d", "e");
    const before = draft([], [f1, f2]);
    const after = draft([], [f1, feature("Друге", "e")]);

    expect(follow([onGrant(0, 1), onGrant(1, 2)], before, after)).toEqual([onGrant(0, 1)]);
  });

  it("an inner list grown by one in an item edited in place: problems after the insert move up", () => {
    const before = draft([], [feature("Перше", "a", "b")]);
    const after = draft([], [feature("Перше", "a", "x", "b")]);

    expect(follow([onGrant(0, 0), onGrant(0, 1)], before, after)).toEqual([onGrant(0, 0), onGrant(0, 2)]);
  });
});

describe("follow: a length problem (`too_long`)", () => {
  const long = "я".repeat(121);
  const tooLong = (path: string) => ({ path, message: "Не довше 120 символів: зараз 121", code: "too_long" });

  it("goes once its field is edited, stays while another field is", () => {
    const before: Draft = { ...draft([]), name_uk: long };
    expect(follow([tooLong("name_uk")], before, { ...before, name_uk: "я".repeat(130) })).toEqual([]);
    expect(follow([tooLong("name_uk")], before, { ...before, text_uk: "Текст" })).toEqual([tooLong("name_uk")]);
  });

  it("follows its item when an earlier one is taken out (the value is the same), and goes once edited there", () => {
    const one = { name: "Перше", level: 1, text_uk: "", uses: null };
    const two = { name: long, level: 1, text_uk: "", uses: null };
    const before = draft([], [one, two]);
    const removed = draft([], [two]);
    const edited = draft([], [{ ...two, name: "Коротше" }]);

    expect(through([tooLong("features.1.name")], before, removed)).toEqual([tooLong("features.0.name")]);
    expect(through([tooLong("features.1.name")], before, removed, edited)).toEqual([]);
  });

  it("is not brought back when the field is edited back to the refused value", () => {
    const before: Draft = { ...draft([]), name_uk: long };
    expect(through([tooLong("name_uk")], before, { ...before, name_uk: "x" }, before)).toEqual([]);
  });
});

describe("follow: cost", () => {
  afterEach(() => vi.restoreAllMocks());

  it("serialises nothing on a keystroke, and compares unchanged items by reference", () => {
    const stringify = vi.spyOn(JSON, "stringify");
    const features = Array.from({ length: 50 }, (_, i) => ({ name: `Вміння ${i}`, level: 1, text_uk: "я".repeat(5000), uses: null }));
    const before = draft([A, B, C], features);
    const typed = draft([A, B, C], features.map((f, i) => (i === 10 ? { ...f, text_uk: `${f.text_uk}!` } : f)));
    const removed = draft([A, B, C], features.filter((_, i) => i !== 10));
    const problems = [{ path: "features.40.name", message: "Немає назви" }, at(2)];

    const afterTyping = follow(problems, before, typed);
    const afterRemoval = follow(problems, before, removed);
    const calls = stringify.mock.calls.length;
    vi.restoreAllMocks();

    expect(calls).toBe(0);
    expect(afterTyping).toEqual(problems);
    expect(afterRemoval).toEqual([{ path: "features.39.name", message: "Немає назви" }, at(2)]);
  });

  it("falls back to comparing content when the items are new copies of the same values", () => {
    const before = draft([A, B, C]);
    const copied = draft([structuredClone(A), structuredClone(C)]);
    expect(follow([at(0), at(2)], before, copied)).toEqual([at(0), at(1)]);
  });

  it("returns the same array when nothing moved or went (no re-render for an unchanged list)", () => {
    const problems = [at(0)];
    expect(follow(problems, draft([A]), draft([{ ...A }]))).toBe(problems);
    expect(follow([], draft([A]), draft([]))).toEqual([]);
  });
});
