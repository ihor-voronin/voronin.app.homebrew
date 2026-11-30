/// <reference types="node" />
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { screen, within } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { stubApi } from "../../test/api";
import { PROBLEM, problemBody } from "../../test/fixtures";
import { repoPath } from "../../test/repo";
import { renderAt } from "../../test/render";
import { LicensesPage } from "./LicensesPage";

const VOM = `# Vault of Magic

- Документ Open5e: \`vom\`
- Видавець: Kobold Press (Open Design LLC)
- Звідки повідомлення: https://example.com/Document.json (поле \`copyright\`
  документа \`vom\`), перевірено 2026-11-30

## OGL Section 15

Vault of Magic. Copyright 2021 Open Design LLC; Authors Phillip Larwood.
`;
const OGL = `# OPEN GAME LICENSE Version 1.0a

Вступ українською.

1. Definitions: (a)"Contributors" means the copyright owners.

15. COPYRIGHT NOTICE

Open Game License v 1.0a Copyright 2000, Wizards of the Coast, Inc.

END OF LICENSE
`;

function licenses(over: object = {}) {
  return {
    documents: [
      { key: "vom", title: "Vault of Magic", markdown: VOM },
      { key: "a5e-ag", title: "Adventurer’s Guide", markdown: "# Adventurer’s Guide\n\nCC-BY attribution text.\n" },
    ],
    ogl: { key: "OGL-1.0a", title: "OPEN GAME LICENSE Version 1.0a", markdown: OGL },
    ...over,
  };
}

function open(body: unknown, path = "/licenses", status = 200) {
  stubApi({ "GET /api/v1/licenses": { status, body, contentType: status === 200 ? undefined : PROBLEM } });
  renderAt(
    <Routes>
      <Route path="/licenses" element={<LicensesPage />} />
    </Routes>,
    path,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
  document.title = "";
});

