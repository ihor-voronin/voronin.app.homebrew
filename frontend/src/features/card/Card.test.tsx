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

const LABELS = { common: "спільна", elvish: "ельфійська" };
const LANGUAGES = {
  languages: ["common", "elvish", "старе наріччя"],
  languages_custom: [{ name_en: "Auran", name_uk: "ауранська" }],
  languages_any_standard: 1,
  languages_custom_any: [{ count: 2, text_uk: "мертві мови" }],
};

describe("«Мови»: the same line as the PNG card", () => {
  it("a species and a background: dnd's keys by dnd's labels, own languages, then the picks", () => {
    for (const [category, data, labels] of [
      ["species", { size: "medium", speed: 30 }, ["Розмір", "Швидкість", "Мови"]],
      ["background", { feature: "Свій у порту" }, ["Особливість", "Мови"]],
    ] as const) {
      const rows = facts({ category, data, mechanics: LANGUAGES, languageLabels: LABELS });

      expect(rows.map((row) => row.label)).toEqual(labels);
      expect(rows.at(-1)?.value).toBe("Спільна, ельфійська, старе наріччя, ауранська, 1 на вибір, 2: мертві мови");
    }
  });

  it("a subspecies too; a pick without its hint is a plain choice", () => {
    const subspecies = { category: "species", data: { subrace_of: "halfling" }, mechanics: { languages: ["common"], languages_any_standard: 2 } };
    const background = { category: "background", data: {}, mechanics: { languages_custom_any: [{ count: 1, text_uk: " " }] } };

    expect(facts({ ...subspecies, languageLabels: LABELS })).toEqual([{ label: "Мови", value: "Спільна, 2 на вибір" }]);
    expect(facts(background)).toEqual([{ label: "Мови", value: "1 на вибір" }]);
  });

  it("no languages, or only what a record should never hold: no line", () => {
    for (const mechanics of [
      null,
      {},
      { languages: [], languages_any_standard: 0, languages_custom: [], languages_custom_any: [] },
      { languages: [null, ""], languages_any_standard: true, languages_custom: ["Auran", { name_uk: " " }] },
      { languages: "common", languages_custom_any: [{ count: 0, text_uk: "будь-які" }, "дві"] },
    ]) {
      expect(facts({ category: "species", data: {}, mechanics }).map((row) => row.label)).not.toContain("Мови");
    }
  });

  it("waits for dnd's labels (null) instead of showing a raw key; without them at all, keys as they are", () => {
    const input = { category: "species", data: {}, mechanics: { languages: ["common"] } };

    expect(facts({ ...input, languageLabels: null })).toEqual([]);
    expect(facts(input)).toEqual([{ label: "Мови", value: "Common" }]);
  });

  it("a stray string named like an object's own property is shown as it is", () => {
    const input = { category: "species", data: {}, mechanics: { languages: ["toString", "common"] }, languageLabels: LABELS };

    expect(facts(input)).toEqual([{ label: "Мови", value: "ToString, спільна" }]);
  });

  it("other kinds never say languages", () => {
    expect(facts({ category: "feat", data: {}, mechanics: LANGUAGES, languageLabels: LABELS })).toEqual([]);
  });
});

