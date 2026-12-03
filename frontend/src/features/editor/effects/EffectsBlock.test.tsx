import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it } from "vitest";

import { stubApi } from "../../../test/api";
import { REFERENCE_KEYS } from "../../../test/referenceKeys";
import { counterOf } from "../../../test/limits";
import { renderAt } from "../../../test/render";
import type { Errors } from "../draft";
import { EffectsBlock } from "./EffectsBlock";
import type { Effects, Grant } from "../../effects/model";

const REFERENCE_SPELLS = [
  { name_uk: "Вогняна куля", name_en: "Fireball" },
  { name_uk: "Щит", name_en: "Shield" },
];
const NO_HOMEBREW = { items: [], page: 1, pages: 1, total: 0 };

interface Options {
  errors?: Errors;
  item?: { attunement: boolean } | null;
  takenIds?: string[];
}

function renderBlock(initial: Effects | null = null, { errors = {}, item = null, takenIds }: Options = {}) {
  let latest: Effects | null = initial;
  function Harness() {
    const [value, setValue] = useState(initial);
    return (
      <EffectsBlock
        value={value}
        onChange={(next) => {
          latest = next;
          setValue(next);
        }}
        path="data.effects"
        errors={errors}
        source="від предмета «Посох»"
        item={item}
        takenIds={takenIds}
      />
    );
  }
  renderAt(<Harness />);
  return () => latest;
}

const grantOf = (last: () => Effects | null, index = 0): Grant => last()!.grants[index];
/** A new grant's id: the type and a random suffix. */
const newId = (prefix: string) => expect.stringMatching(new RegExp(`^${prefix}-[a-z0-9]{4}$`));
const card = (name: string) => within(screen.getByRole("group", { name }));

async function add(group: string) {
  await userEvent.click(screen.getByRole("button", { name: "+ Додати ефект" }));
  await userEvent.click(within(screen.getByRole("list", { name: "Який ефект додати" })).getByRole("button", { name: group }));
}

/** dnd's lists come from the server: the pickers have them once it answered. */
const loaded = () => screen.findAllByRole("option", { name: "вогонь" }).catch(() => null);

beforeEach(() => {
  stubApi({
    "GET /api/v1/reference/keys": { status: 200, body: REFERENCE_KEYS },
    "GET /api/v1/reference/spells": { status: 200, body: REFERENCE_SPELLS },
    "GET /api/v1/catalog": { status: 200, body: NO_HOMEBREW },
  });
});

