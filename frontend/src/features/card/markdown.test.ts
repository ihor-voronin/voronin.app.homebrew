import { describe, expect, it } from "vitest";

import { parseInline, parseMarkdown } from "./markdown";

describe("parseInline", () => {
  it("bold, italic and bold italic, with either marker", () => {
    expect(parseInline("**Сила.** і __спритність__")).toEqual([
      { kind: "strong", children: ["Сила."] },
      " і ",
      { kind: "strong", children: ["спритність"] },
    ]);
    expect(parseInline("*курсив* і _теж_")).toEqual([
      { kind: "em", children: ["курсив"] },
      " і ",
      { kind: "em", children: ["теж"] },
    ]);
    expect(parseInline("***Обидва.*** далі")).toEqual([
      { kind: "em", children: [{ kind: "strong", children: ["Обидва."] }] },
      " далі",
    ]);
  });

  it("emphasis inside bold and bold inside a sentence", () => {
    expect(parseInline("Ви **маєте *перевагу*** на кидок.")).toEqual([
      "Ви ",
      { kind: "strong", children: ["маєте ", { kind: "em", children: ["перевагу"] }] },
      " на кидок.",
    ]);
  });

  it("unclosed or stray markers stay as typed: no text is swallowed", () => {
    for (const text of ["2 * 3 * 4", "**без пари", "snake_case_name", "a ** b", "*", "__", "кінець*", "2 * 3 _ x"]) {
      expect(parseInline(text)).toEqual([text]);
    }
    expect(parseInline("**Сила** і **без пари")).toEqual([{ kind: "strong", children: ["Сила"] }, " і **без пари"]);
  });

  it("an underscore inside a word is not emphasis, an asterisk is", () => {
    expect(parseInline("my_var_name і _курсив_")).toEqual(["my_var_name і ", { kind: "em", children: ["курсив"] }]);
    expect(parseInline("пів*сло*ва")).toEqual(["пів", { kind: "em", children: ["сло"] }, "ва"]);
  });

  it("links and images as their text only; inline code as plain text", () => {
    expect(parseInline("ефект [тихого спочинку](https://api.open5e.com/spells/gentle-repose).")).toEqual([
      "ефект тихого спочинку.",
    ]);
    expect(parseInline("**[виявлення магії](https://api.open5e.com/spells/detect-magic)**")).toEqual([
      { kind: "strong", children: ["виявлення магії"] },
    ]);
    expect(parseInline("![карта](https://example.com/a.png) і `**код**`")).toEqual(["карта і **код**"]);
    expect(parseInline("[Опис не надано] і `без пари")).toEqual(["[Опис не надано] і `без пари"]);
  });

  it("markup is text, never HTML", () => {
    expect(parseInline("<script>alert(1)</script> <b>жирний</b>")).toEqual(["<script>alert(1)</script> <b>жирний</b>"]);
  });

  it("a backslash keeps a marker as text", () => {
    expect(parseInline("\\*не курсив\\*")).toEqual(["*не курсив*"]);
  });

  it("emphasis may span a line break of the paragraph", () => {
    expect(parseInline("**перший\nдругий**")).toEqual([{ kind: "strong", children: ["перший\nдругий"] }]);
  });
});