describe("Card", () => {
  it("shows «Мови» of a species with the labels it is given", () => {
    render(
      <Card
        compendium={{ category: "species", name_uk: "Морозянин", text_uk: "", data: { size: "medium" } }}
        mechanics={{ languages: ["common"], languages_any_standard: 1 }}
        languageLabels={LABELS}
        author={null}
        version={1}
      />,
    );

    expect(screen.getByText("Мови").closest("div")).toHaveTextContent("Спільна, 1 на вибір");
  });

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

  it("shows the author's markdown: bold, italic, lists, a table in its own scrolling box, a quote, link text", () => {
    const text = [
      "**Збільшення характеристик.** +1 до *Мудрості*.",
      "#### Зв’язки",
      "|К10|Зв’язок|\n|---|---|\n|1|**Наставник**.|\n|2||",
      "- перший\n- другий",
      "1. раз\n2. два",
      "> _Порада._",
      "Див. [тихий спочинок](https://api.open5e.com/spells/gentle-repose).",
    ].join("\n\n");
    const { container } = render(
      <Card compendium={{ category: "background", name_uk: "Послушник", text_uk: text, data: {} }} mechanics={null} author={null} version={1} />,
    );
    const body = container.querySelector(".hb-card-text") as HTMLElement;

    expect(within(body).getByText("Збільшення характеристик.").tagName).toBe("STRONG");
    expect(within(body).getByText("Мудрості").tagName).toBe("EM");
    expect(within(body).getByRole("heading", { level: 3, name: "Зв’язки" })).toHaveClass("hb-card-h3");
    const table = within(body).getByRole("table");
    expect(table.parentElement).toHaveClass("hb-card-table");
    expect(within(table).getAllByRole("columnheader").map((cell) => cell.textContent)).toEqual(["К10", "Зв’язок"]);
    expect(within(table).getAllByRole("row").map((row) => [...row.children].map((cell) => cell.textContent))).toEqual([
      ["К10", "Зв’язок"],
      ["1", "Наставник."],
      ["2", ""],
    ]);
    expect(within(table).getByText("Наставник").tagName).toBe("STRONG");
    const [bullets, numbers] = within(body).getAllByRole("list");
    expect(bullets.tagName).toBe("UL");
    expect(within(bullets).getAllByRole("listitem").map((item) => item.textContent)).toEqual(["перший", "другий"]);
    expect(numbers.tagName).toBe("OL");
    expect(numbers).toHaveAttribute("start", "1");
    expect(within(body).getByText("Порада.").closest("blockquote")).toHaveClass("hb-card-quote");
    expect(within(body).getByText("Див. тихий спочинок.").tagName).toBe("P");
    expect(body.querySelector("a")).toBeNull();
    expect(body.textContent).not.toMatch(/\*|\||\]\(/);
  });

  it("a quote 8 000 levels deep renders as one quote", () => {
    const { container } = render(
      <Card compendium={{ category: "feat", name_uk: "Дар", text_uk: ">".repeat(8000) + " x", data: {} }} mechanics={null} author={null} version={1} />,
    );

    expect(container.querySelectorAll("blockquote")).toHaveLength(1);
    expect(container.querySelector("blockquote")).toHaveTextContent("x");
  });

  it("emphasis about 5 000 levels deep mounts and unmounts: past 8 levels its text is plain", () => {
    const text = "*".repeat(9990) + "слово" + "*".repeat(9990) + " і далі";
    const { container, unmount } = render(
      <Card compendium={{ category: "feat", name_uk: "Дар", text_uk: text, data: {} }} mechanics={null} author={null} version={1} />,
    );
    const body = container.querySelector(".hb-card-text") as HTMLElement;

    expect(body.textContent).toBe("слово і далі");
    expect(body.querySelectorAll("strong, em").length).toBe(8);
    expect(() => unmount()).not.toThrow();
  });

  it("a few levels of emphasis keep their tags", () => {
    const { container } = render(
      <Card compendium={{ category: "feat", name_uk: "Дар", text_uk: "***a** b*", data: {} }} mechanics={null} author={null} version={1} />,
    );

    expect(container.querySelector(".hb-card-text em > strong")).toHaveTextContent("a");
  });

  it("markup in the text stays visible text, never HTML", () => {
    const text = "<script>alert(1)</script> <b>жирний</b> 2 * 3 * 4 **без пари";
    const { container } = render(
      <Card compendium={{ category: "feat", name_uk: "Дар", text_uk: text, data: {} }} mechanics={null} author={null} version={1} />,
    );
    const body = container.querySelector(".hb-card-text") as HTMLElement;

    expect(body.querySelector("script, b")).toBeNull();
    expect(body.textContent).toBe(text);
  });

  it("a draft with no name says so instead of an empty title", () => {
    render(<Card compendium={{ category: "feat", name_uk: "", text_uk: "", data: {} }} mechanics={null} author={null} version={null} />);

    expect(screen.getByRole("heading", { name: "Без назви" })).toBeInTheDocument();
  });
});
