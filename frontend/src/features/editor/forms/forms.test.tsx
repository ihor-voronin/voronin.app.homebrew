import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import type { Category, Draft } from "../../../api/client";
import { renderAt } from "../../../test/render";
import { emptyDraft } from "../draft";
import { draftToPreview } from "../preview";
import { SKILLS } from "../skills";
import { FORMS } from ".";

/** A form with its own state, the way the editor drives it. */
function Harness({ category, onDraft }: { category: Category; onDraft: (draft: Draft) => void }) {
  const [draft, setDraft] = useState<Draft>(emptyDraft(category));
  const Form = FORMS[category]!;
  return (
    <Form
      draft={draft}
      errors={{}}
      onChange={(next) => {
        setDraft(next);
        onDraft(next);
      }}
    />
  );
}

describe("skills", () => {
  it("are dnd-sheet's 20 keys, each with a label", () => {
    expect(SKILLS).toHaveLength(20);
    expect(new Set(SKILLS.map((s) => s.key)).size).toBe(20);
    expect(SKILLS.map((s) => s.key)).toContain("sleight_of_hand");
    expect(SKILLS.map((s) => s.key)).toContain("animal_handling");
  });

  it("have Culture and Engineering right after Religion, as dnd's rules.skills", () => {
    const keys = SKILLS.map((s) => s.key);
    const religion = keys.indexOf("religion");
    expect(SKILLS.slice(religion + 1, religion + 3)).toEqual([
      { key: "culture", label: "Культура" },
      { key: "engineering", label: "Інженерія" },
    ]);
  });
});

describe("forms", () => {
  it.each(["spell", "item", "feat", "optionalfeature", "background", "class", "subclass", "species"] as const)(
    "%s has a form",
    (category) => {
      expect(FORMS[category]).toBeDefined();
    },
  );

  it("the spell form edits data in the contract's types", async () => {
    let last: Draft = emptyDraft("spell");
    renderAt(<Harness category="spell" onDraft={(d) => (last = d)} />);

    await userEvent.selectOptions(screen.getByLabelText("Школа"), "evocation");
    await userEvent.type(screen.getByLabelText("Час накладання"), "1 дія");
    await userEvent.click(screen.getByRole("checkbox", { name: "Ритуал" }));
    await userEvent.click(screen.getByRole("button", { name: "Маг" }));

    expect(last.data).toMatchObject({
      level: 1,
      school: "evocation",
      casting_time: "1 дія",
      ritual: true,
      concentration: false,
      classes: ["wizard"],
      range: null,
    });
  });

  it("the background form keeps data.feature and mechanics.feature the same and lists skills as the sheet's keys", async () => {
    let last: Draft = emptyDraft("background");
    renderAt(<Harness category="background" onDraft={(d) => (last = d)} />);

    await userEvent.type(screen.getByLabelText("Особливість"), "Тиха переправа");
    await userEvent.click(screen.getByRole("button", { name: "Непомітність" }));
    await userEvent.click(screen.getByRole("button", { name: "Проникливість" }));
    await userEvent.click(screen.getByRole("button", { name: "Додати предмет" }));
    await userEvent.type(screen.getByLabelText("Предмет 1"), "pouch");

    expect((last.data as Record<string, unknown>).feature).toBe("Тиха переправа");
    expect(last.mechanics).toMatchObject({
      feature: "Тиха переправа",
      skill_proficiencies: ["insight", "stealth"],
      languages: [],
      starting_equipment: [{ _: [{ item: "pouch", quantity: 1 }] }],
    });
  });

  it("the background form takes own languages and hinted picks into its mechanics", async () => {
    let last: Draft = emptyDraft("background");
    renderAt(<Harness category="background" onDraft={(d) => (last = d)} />);

    await userEvent.click(screen.getByRole("button", { name: "Додати свою мову" }));
    const own = within(screen.getByRole("group", { name: "Своя мова 1" }));
    await userEvent.type(own.getByLabelText("Назва українською"), "машинна мова");
    await userEvent.type(own.getByLabelText("Назва англійською"), "Machine Speech");
    await userEvent.click(screen.getByRole("button", { name: "Додати мови на вибір" }));
    const pick = within(screen.getByRole("group", { name: "Мови на вибір 1" }));
    await userEvent.type(pick.getByLabelText("Підказка"), "мертві мови");

    expect(last.mechanics).toMatchObject({
      languages: [],
      languages_custom: [{ name_uk: "машинна мова", name_en: "Machine Speech" }],
      languages_custom_any: [{ count: 1, text_uk: "мертві мови" }],
    });
    expect(screen.getByRole("group", { name: "Свої мови" })).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Мови на вибір із підказкою" })).toBeInTheDocument();
  });

  it("the background form offers Culture and Engineering among the skills", async () => {
    let last: Draft = emptyDraft("background");
    renderAt(<Harness category="background" onDraft={(d) => (last = d)} />);

    await userEvent.click(screen.getByRole("button", { name: "Культура" }));
    await userEvent.click(screen.getByRole("button", { name: "Інженерія" }));

    expect(last.mechanics).toMatchObject({ skill_proficiencies: ["culture", "engineering"] });
  });
});