describe("parseMarkdown", () => {
  it("paragraphs keep their single line breaks; `#` lines are headings", () => {
    expect(parseMarkdown("Перший\nрядок.\n\n#### Зв’язки\nДругий абзац.")).toEqual([
      { kind: "paragraph", content: ["Перший\nрядок."] },
      { kind: "heading", content: ["Зв’язки"] },
      { kind: "paragraph", content: ["Другий абзац."] },
    ]);
  });

  it("bullet lists with any marker, indented or loose, and the line that goes on", () => {
    expect(parseMarkdown("Вступ:\n- перший\n* другий\n  ще рядок\n\n + третій\n\nКінець.")).toEqual([
      { kind: "paragraph", content: ["Вступ:"] },
      { kind: "list", ordered: false, start: 1, items: [["перший"], ["другий\nще рядок"], ["третій"]] },
      { kind: "paragraph", content: ["Кінець."] },
    ]);
  });

  it("a line right after an item that is not indented is a paragraph of its own (as the imported texts mean it)", () => {
    expect(parseMarkdown("* поле;\n* сад.\nЖиві істоти відпочивають.")).toEqual([
      { kind: "list", ordered: false, start: 1, items: [["поле;"], ["сад."]] },
      { kind: "paragraph", content: ["Живі істоти відпочивають."] },
    ]);
  });

  it("numbered lists keep their first number", () => {
    expect(parseMarkdown("3. **Три**\n4. чотири\n- окремий")).toEqual([
      { kind: "list", ordered: true, start: 3, items: [[{ kind: "strong", children: ["Три"] }], ["чотири"]] },
      { kind: "list", ordered: false, start: 1, items: [["окремий"]] },
    ]);
  });

  it("a rule of `* * *` is a rule, not a list", () => {
    expect(parseMarkdown("Над.\n\n* * *\n\nПід.")).toEqual([
      { kind: "paragraph", content: ["Над."] },
      { kind: "rule" },
      { kind: "paragraph", content: ["Під."] },
    ]);
  });

  it("a pipe table: header, separator (colons ignored), rows with empty and missing cells", () => {
    const source = "**Зв’язок:**\n\n|К10| **Зв’язок** |\n|:---|---:|\n|1|Наставник.|\n| 2 | |\n|3|\n\nПісля.";

    expect(parseMarkdown(source)).toEqual([
      { kind: "paragraph", content: [{ kind: "strong", children: ["Зв’язок:"] }] },
      {
        kind: "table",
        header: [["К10"], [{ kind: "strong", children: ["Зв’язок"] }]],
        rows: [
          [["1"], ["Наставник."]],
          [["2"], []],
          [["3"], []],
        ],
      },
      { kind: "paragraph", content: ["Після."] },
    ]);
  });

  it("a row with more cells than the header keeps them", () => {
    const [table] = parseMarkdown("| a | b |\n|---|---|\n| 1 | 2 | 3 |");

    expect(table).toEqual({ kind: "table", header: [["a"], ["b"]], rows: [[["1"], ["2"], ["3"]]] });
  });

  it.each([
    ["# a | b", { kind: "heading", content: ["a | b"] }],
    ["- a | b", { kind: "list", ordered: false, start: 1, items: [["a | b"]] }],
    ["1. a | b", { kind: "list", ordered: true, start: 1, items: [["a | b"]] }],
    ["> a | b", { kind: "quote", blocks: [{ kind: "paragraph", content: ["a | b"] }] }],
  ])("%s over a separator is that block, then a plain line (the PNG reads it the same)", (first, block) => {
    expect(parseMarkdown(`${first}\n|---|---|`)).toEqual([block, { kind: "paragraph", content: ["|---|---|"] }]);
  });

  it("a separator-looking line after the header's own is a row of dashes", () => {
    const [table] = parseMarkdown("a | b\n|---|---|\n|---|---|\n1 | 2");

    expect(table).toEqual({
      kind: "table",
      header: [["a"], ["b"]],
      rows: [
        [["---"], ["---"]],
        [["1"], ["2"]],
      ],
    });
  });

  it("a quote line ends a table, and a glued header is split within one quote stretch only", () => {
    expect(parseMarkdown("a | b\n|---|---|\n> 1 | 2")).toEqual([
      { kind: "table", header: [["a"], ["b"]], rows: [] },
      { kind: "quote", blocks: [{ kind: "paragraph", content: ["1 | 2"] }] },
    ]);
    expect(parseMarkdown("> text | a | b\n|---|---|\n| 1 | 2 |")).toEqual([
      { kind: "quote", blocks: [{ kind: "paragraph", content: ["text | a | b"] }] },
      { kind: "paragraph", content: ["|---|---|\n| 1 | 2 |"] },
    ]);
  });

  it("a header without the outer pipes is a header", () => {
    const [table] = parseMarkdown("Рівень жерця | Закляття |\n|---|---|\n| 1 | світло |");

    expect(table).toEqual({ kind: "table", header: [["Рівень жерця"], ["Закляття"]], rows: [[["1"], ["світло"]]] });
  });

  it("a header glued to the paragraph before it is split off (vom-016)", () => {
    const source = "Перших 24 годин. | Істота | Час |\n| --- | --- |\n| Грифон | 6 годин |";

    expect(parseMarkdown(source)).toEqual([
      { kind: "paragraph", content: ["Перших 24 годин."] },
      { kind: "table", header: [["Істота"], ["Час"]], rows: [[["Грифон"], ["6 годин"]]] },
    ]);
  });

  it("a glued paragraph with its own `|`: the split is where the rest has the separator's cells", () => {
    const source = "Ціна: 1 | 2 золоті. | d6 | Слиз |\n|---|---|\n| 1 | Діпса |";

    expect(parseMarkdown(source)).toEqual([
      { kind: "paragraph", content: ["Ціна: 1 | 2 золоті."] },
      { kind: "table", header: [["d6"], ["Слиз"]], rows: [[["1"], ["Діпса"]]] },
    ]);
  });

  it("the last row of a table glued to the next table's header (vom-003): two tables, no cell lost", () => {
    const source = "| d4 | Ефект |\n|---|---|\n| 1 | Сон | | d6 | Слиз | ПН |\n|---|---|---|\n| 1 | Діпса | 1/4 |";

    expect(parseMarkdown(source)).toEqual([
      { kind: "table", header: [["d4"], ["Ефект"]], rows: [[["1"], ["Сон"]]] },
      { kind: "table", header: [["d6"], ["Слиз"], ["ПН"]], rows: [[["1"], ["Діпса"], ["1/4"]]] },
    ]);
  });

  it("when no split gives the separator's cells, the lines stay text", () => {
    const source = "Текст | один |\n|---|---|---|";

    expect(parseMarkdown(source)).toEqual([{ kind: "paragraph", content: ["Текст | один |\n|---|---|---|"] }]);
  });

  it("a block quote holds blocks of its own", () => {
    expect(parseMarkdown("> # _Приклади_\n>\n> Перший.\n> Другий.\n\nПоза.")).toEqual([
      {
        kind: "quote",
        blocks: [
          { kind: "heading", content: [{ kind: "em", children: ["Приклади"] }] },
          { kind: "paragraph", content: ["Перший.\nДругий."] },
        ],
      },
      { kind: "paragraph", content: ["Поза."] },
    ]);
  });

  it("an empty text has no blocks; CRLF is a line break", () => {
    expect(parseMarkdown("")).toEqual([]);
    expect(parseMarkdown("  \n\n")).toEqual([]);
    expect(parseMarkdown("а\r\nб")).toEqual([{ kind: "paragraph", content: ["а\nб"] }]);
  });

  it("nested quotes read as one quote, however deep: no recursion per level", () => {
    expect(parseMarkdown("> a\n>> b\n> > c")).toEqual([{ kind: "quote", blocks: [{ kind: "paragraph", content: ["a\nb\nc"] }] }]);
    expect(parseMarkdown(">".repeat(8000) + " x")).toEqual([{ kind: "quote", blocks: [{ kind: "paragraph", content: ["x"] }] }]);
  });

  it("a list item with no text shows nothing; a numbered list starts at its first item with text", () => {
    expect(parseMarkdown("- \n- пункт\n\n1. \n2. два\n3. три")).toEqual([
      { kind: "list", ordered: false, start: 1, items: [["пункт"]] },
      { kind: "list", ordered: true, start: 2, items: [["два"], ["три"]] },
    ]);
    expect(parseMarkdown("- \n* ")).toEqual([]);
  });

  it("crafted long texts parse in near linear time (90 k characters: quadratic took ~10 s)", () => {
    for (const text of ["a* ".repeat(30_000), "a_ ".repeat(30_000), "*a ".repeat(30_000), "*a a* **b ".repeat(9_000)]) {
      const started = performance.now();
      parseInline(text);
      expect(performance.now() - started).toBeLessThan(2_000);
    }
    const started = performance.now();
    const [paragraph, table] = parseMarkdown("x |".repeat(30_000) + "\n|---|---|");
    expect(performance.now() - started).toBeLessThan(2_000);
    expect(paragraph.kind).toBe("paragraph");
    expect(table).toEqual({ kind: "table", header: [["x"], ["x"]], rows: [] });
  });
});
