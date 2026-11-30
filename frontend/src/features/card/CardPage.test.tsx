import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { ME, NOT_SIGNED_IN, stubApi } from "../../test/api";
import { ID, PROBLEM, libraryItem, problemBody } from "../../test/fixtures";
import { renderAt } from "../../test/render";
import { CardPage } from "./CardPage";

const SPELL = {
  compendium: {
    category: "spell",
    name_uk: "Іскристий ланцюг",
    name_en: "Sparking Chain",
    text_uk: "Ланцюг іскор.",
    data: { level: 2, school: "evocation", casting_time: "1 дія" },
  },
  mechanics: null,
};

function entry(category: string, over: object = {}) {
  return {
    id: ID,
    category,
    author: { name: "Ігор", picture: null },
    visibility: "link",
    latest_version: 3,
    versions: [1, 2, 3],
    ...over,
  };
}

function renderCard(path = `/e/${ID}`) {
  renderAt(
    <Routes>
      <Route path="/e/:id" element={<CardPage />} />
    </Routes>,
    path,
  );
}

function open(routes: Parameters<typeof stubApi>[0]) {
  stubApi({ "GET /api/v1/me": NOT_SIGNED_IN, ...routes });
  renderCard();
}

describe("CardPage", () => {
  it("shows the latest version with the author, PNG, print and add-to-character actions", async () => {
    open({
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("spell") },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: SPELL },
    });

    expect(await screen.findByRole("heading", { level: 1, name: "Іскристий ланцюг" })).toBeInTheDocument();
    expect(screen.getAllByText(/Ігор/).length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "PNG" })).toHaveAttribute(
      "href",
      `/api/v1/entries/${ID}/versions/3/card.png`,
    );
    expect(screen.getByRole("link", { name: "Друк" })).toHaveAttribute("href", `/print?ids=${ID}`);
    expect(screen.getByRole("link", { name: "Додати до персонажа" })).toHaveAttribute(
      "href",
      `https://dnd.voronin.app/add?hb=${ID}@3`,
    );
    expect(screen.getByRole("button", { name: "Зберегти" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Редагувати" })).not.toBeInTheDocument();
  });

  it("builds its links from the server's id, not from the address (P11.1)", async () => {
    const typed = ID.toUpperCase();
    stubApi({
      "GET /api/v1/me": NOT_SIGNED_IN,
      [`GET /api/v1/entries/${typed}`]: { status: 200, body: entry("spell") },
      [`GET /api/v1/entries/${typed}/versions/3`]: { status: 200, body: SPELL },
    });
    renderCard(`/e/${typed}`);

    expect(await screen.findByRole("link", { name: "PNG" })).toHaveAttribute(
      "href",
      `/api/v1/entries/${ID}/versions/3/card.png`,
    );
    expect(screen.getByRole("link", { name: "Додати до персонажа" })).toHaveAttribute(
      "href",
      `https://dnd.voronin.app/add?hb=${ID}@3`,
    );
  });

  it("hides «Додати до персонажа» for classes", async () => {
    open({
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("class") },
      [`GET /api/v1/entries/${ID}/versions/3`]: {
        status: 200,
        body: { compendium: { ...SPELL.compendium, category: "class", data: {} }, mechanics: { hit_die: 8 } },
      },
    });

    await screen.findByRole("heading", { level: 1, name: "Іскристий ланцюг" });
    expect(screen.queryByRole("link", { name: "Додати до персонажа" })).not.toBeInTheDocument();
  });

  it("offers «Редагувати» to the author and no «Зберегти»", async () => {
    stubApi({
      "GET /api/v1/me": { status: 200, body: ME },
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("spell", { show_author: true }) },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: SPELL },
      "GET /api/v1/library/me": { status: 200, body: { items: [libraryItem({ id: ID, origin: "created" })] } },
    });
    renderCard();

    expect(await screen.findByRole("link", { name: "Редагувати" })).toHaveAttribute("href", `/e/${ID}/edit`);
    expect(screen.queryByRole("button", { name: "Зберегти" })).not.toBeInTheDocument();
  });

  it("shows a Notice for a missing or deleted entry", async () => {
    open({
      [`GET /api/v1/entries/${ID}`]: {
        status: 410,
        contentType: PROBLEM,
        body: problemBody(410, "gone", "Запис видалено", { detail: "Автор видалив цей запис." }),
      },
    });

    expect(await screen.findByRole("alert")).toHaveTextContent("Запис видалено");
  });
});