describe("LicensesPage", () => {
  it("lists every document under its key with its notice, then the full OGL text", async () => {
    open(licenses());

    await screen.findAllByRole("heading", { level: 2 });
    expect(screen.getByRole("heading", { level: 1, name: "Ліцензії" })).toBeInTheDocument();
    const vom = document.getElementById("vom")!;
    expect(within(vom).getByRole("heading", { level: 2, name: "Vault of Magic" })).toBeInTheDocument();
    expect(within(vom).getByRole("heading", { level: 3, name: "OGL Section 15" })).toBeInTheDocument();
    expect(vom).toHaveTextContent("Vault of Magic. Copyright 2021 Open Design LLC; Authors Phillip Larwood.");
    expect(within(vom).getAllByRole("listitem")).toHaveLength(3);
    expect(document.getElementById("a5e-ag")).toHaveTextContent("CC-BY attribution text.");
    const ogl = document.getElementById("OGL-1.0a")!;
    expect(within(ogl).getByRole("heading", { level: 2, name: "OPEN GAME LICENSE Version 1.0a" })).toBeInTheDocument();
    expect(ogl).toHaveTextContent("15. COPYRIGHT NOTICE");
    expect(ogl).toHaveTextContent("END OF LICENSE");
  });

  it("the document's own title heading is not printed twice", async () => {
    open(licenses());

    await screen.findAllByRole("heading", { level: 2 });
    expect(screen.getAllByRole("heading", { name: "Vault of Magic" })).toHaveLength(1);
  });

  it("renders the text as text: markup and links in a license are never HTML", async () => {
    const hostile = "# <img src=x onerror=alert(1)>\n\n<script>alert(1)</script> <b>bold</b> [x](javascript:alert(1))\n";
    open(licenses({ documents: [{ key: "evil", title: "<img src=x onerror=alert(1)>", markdown: hostile }] }));

    const section = await screen.findByRole("region", { name: /img src/ });
    expect(section).toHaveTextContent("<script>alert(1)</script> <b>bold</b> [x](javascript:alert(1))");
    expect(document.querySelector("script, img, b, a[href^='javascript']")).toBeNull();
  });

  it("scrolls to the document the address names", async () => {
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    open(licenses(), "/licenses#vom");

    await screen.findAllByRole("heading", { level: 2 });
    expect(scroll).toHaveBeenCalled();
    expect(scroll.mock.instances[0]).toBe(document.getElementById("vom"));
  });

  it("a fragment that is not valid percent-encoding does not break the page", async () => {
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    open(licenses(), "/licenses#%E0%A4%A");

    await screen.findAllByRole("heading", { level: 2 });
    expect(screen.getByRole("heading", { level: 1, name: "Ліцензії" })).toBeInTheDocument();
    expect(scroll).not.toHaveBeenCalled();
  });

  it("joins a paragraph's hard-wrapped lines and shows inline code as plain words", async () => {
    const wrapped = "# Book\n\nThe first line of a note\nthat goes on here, about `vom`.\n\n## `Heading` too\n";
    open(
      licenses({
        documents: [
          { key: "book", title: "Book", markdown: wrapped },
          { key: "vom", title: "Vault of Magic", markdown: VOM },
        ],
      }),
    );

    const section = await screen.findByRole("region", { name: "Book" });
    const [paragraph] = within(section).getAllByText(/first line/);
    expect(paragraph.tagName).toBe("P");
    expect(paragraph.textContent).toBe("The first line of a note that goes on here, about vom.");
    expect(within(section).getByRole("heading", { level: 3, name: "Heading too" })).toBeInTheDocument();
    expect(within(document.getElementById("vom")!).getAllByRole("listitem")[0]).toHaveTextContent(
      "Документ Open5e: vom",
    );
    expect(section.textContent).not.toContain("`");
  });

  it("sets the tab title", async () => {
    open(licenses());
    await screen.findAllByRole("heading", { level: 2 });
    expect(document.title).toBe("Ліцензії · homebrew.voronin.app");
  });

  it("shows a Notice when the texts cannot be loaded", async () => {
    open(problemBody(500, "internal", "Сервіс тимчасово недоступний"), "/licenses", 500);

    expect(await screen.findByRole("alert")).toHaveTextContent("Не вдалося завантажити ліцензії");
  });

  it("an empty answer says there are no open materials yet, not an empty page", async () => {
    open({ documents: [], ogl: null });

    expect(await screen.findByText(/Текстів ліцензій поки немає/)).toBeInTheDocument();
  });

  it("shows every license file of the repository, as the server would serve them", async () => {
    const directory = repoPath("translation/licenses");
    const files = readdirSync(directory).filter((name) => name.endsWith(".md"));
    const read = (name: string) => readFileSync(join(directory, name), "utf-8");
    const heading = (text: string) => /^#\s+(.+)$/m.exec(text)![1].trim();
    const documents = files
      .filter((name) => name !== "OGL-1.0a.md")
      .map((name) => ({ key: name.slice(0, -3), title: heading(read(name)), markdown: read(name) }));
    const ogl = { key: "OGL-1.0a", title: heading(read("OGL-1.0a.md")), markdown: read("OGL-1.0a.md") };
    open({ documents, ogl });

    await screen.findAllByRole("heading", { level: 2 });
    expect(documents.length).toBeGreaterThanOrEqual(9);
    for (const document_ of documents) {
      const section = document.getElementById(document_.key)!;
      expect(section, document_.key).not.toBeNull();
      expect(section).toHaveTextContent(document_.title);
      // its notice: the «OGL Section 15» or «Атрибуція (CC-BY-4.0)» part of the file, with the file's own text
      const notice = /^## (OGL Section 15|Атрибуція.*)$/m.exec(document_.markdown);
      expect(notice, document_.key).not.toBeNull();
      expect(within(section).getByRole("heading", { level: 3, name: notice![1] })).toBeInTheDocument();
    }
    const text = document.getElementById("OGL-1.0a")!.textContent!;
    expect(text).toContain("15. COPYRIGHT NOTICE");
    expect(text).toContain("END OF LICENSE");
    expect(text).toContain("Vault of Magic. Copyright 2021 Open Design LLC");
  });
});