describe("EffectsBlock", () => {
  it("adds an effect from the menu with a new id, previews it, and leaves the draft with its last effect", async () => {
    const last = renderBlock();

    expect(screen.queryByText("Як це буде на листі")).not.toBeInTheDocument();
    await add("Клас захисту");

    expect(last()).toEqual({ format: 1, grants: [{ id: newId("armor-class"), type: "armor_class", mode: "bonus", value: 1 }], coverage: "full" });
    expect(card("Ефект 1: Клас захисту").getByLabelText("Що дає")).toHaveFocus();
    expect(screen.getByText("КЗ +1 — від предмета «Посох»")).toBeInTheDocument();
    expect(screen.getByText("Автоматично на листі")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Прибрати ефект 1: Клас захисту" }));
    expect(last()).toBeNull();
  });

  it("keeps an existing id and gives a new one no grant of the record has", async () => {
    const last = renderBlock(
      { format: 1, grants: [{ id: "asi", type: "ability", ability: "str", mode: "bonus", value: 1 }], coverage: "full" },
      { takenIds: ["ability-1"] },
    );

    await userEvent.selectOptions(card("Ефект 1: Характеристика").getByLabelText("Характеристика"), "dex");
    await add("Характеристики");

    expect(last()!.grants.map((grant) => grant.id)).toEqual(["asi", newId("ability")]);
    expect(last()!.grants[1].id).not.toBe("ability-1");
    expect(grantOf(last)).toMatchObject({ id: "asi", ability: "dex" });
  });

  it("ability: a fixed ability or the player's pick of several, with a cap", async () => {
    const last = renderBlock();
    await add("Характеристики");
    const ability = card("Ефект 1: Характеристика");

    await userEvent.selectOptions(ability.getByLabelText("Характеристика"), "str");
    await userEvent.type(ability.getByLabelText(/Не вище за/), "22");
    expect(grantOf(last)).toEqual({ id: newId("ability"), type: "ability", ability: "str", mode: "bonus", value: 1, cap: 22 });

    await userEvent.click(ability.getByRole("checkbox", { name: /Гравець обирає характеристику/ }));
    expect(grantOf(last)).toEqual({ id: newId("ability"), type: "ability", mode: "bonus", value: 1, cap: 22, choose: { count: 1, from: ["str"] } });
    await userEvent.selectOptions(ability.getByLabelText("З яких характеристик: додати"), "dex");
    expect(grantOf(last).choose).toEqual({ count: 1, from: ["str", "dex"] });
    expect(screen.getByText("Характеристика (1 на вибір: Сила, Спритність) +1 (до 22) — від предмета «Посох»")).toBeInTheDocument();

    await userEvent.click(ability.getByRole("checkbox", { name: /Гравець обирає характеристику/ }));
    expect(grantOf(last)).toMatchObject({ ability: "str" });
    expect(grantOf(last).choose).toBeUndefined();
  });

  it("proficiency: dnd's keys of the category, the degree, or the player's choice", async () => {
    const last = renderBlock();
    await add("Володіння");
    await loaded();
    const proficiency = card("Ефект 1: Володіння");

    await userEvent.selectOptions(proficiency.getByLabelText("Навички: додати"), "stealth");
    await userEvent.selectOptions(proficiency.getByLabelText("Ступінь"), "expertise");
    expect(grantOf(last)).toEqual({ id: newId("proficiency"), type: "proficiency", category: "skill", keys: ["stealth"], degree: "expertise" });
    expect(screen.getByText("Компетентність: Скритність — від предмета «Посох»")).toBeInTheDocument();

    await userEvent.selectOptions(proficiency.getByLabelText("Чим володіє"), "weapon");
    expect(grantOf(last).keys).toBeUndefined();
    await userEvent.selectOptions(proficiency.getByLabelText("Зброя: додати"), "martial");
    await userEvent.click(proficiency.getByRole("checkbox", { name: /Гравець обирає/ }));
    expect(grantOf(last)).toMatchObject({ category: "weapon", choose: { count: 1, from: ["martial"] } });
    expect(grantOf(last).keys).toBeUndefined();
  });

  it("proficiency: a pick from Culture and Insight; Thieves' Cant among the languages", async () => {
    const last = renderBlock();
    await add("Володіння");
    await loaded();
    const proficiency = card("Ефект 1: Володіння");

    await userEvent.click(proficiency.getByRole("checkbox", { name: /Гравець обирає/ }));
    await userEvent.click(proficiency.getByRole("checkbox", { name: "З усіх навичок" }));
    await userEvent.selectOptions(proficiency.getByLabelText("З яких навичок: додати"), "Культура");
    await userEvent.selectOptions(proficiency.getByLabelText("З яких навичок: додати"), "insight");
    expect(grantOf(last)).toMatchObject({ category: "skill", choose: { count: 1, from: ["culture", "insight"] } });

    await userEvent.selectOptions(proficiency.getByLabelText("Чим володіє"), "language");
    await userEvent.selectOptions(proficiency.getByLabelText("Мови: додати"), "злодійський жаргон");
    expect(grantOf(last)).toMatchObject({ category: "language", keys: ["thieves' cant"] });
  });

  it("proficiency: a language of the record's own beside dnd's keys, given or among the player's pick", async () => {
    const last = renderBlock();
    await add("Володіння");
    await loaded();
    const proficiency = card("Ефект 1: Володіння");
    const void_ = { custom: { name_uk: "мова Порожнечі", name_en: "Void Speech" } };

    await userEvent.selectOptions(proficiency.getByLabelText("Чим володіє"), "language");
    await userEvent.selectOptions(proficiency.getByLabelText("Мови: додати"), "abyssal");
    await userEvent.click(proficiency.getByRole("button", { name: "Додати свою мову" }));
    const own = within(proficiency.getByRole("group", { name: "Своя мова 1" }));
    await userEvent.type(own.getByLabelText("Назва українською"), "мова Порожнечі");
    await userEvent.type(own.getByLabelText("Назва англійською"), "Void Speech");
    expect(grantOf(last)).toMatchObject({ category: "language", keys: ["abyssal", void_] });
    expect(screen.getByText("Володіння: безодні, мова Порожнечі — від предмета «Посох»")).toBeInTheDocument();

    await userEvent.click(proficiency.getByRole("checkbox", { name: /Гравець обирає/ }));
    expect(grantOf(last)).toMatchObject({ choose: { count: 1, from: ["abyssal", void_] } });
    expect(grantOf(last).keys).toBeUndefined();
    await userEvent.clear(proficiency.getByLabelText("Скільки мов обирає гравець"));
    await userEvent.type(proficiency.getByLabelText("Скільки мов обирає гравець"), "2");
    expect(grantOf(last)).toMatchObject({ choose: { count: 2, from: ["abyssal", void_] } });

    await userEvent.click(proficiency.getByRole("button", { name: "Прибрати «безодні»" }));
    expect(grantOf(last)).toMatchObject({ choose: { count: 1, from: [void_] } });
    expect(proficiency.queryByText(/Оберіть хоча б один варіант/)).not.toBeInTheDocument();
    expect(screen.getByText("Володіння: мови (1 на вибір: мова Порожнечі) — від предмета «Посох»")).toBeInTheDocument();
  });

  it("proficiency: «З усіх мов» waits until the own languages are taken out, never drops them", async () => {
    const last = renderBlock();
    await add("Володіння");
    await loaded();
    const proficiency = card("Ефект 1: Володіння");
    const void_ = { custom: { name_uk: "мова Порожнечі", name_en: "Void Speech" } };

    await userEvent.selectOptions(proficiency.getByLabelText("Чим володіє"), "language");
    await userEvent.click(proficiency.getByRole("button", { name: "Додати свою мову" }));
    const own = within(proficiency.getByRole("group", { name: "Своя мова 1" }));
    await userEvent.type(own.getByLabelText("Назва українською"), "мова Порожнечі");
    await userEvent.type(own.getByLabelText("Назва англійською"), "Void Speech");
    await userEvent.click(proficiency.getByRole("checkbox", { name: /Гравець обирає/ }));
    expect(grantOf(last)).toMatchObject({ choose: { count: 1, from: [void_] } });

    const any = proficiency.getByRole("checkbox", { name: /^З усіх мов/ });
    expect(any).toBeDisabled();
    expect(proficiency.getByText("Свої мови не входять у вибір з усіх мов — приберіть їх спершу.")).toBeInTheDocument();
    await userEvent.click(any);
    expect(grantOf(last)).toMatchObject({ choose: { count: 1, from: [void_] } });
    expect(proficiency.getByRole("group", { name: "Своя мова 1" })).toBeInTheDocument();

    await userEvent.click(proficiency.getByRole("button", { name: "Прибрати свою мову 1" }));
    expect(proficiency.getByRole("checkbox", { name: "З усіх мов" })).toBeEnabled();
    await userEvent.click(proficiency.getByRole("checkbox", { name: "З усіх мов" }));
    expect(grantOf(last)).toMatchObject({ choose: { count: 1, from: "any" } });
  });

  it("proficiency: at most 20 keys with the own languages — the adds stop with a message, nothing is cut", async () => {
    const dnd = ["common", "dwarvish", "elvish", "giant", "gnomish", "goblin", "halfling", "orc"];
    dnd.push("abyssal", "celestial", "draconic", "deep speech", "infernal", "primordial", "sylvan", "undercommon");
    const owns = [1, 2, 3, 4].map((n) => ({ custom: { name_uk: `мова ${n}`, name_en: `Speech ${n}` } }));
    const grant: Grant = { id: "proficiency-abcd", type: "proficiency", category: "language", keys: [...dnd, ...owns] };
    const last = renderBlock({ format: 1, grants: [grant], coverage: "full" });
    await loaded();
    const proficiency = card("Ефект 1: Володіння");

    expect(proficiency.queryByLabelText("Мови: додати")).not.toBeInTheDocument();
    expect(proficiency.getByRole("button", { name: "Додати свою мову" })).toBeDisabled();
    expect(proficiency.getAllByText("Не більше 20 мов: щоб додати ще, приберіть одну.").length).toBeGreaterThan(0);

    await userEvent.click(proficiency.getByRole("button", { name: "Прибрати «спільна»" }));
    expect(grantOf(last).keys).toEqual([...dnd.slice(1), ...owns]);
    expect(proficiency.getByLabelText("Мови: додати")).toBeInTheDocument();
    expect(proficiency.getByRole("button", { name: "Додати свою мову" })).toBeEnabled();
    expect(proficiency.queryByText(/Не більше 20/)).not.toBeInTheDocument();
  });

  it("proficiency: a problem of an own language names its row, given or among the pick", () => {
    const owns = [1, 2].map((n) => ({ custom: { name_uk: `мова ${n}`, name_en: "" } }));
    const given: Grant = { id: "proficiency-abcd", type: "proficiency", category: "language", keys: ["abyssal", ...owns] };
    const picked: Grant = { id: "proficiency-efgh", type: "proficiency", category: "language", choose: { count: 1, from: ["abyssal", ...owns] } };
    renderBlock(
      { format: 1, grants: [given, picked], coverage: "full" },
      {
        errors: {
          "data.effects.grants.0.keys.2.custom.name_en": "Не може бути порожнім.",
          "data.effects.grants.1.choose.from.1.custom.name_en": "Задовге.",
        },
      },
    );

    const first = card("Ефект 1: Володіння");
    expect(first.getByText("Рядок 2: Не може бути порожнім.")).toBeInTheDocument();
    expect(first.queryByText("Не може бути порожнім.")).not.toBeInTheDocument();
    const second = card("Ефект 2: Володіння");
    expect(second.getByText("Рядок 1: Задовге.")).toBeInTheDocument();
    expect(second.queryByText("Задовге.")).not.toBeInTheDocument();
  });

  it("proficiency: the own languages are a language grant's only", async () => {
    renderBlock();
    await add("Володіння");
    await loaded();

    expect(card("Ефект 1: Володіння").queryByRole("button", { name: "Додати свою мову" })).not.toBeInTheDocument();
  });

  it("defense: damage types, or conditions for an immunity", async () => {
    const last = renderBlock();
    await add("Опори й імунітети");
    await loaded();
    const defense = card("Ефект 1: Опір чи імунітет");

    expect(defense.queryByText("Стани")).not.toBeInTheDocument();
    await userEvent.selectOptions(defense.getByLabelText("Що дає"), "immunity");
    await userEvent.selectOptions(defense.getByLabelText("Види шкоди: додати"), "fire");
    await userEvent.selectOptions(defense.getByLabelText("Стани: додати"), "poisoned");
    expect(grantOf(last)).toEqual({ id: newId("defense"), type: "defense", mode: "immunity", damage: ["fire"], conditions: ["poisoned"] });

    await userEvent.click(defense.getByRole("button", { name: "Прибрати «вогонь»" }));
    expect(grantOf(last).damage).toBeUndefined();
  });

  it("speed and sense are one group: the card switches the kind with a fresh id", async () => {
    const last = renderBlock();
    await add("Швидкість і чуття");
    const movement = card("Ефект 1: Швидкість");
    expect(grantOf(last)).toEqual({ id: newId("speed"), type: "speed", movement: "walk", mode: "bonus", value: 10 });

    await userEvent.selectOptions(movement.getByLabelText("Що робить"), "equal_walk");
    expect(grantOf(last).value).toBeUndefined();

    const firstId = grantOf(last).id;
    await userEvent.selectOptions(movement.getByLabelText("Вид"), "sense");
    // the same card: the focus stays on «Вид»
    expect(card("Ефект 1: Чуття").getByLabelText("Вид")).toHaveFocus();
    expect(grantOf(last).id).not.toBe(firstId);
    expect(grantOf(last)).toEqual({ id: newId("sense"), type: "sense", sense: "darkvision", range: 60 });
    expect(screen.getByText("Темний зір 60 фт — від предмета «Посох»")).toBeInTheDocument();
    const sense = card("Ефект 1: Чуття");
    await userEvent.clear(sense.getByLabelText("Дальність, фт"));
    await userEvent.type(sense.getByLabelText("Дальність, фт"), "62");
    expect(sense.getByText("Дальність має бути кратною 5")).toBeInTheDocument();
  });

  it("bonus: a target from dnd's list and a value that may grow with the character", async () => {
    const last = renderBlock();
    await add("Бонуси");
    await loaded();
    const bonus = card("Ефект 1: Бонус");

    await userEvent.selectOptions(bonus.getByLabelText("До чого"), "saving_throws");
    await userEvent.selectOptions(bonus.getByLabelText("Бонус"), "proficiency_bonus");
    expect(grantOf(last)).toEqual({ id: newId("bonus"), type: "bonus", target: "saving_throws", value: "proficiency_bonus" });
    expect(screen.getByText("Рятівні кидки + бонус майстерності — від предмета «Посох»")).toBeInTheDocument();
  });

  it("bonus: «На вибір гравця» offers targets of dnd's list, of which the player picks one (dnd e78fb62)", async () => {
    const last = renderBlock();
    await add("Бонуси");
    await loaded();
    const bonus = card("Ефект 1: Бонус");
    await userEvent.selectOptions(bonus.getByLabelText("До чого"), "passive:perception");

    await userEvent.click(bonus.getByRole("checkbox", { name: /На вибір гравця/ }));
    expect(grantOf(last)).toEqual({ id: newId("bonus"), type: "bonus", value: 1, choose: { count: 1, from: ["passive:perception"] } });
    expect(bonus.queryByLabelText("До чого")).not.toBeInTheDocument();
    const add_ = bonus.getByLabelText("До чого (гравець обирає одне): додати");
    expect(within(add_).getByRole("option", { name: "Пасивна навичка: Розслідування" })).toBeInTheDocument();
    await userEvent.selectOptions(add_, "passive:investigation");
    await userEvent.selectOptions(bonus.getByLabelText("До чого (гравець обирає одне): додати"), "passive:insight");
    expect(grantOf(last).choose).toEqual({ count: 1, from: ["passive:perception", "passive:investigation", "passive:insight"] });
    expect(
      screen.getByText("Пасивна навичка (1 на вибір: Спостережливість, Розслідування, Проникливість) +1 — від предмета «Посох»"),
    ).toBeInTheDocument();

    await userEvent.click(bonus.getByRole("checkbox", { name: /На вибір гравця/ }));
    expect(grantOf(last)).toEqual({ id: newId("bonus"), type: "bonus", target: "passive:perception", value: 1 });
  });

  it("bonus: a choice's problem from the server is shown at the list of targets", () => {
    const grant: Grant = { id: "aid", type: "bonus", value: 2, choose: { count: 1, from: ["passive:perception"] } };
    renderBlock({ format: 1, grants: [grant], coverage: "full" }, { errors: { "data.effects.grants.0.choose.from.0": "Недопустиме значення" } });

    expect(card("Ефект 1: Бонус").getByText("Недопустиме значення")).toBeInTheDocument();
  });

  it("a conditional numeric effect becomes a note at its place, with a fresh id (decision 9)", async () => {
    const last = renderBlock();
    await add("Клас захисту");

    await userEvent.click(screen.getByRole("button", { name: "Діє лише за умови — у примітку" }));
    expect(grantOf(last)).toEqual({ id: newId("note"), type: "note", place: "armor_class", text: "КЗ +1, коли " });
    expect(card("Ефект 1: Примітка").getByLabelText("Текст примітки")).toHaveValue("КЗ +1, коли ");
  });

  it("advantage: on what, against what, or a disadvantage", async () => {
    const last = renderBlock();
    await add("Перевага");
    await loaded();
    const advantage = card("Ефект 1: Перевага");

    await userEvent.selectOptions(advantage.getByLabelText("На що"), "saving_throws:con");
    await userEvent.type(advantage.getByLabelText(/Проти чого чи коли/), "проти отрути");
    await userEvent.click(advantage.getByRole("checkbox", { name: "Це завада, не перевага" }));
    expect(grantOf(last)).toEqual({ id: newId("advantage"), type: "advantage", on: "saving_throws:con", against: "проти отрути", disadvantage: true });
  });

  it("spell: the subclass's picker, a cost in the item's charges and the item's DC", async () => {
    const last = renderBlock(
      { format: 1, charges: { max: 7, recharge: { on: "dawn", amount: "1d6+1" } }, grants: [], coverage: "full" },
      { item: { attunement: true } },
    );
    await add("Закляття");
    const spell = card("Ефект 1: Закляття");

    await userEvent.type(spell.getByLabelText("Знайти закляття"), "вогн");
    const found = await spell.findByRole("list", { name: "Знайдені закляття" });
    await userEvent.click(within(found).getByRole("button", { name: "Вогняна куля (Fireball)" }));
    await userEvent.selectOptions(spell.getByLabelText("Як часто"), "charges");
    await userEvent.clear(spell.getByLabelText("Скільки зарядів коштує"));
    await userEvent.type(spell.getByLabelText("Скільки зарядів коштує"), "3");
    await userEvent.selectOptions(spell.getByLabelText("КС рятівного кидка"), "number");
    await userEvent.clear(spell.getByLabelText("КС рятівного кидка: число"));
    await userEvent.type(spell.getByLabelText("КС рятівного кидка: число"), "15");

    expect(grantOf(last)).toEqual({ id: newId("spell"), type: "spell", spell: { name_en: "Fireball" }, cost: { charges: 3 }, dc: 15 });
    expect(screen.getByText("Закляття: Вогняна куля (Fireball) (3 заряди, КС 15) — від предмета «Посох»")).toBeInTheDocument();

    await userEvent.click(spell.getByRole("checkbox", { name: /Гравець обирає закляття/ }));
    expect(grantOf(last).choose).toEqual({ count: 1, from: [{ name_en: "Fireball" }] });
    expect(grantOf(last).spell).toBeUndefined();
  });

  it("a cost in charges is an item's only", async () => {
    renderBlock();
    await add("Закляття");
    const options = within(card("Ефект 1: Закляття").getByLabelText("Як часто")).getAllByRole("option");
    expect(options.map((option) => option.textContent)).toEqual(["як звичайне закляття (комірками)", "кілька разів до відпочинку"]);
  });

  it("action: activation, uses per a rest, a saving throw and damage dice typed the Ukrainian way", async () => {
    const last = renderBlock();
    await add("Дія");
    await loaded();
    const action = card("Ефект 1: Дія");

    await userEvent.type(action.getByLabelText("Назва дії"), "Подих");
    await userEvent.type(action.getByLabelText("Що дія робить"), "Конус вогню.");
    await userEvent.selectOptions(action.getByLabelText("Активація"), "bonus");
    await userEvent.selectOptions(action.getByLabelText("Як часто"), "uses");
    await userEvent.selectOptions(action.getByLabelText("Скільки разів"), "proficiency_bonus");
    await userEvent.selectOptions(action.getByLabelText("До чого"), "long");
    await userEvent.selectOptions(action.getByLabelText("Кидок"), "save");
    await userEvent.selectOptions(action.getByLabelText("КС"), "8+prof+con");
    await userEvent.click(action.getByRole("checkbox", { name: "Завдає шкоди" }));
    await userEvent.clear(action.getByLabelText("Кості шкоди"));
    await userEvent.type(action.getByLabelText("Кості шкоди"), "2к6");
    await userEvent.selectOptions(action.getByLabelText("Вид шкоди"), "fire");

    expect(grantOf(last)).toEqual({
      id: newId("action"),
      type: "action",
      name: "Подих",
      text: "Конус вогню.",
      activation: "bonus",
      uses: "proficiency_bonus",
      per: "long",
      save: { ability: "dex", dc: "8+prof+con" },
      damage: { dice: "2d6", type: "fire" },
    });

    await userEvent.tripleClick(action.getByLabelText("Кості шкоди"));
    await userEvent.keyboard("2к7");
    expect(action.getByText(/Кості пишіть як 1к6\+1/)).toBeInTheDocument();
    expect(grantOf(last).damage).toEqual({ dice: "2d6", type: "fire" });
  });

  it("feature and note: text with uses, text at a place of the sheet", async () => {
    const last = renderBlock();
    await add("Уміння");
    const feature = card("Ефект 1: Уміння");
    await userEvent.type(feature.getByLabelText("Назва вміння"), "Удача");
    await userEvent.type(feature.getByLabelText("Що вміння робить"), "Перекиньте к20.");
    await userEvent.selectOptions(feature.getByLabelText("Як часто"), "uses");
    expect(grantOf(last)).toEqual({ id: newId("feature"), type: "feature", name: "Удача", text: "Перекиньте к20.", uses: 1, per: "long" });

    await add("Примітка");
    await loaded();
    const note = card("Ефект 2: Примітка");
    await userEvent.selectOptions(note.getByLabelText("Де на листі"), "defenses");
    await userEvent.type(note.getByLabelText("Текст примітки"), "У люті: опір холоду");
    expect(grantOf(last, 1)).toEqual({ id: newId("note"), type: "note", place: "defenses", text: "У люті: опір холоду" });
    // The contract's caps stay (typing stops there, counted in characters), each with its counter.
    expect(counterOf(feature.getByLabelText("Назва вміння")).textContent).toContain("5 / 120");
    expect(counterOf(feature.getByLabelText("Що вміння робить")).textContent).toContain("15 / 4\u00a0000");
    expect(counterOf(note.getByLabelText("Текст примітки")).textContent).toContain("До 500 символів.");

    // Past the contract's limit nothing is cut: the counter shows the overflow, the contract refuses it on publish.
    fireEvent.change(note.getByLabelText("Текст примітки"), { target: { value: "я".repeat(505) } });
    expect(grantOf(last, 1)).toMatchObject({ text: "я".repeat(505) });
    expect(counterOf(note.getByLabelText("Текст примітки")).textContent).toContain("505 / 500 — скоротіть на 5");
    expect(note.getByLabelText("Текст примітки")).toHaveAttribute("aria-invalid", "true");
  });

  it("a paste past an effect's limit stays whole, counted and invalid until shortened", async () => {
    const last = renderBlock();
    await add("Уміння");
    const feature = card("Ефект 1: Уміння");

    await userEvent.click(feature.getByLabelText("Назва вміння"));
    await userEvent.paste("я".repeat(130));

    expect(grantOf(last)).toMatchObject({ name: "я".repeat(130) });
    expect(counterOf(feature.getByLabelText("Назва вміння")).textContent).toContain("130 / 120 — скоротіть на 10");
    expect(feature.getByLabelText("Назва вміння")).toHaveAttribute("aria-invalid", "true");
  });

  it("the coverage switch: everything from the text, or partly", async () => {
    const last = renderBlock();
    await add("Клас захисту");

    await userEvent.click(screen.getByRole("radio", { name: /частково/ }));
    expect(last()?.coverage).toBe("partial");
    expect(screen.getByText("Частково автоматично")).toBeInTheDocument();
  });

  it("level and condition: from a level, and an item's grant may only narrow the item's condition", async () => {
    const last = renderBlock(null, { item: { attunement: false } });
    await add("Швидкість і чуття");
    const movement = card("Ефект 1: Швидкість");

    await userEvent.click(movement.getByText("З якого рівня і коли діє"));
    await userEvent.type(movement.getByLabelText(/З рівня/), "5");
    const active = movement.getByLabelText("Діє, коли");
    expect(within(active).getAllByRole("option").map((option) => option.textContent)).toEqual(["як предмет (споряджено)", "налаштовано"]);
    await userEvent.selectOptions(active, "attuned");
    expect(grantOf(last)).toMatchObject({ level: 5, active: "attuned" });
    expect(movement.getByText(/увімкніть «Потрібне налаштування»/)).toBeInTheDocument();
  });
});

describe("EffectsBlock of an item", () => {
  it("«Діє, коли» is fixed to «налаштовано» when the item needs attunement (decision 8), free otherwise", async () => {
    renderBlock(null, { item: { attunement: true } });
    expect(screen.getByLabelText("Діє, коли")).toHaveValue("attuned");
    expect(screen.getByLabelText("Діє, коли")).toBeDisabled();
  });

  it("without attunement the item's condition is equipped by default and may be another", async () => {
    const last = renderBlock(null, { item: { attunement: false } });
    expect(screen.getByLabelText("Діє, коли")).toHaveValue("equipped");

    await userEvent.selectOptions(screen.getByLabelText("Діє, коли"), "carried");
    expect(last()).toBeNull(); // a condition alone applies nothing: no block
  });

  it("a condition of a block with a grant stays, and the default one leaves the block", async () => {
    const sense: Grant = { id: "dv", type: "sense", sense: "darkvision", range: 60 };
    const last = renderBlock({ format: 1, grants: [sense], coverage: "full" }, { item: { attunement: false } });

    const blockActive = () => screen.getAllByLabelText("Діє, коли")[0]; // the block's, before the card's own
    await userEvent.selectOptions(blockActive(), "carried");
    expect(last()).toEqual({ format: 1, active: "carried", grants: [sense], coverage: "full" });
    await userEvent.selectOptions(blockActive(), "equipped");
    expect(last()).toEqual({ format: 1, grants: [sense], coverage: "full" });
  });

  it("refuses a weaker condition on an item that needs attunement, on the block and on a grant, and offers to drop it", async () => {
    const last = renderBlock(
      { format: 1, active: "equipped", grants: [{ id: "dv", type: "sense", sense: "darkvision", range: 60, active: "carried" }], coverage: "full" },
      { item: { attunement: true } },
    );
    expect(screen.getAllByText(/Предмет потребує налаштування: його ефекти діють лише налаштованим/)).toHaveLength(2);

    await userEvent.click(screen.getByRole("button", { name: "Діє, коли налаштовано" }));
    expect(last()?.active).toBeUndefined();
    await userEvent.click(screen.getByRole("button", { name: "Прибрати умову" }));
    expect(grantOf(last).active).toBeUndefined();
    expect(screen.getByText("Діє, коли налаштовано: предмет потребує налаштування.")).toBeInTheDocument();
  });

  it("says an «attuned» block needs «Потрібне налаштування»", () => {
    renderBlock({ format: 1, active: "attuned", grants: [], coverage: "full" }, { item: { attunement: false } });
    expect(screen.getByText(/увімкніть «Потрібне налаштування»/)).toBeInTheDocument();
  });

  it("«Заряди»: how many, when they come back and how many, the last one's hint", async () => {
    const last = renderBlock(null, { item: { attunement: false } });

    await userEvent.click(screen.getByRole("checkbox", { name: /У предмета є заряди/ }));
    expect(last()?.charges).toEqual({ max: 3, recharge: { on: "dawn", amount: "1d3" } });
    await userEvent.clear(screen.getByLabelText("Скільки зарядів"));
    await userEvent.type(screen.getByLabelText("Скільки зарядів"), "7");
    await userEvent.clear(screen.getByLabelText("Кості відновлення"));
    await userEvent.type(screen.getByLabelText("Кості відновлення"), "1к6+1");
    await userEvent.type(screen.getByLabelText(/Коли витрачено останній заряд/), "Киньте к20.");
    expect(last()?.charges).toEqual({ max: 7, recharge: { on: "dawn", amount: "1d6+1" }, on_empty: "Киньте к20." });
    expect(screen.getByText("Заряди: 7 (на світанку: 1к6+1) — від предмета «Посох»")).toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText("Коли відновлюються"), "never");
    expect(last()?.charges?.recharge).toEqual({ on: "never" });
    expect(screen.queryByLabelText("Скільки відновлюється")).not.toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Коли відновлюються"), "long");
    expect(last()?.charges?.recharge).toEqual({ on: "long", amount: "all" });
    await userEvent.selectOptions(screen.getByLabelText("Коли відновлюються"), "special");
    await userEvent.selectOptions(screen.getByLabelText("Скільки відновлюється"), "none");
    expect(last()?.charges?.recharge).toEqual({ on: "special" });

    await userEvent.click(screen.getByRole("checkbox", { name: /У предмета є заряди/ }));
    expect(last()).toBeNull();
  });
});

