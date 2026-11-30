import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Card } from "./Card";
import { facts, subtitle } from "./facts";

describe("facts", () => {
  it("match the PNG card: labels and values of a spell", () => {
    const input = {
      category: "spell",
      data: { level: 0, school: "evocation", casting_time: "1 дія", range: null, components: "V, S" },
      mechanics: null,
    };

    expect(subtitle(input)).toBe("Закляття · Замовляння");
    expect(facts(input)).toEqual([
      { label: "Рівень", value: "Замовляння" },
      { label: "Школа", value: "Втілення" },
      { label: "Час накладання", value: "1 дія" },
      { label: "Компоненти", value: "V, S" },
    ]);
  });

  it("an item: rarity in words, attunement as Так / Ні", () => {
    const input = { category: "item", data: { item_type: "wondrous item", rarity: "very rare", attunement: true }, mechanics: null };

    expect(subtitle(input)).toBe("Предмет · Дуже рідкісний");
    expect(facts(input).map((f) => f.value)).toEqual(["Дивовижний предмет", "Дуже рідкісний", "Так"]);
  });

  it("a subclass of the author's own class names no raw id", () => {
    const input = { category: "subclass", data: { class: "homebrew/class/hb-k3x9q2m7pa", level: 3 }, mechanics: null };

    expect(facts(input)[0]).toEqual({ label: "Клас", value: "Клас автора (homebrew)" });
  });

  it("a class draft: the hit die, the saves and «Не заклинач» for none", () => {
    const input = { category: "class", data: {}, mechanics: { hit_die: 10, saving_throws: ["con", "wis"], caster_progression: "none" } };

    expect(facts(input).map((f) => f.value)).toEqual(["к10", "Тіл, Мдр", "Немає"]);
  });
});

describe("Card", () => {
  it("shows the title, facts as lines, the text and the footer with the author and version", () => {
    render(
      <Card
        compendium={{
          category: "spell",
          name_uk: "Іскристий ланцюг",
          name_en: "Sparking Chain",
          text_uk: "Перший абзац.\n\nДругий абзац.",
          data: { level: 2, school: "evocation" },
        }}
        mechanics={null}
        author="Ігор"
        version={3}
      />,
    );

    expect(screen.getByRole("heading", { level: 2, name: "Іскристий ланцюг" })).toBeInTheDocument();
    expect(screen.getByText("Sparking Chain")).toBeInTheDocument();
    const term = screen.getByText("Школа");
    expect(term.closest("div")).toHaveTextContent("Втілення");
    expect(screen.getByText("Перший абзац.")).toBeInTheDocument();
    expect(screen.getByText("Другий абзац.")).toBeInTheDocument();
    expect(within(screen.getByRole("article")).getByText("homebrew.voronin.app · Ігор · v3")).toBeInTheDocument();
  });

  it("a draft with no name says so instead of an empty title", () => {
    render(<Card compendium={{ category: "feat", name_uk: "", text_uk: "", data: {} }} mechanics={null} author={null} version={null} />);

    expect(screen.getByRole("heading", { name: "Без назви" })).toBeInTheDocument();
  });
});