describe("required fields (R19)", () => {
  const field = (label: string) => screen.getByLabelText(label);
  const marked = (label: string) => field(label).closest(".vo-field")?.classList.contains("app-required");

  it("the spell form marks the level, the school and the name", () => {
    renderAt(<Harness category="spell" onDraft={() => {}} />);

    for (const label of ["Рівень", "Школа", "Назва українською"]) {
      expect(field(label)).toHaveAttribute("aria-required", "true");
      expect(marked(label)).toBe(true);
    }
  });

  it("leaves the optional ones unmarked", () => {
    renderAt(<Harness category="spell" onDraft={() => {}} />);

    for (const label of ["Час накладання", "Дистанція", "Тривалість"]) {
      expect(field(label)).not.toHaveAttribute("aria-required");
      expect(marked(label)).toBe(false);
    }
  });

  it("the item form marks the type", () => {
    renderAt(<Harness category="item" onDraft={() => {}} />);

    expect(field("Тип")).toHaveAttribute("aria-required", "true");
    expect(marked("Тип")).toBe(true);
  });

  it("the background form keeps the feature but does not require it", () => {
    renderAt(<Harness category="background" onDraft={() => {}} />);

    expect(field("Особливість")).not.toHaveAttribute("aria-required");
    expect(marked("Особливість")).toBe(false);
  });

  it("the feat form needs nothing but the name", () => {
    renderAt(<Harness category="feat" onDraft={() => {}} />);

    expect(document.querySelectorAll("[aria-required]")).toHaveLength(1);
  });
});

describe("draftToPreview", () => {
  it("takes the name, the data and the text; mechanics only where the category has them", () => {
    const draft = { ...emptyDraft("background", "Перевізник"), text_uk: "Текст." };

    const background = draftToPreview("background", draft);
    expect(background.compendium).toMatchObject({ category: "background", name_uk: "Перевізник", text_uk: "Текст." });
    expect(background.mechanics).not.toBeNull();
    expect(draftToPreview("spell", emptyDraft("spell")).mechanics).toBeNull();
  });

  it("puts the features after the text as the builder does, by level", () => {
    const draft = {
      ...emptyDraft("class", "Вартовий бурі"),
      text_uk: "Опис.",
      features: [
        { name: "Удар блискавки", level: 2, text_uk: "Шкода блискавкою.", uses: null },
        { name: "Подих грози", level: 1, text_uk: "", uses: { count: 2, per: "short" } },
      ],
    };

    expect(draftToPreview("class", draft).compendium.text_uk).toBe(
      "Опис.\n\n### Подих грози (1-й рівень)\n\n### Удар блискавки (2-й рівень)\n\nШкода блискавкою.",
    );
  });
});