describe("EffectsBlock problems", () => {
  it("shows the server's problems at their fields by path; the rest on the card or the block", async () => {
    renderBlock(
      {
        format: 1,
        charges: { max: 3, recharge: { on: "dawn", amount: "1d3" } },
        grants: [
          { id: "dup", type: "ability", mode: "bonus", value: 1 },
          { id: "dup", type: "spell", spell: { homebrew: "hb-aaaaaaaaaa" } },
        ],
        coverage: "full",
      },
      {
        item: { attunement: false },
        errors: {
          "data.effects.charges": "Заряди ніщо не витрачає",
          "data.effects.charges.max": "Забагато",
          "data.effects.grants.0.ability": "Немає обовʼязкового поля",
          "data.effects.grants.1.id": "Id «dup» уже має інший ефект",
          "data.effects.grants.1.spell": "Закляття hb-aaaaaaaaaa не опубліковане для всіх",
          "data.effects.grants.1.level": "Нижче за рівень уміння",
        },
      },
    );

    expect(screen.getByText("Заряди ніщо не витрачає")).toBeInTheDocument();
    expect(screen.getByLabelText("Скільки зарядів")).toHaveAccessibleDescription(expect.stringContaining("Забагато"));
    expect(card("Ефект 1: Характеристика").getByLabelText("Характеристика")).toHaveAccessibleDescription(
      expect.stringContaining("Немає обовʼязкового поля"),
    );
    const spell = card("Ефект 2: Закляття");
    expect(spell.getByText("Id «dup» уже має інший ефект")).toBeInTheDocument();
    expect(spell.getByText("Закляття hb-aaaaaaaaaa не опубліковане для всіх")).toBeInTheDocument();
    // A problem in the level opens the folded conditions.
    expect(spell.getByLabelText(/З рівня/)).toHaveAccessibleDescription(expect.stringContaining("Нижче за рівень уміння"));
  });
});

describe("EffectsBlock focus and choices", () => {
  it("opens the menu with the focus on the first group; Escape and a click outside close it", async () => {
    renderBlock();
    const toggle = screen.getByRole("button", { name: "+ Додати ефект" });

    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("button", { name: "Характеристики" })).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("list", { name: "Який ефект додати" })).not.toBeInTheDocument();
    expect(toggle).toHaveFocus();

    await userEvent.click(toggle);
    await userEvent.click(screen.getByText(/Необов.язково/));
    expect(screen.queryByRole("list", { name: "Який ефект додати" })).not.toBeInTheDocument();
  });

  it("after «Прибрати» the focus goes to the next card, or to the add button after the last", async () => {
    renderBlock({
      format: 1,
      grants: [
        { id: "a", type: "armor_class", mode: "bonus", value: 1 },
        { id: "b", type: "armor_class", mode: "bonus", value: 2 },
      ],
      coverage: "full",
    });

    await userEvent.click(screen.getByRole("button", { name: "Прибрати ефект 1: Клас захисту" }));
    expect(screen.getByText("Ефект 1: Клас захисту", { selector: "legend" })).toHaveFocus();
    expect(screen.getByLabelText("На скільки")).toHaveValue(2);
    await userEvent.click(screen.getByRole("button", { name: "Прибрати ефект 1: Клас захисту" }));
    expect(screen.getByRole("button", { name: "+ Додати ефект" })).toHaveFocus();
  });

  it("gives a removed grant's id to no new grant", async () => {
    const last = renderBlock();
    await add("Характеристики");
    const first = grantOf(last).id;
    await userEvent.click(screen.getByRole("button", { name: "Прибрати ефект 1: Характеристика" }));
    await add("Характеристики");
    expect(grantOf(last).id).not.toBe(first);
  });

  it("says before publishing that a choice needs something to choose from", async () => {
    renderBlock({
      format: 1,
      grants: [
        { id: "d", type: "defense", mode: "resistance", choose: { count: 1, from: [] } },
        { id: "s", type: "spell", choose: { count: 1, from: [] } },
        { id: "a", type: "ability", mode: "bonus", value: 1, choose: { count: 1, from: "any" } },
      ],
      coverage: "full",
    });
    expect(card("Ефект 1: Опір чи імунітет").getByText(/Оберіть хоча б один варіант/)).toBeInTheDocument();
    expect(card("Ефект 2: Закляття").getByText(/Оберіть хоча б один варіант/)).toBeInTheDocument();

    const ability = card("Ефект 3: Характеристика");
    expect(ability.queryByText(/Оберіть хоча б один варіант/)).not.toBeInTheDocument();
    await userEvent.click(ability.getByRole("checkbox", { name: "З усіх характеристик" }));
    expect(ability.getByText(/Оберіть хоча б один варіант/)).toBeInTheDocument();
  });

  it("grows a class's spell list from a class level on, with the spells picked as a subclass's are", async () => {
    const last = renderBlock();
    await add("Список заклять класу");

    const grant = card("Ефект 1: Список заклять класу");
    await userEvent.selectOptions(grant.getByLabelText("Клас"), "wizard");
    await userEvent.click(grant.getByRole("button", { name: "Додати рівень" }));
    await userEvent.type(grant.getByLabelText("Знайти закляття для 1-го рівня"), "вогн");
    await userEvent.click(await grant.findByRole("button", { name: "Вогняна куля (Fireball)" }));

    expect(grantOf(last)).toEqual({
      id: newId("spell-list"),
      type: "spell_list",
      class: "wizard",
      by_level: { "1": [{ name_en: "Fireball" }] },
    });
    expect(screen.getByText("Список заклять мага: +1 — від предмета «Посох»")).toBeInTheDocument();

    await userEvent.click(grant.getByRole("button", { name: "Прибрати 1-й рівень" }));
    expect(grantOf(last)).not.toHaveProperty("by_level");
  });
});
