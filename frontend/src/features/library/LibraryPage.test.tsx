import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { ME, NOT_SIGNED_IN, stubApi } from "../../test/api";
import { libraryItem, mine } from "../../test/fixtures";
import { renderAt } from "../../test/render";
import { LibraryPage } from "./LibraryPage";

const MINE = [
  mine({ id: "hb-aaaaaaaaaa", name_uk: "Іскристий ланцюг", state: "published" }),
  mine({ id: "hb-bbbbbbbbbb", name_uk: "Чернетка вогню", state: "unpublished", latest_version: 0 }),
  mine({ id: "hb-cccccccccc", category: "item", name_uk: "Компас блукальця", state: "published" }),
];
const LIBRARY = [
  libraryItem({ id: "hb-aaaaaaaaaa", name_uk: "Іскристий ланцюг", origin: "created" }),
  libraryItem({ id: "hb-dddddddddd", name_uk: "Чужий вогонь", origin: "saved" }),
  libraryItem({ id: "hb-eeeeeeeeee", category: "item", name_uk: null, origin: "saved", available: false }),
];

function signedIn(entries = MINE, items = LIBRARY) {
  stubApi({
    "GET /api/v1/me": { status: 200, body: ME },
    "GET /api/v1/mine": { status: 200, body: { entries } },
    "GET /api/v1/library/me": { status: 200, body: { items } },
  });
}

describe("LibraryPage", () => {
  it("shows tabs by kind with counts, the «Створені» / «Збережені» chips, and greys unavailable items", async () => {
    signedIn();
    renderAt(<LibraryPage />, "/library");

    const spells = await screen.findByRole("tab", { name: /Закляття/ });
    expect(spells).toHaveTextContent("3");
    expect(screen.getByRole("tab", { name: /Предмети/ })).toHaveTextContent("2");
    expect(screen.getByRole("tab", { name: /Риси/ })).toHaveTextContent("0");

    // The merged list: own published + own draft + one saved; the created copy in /library/me is not repeated.
    const rows = within(screen.getByRole("tabpanel")).getAllByRole("listitem");
    expect(rows).toHaveLength(3);
    expect(screen.getByRole("link", { name: /Іскристий ланцюг/ })).toHaveAttribute("href", "/e/hb-aaaaaaaaaa");
    expect(screen.getByRole("link", { name: /Чернетка вогню/ })).toHaveAttribute("href", "/e/hb-bbbbbbbbbb/edit");
    expect(screen.getByText("Чернетка")).toBeInTheDocument();
    expect(screen.getByText("Опубліковано")).toBeInTheDocument();

    const created = screen.getByRole("button", { name: "Створені" });
    const saved = screen.getByRole("button", { name: "Збережені" });
    expect(created).toHaveAttribute("aria-pressed", "true");
    expect(saved).toHaveAttribute("aria-pressed", "true");

    await userEvent.click(created);
    expect(created).toHaveAttribute("aria-pressed", "false");
    expect(screen.queryByRole("link", { name: /Іскристий ланцюг/ })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Чужий вогонь/ })).toHaveAttribute("href", "/e/hb-dddddddddd");
    expect(screen.getByRole("tab", { name: /Закляття/ })).toHaveTextContent("1");

    // The unavailable saved item (an item) is greyed, says so and does not link.
    await userEvent.click(screen.getByRole("tab", { name: /Предмети/ }));
    const row = screen.getByText("Недоступний").closest("li");
    expect(row).not.toBeNull();
    expect(row).toHaveClass("app-row-muted");
    expect(within(row as HTMLElement).queryByRole("link")).not.toBeInTheDocument();
  });

  it("moves between the kind tabs with the arrow keys, Home and End, and links tabs and panel", async () => {
    signedIn();
    renderAt(<LibraryPage />, "/library");

    const spells = await screen.findByRole("tab", { name: /Закляття/ });
    const items = screen.getByRole("tab", { name: /Предмети/ });
    const panel = screen.getByRole("tabpanel");
    expect(spells).toHaveAttribute("aria-controls", panel.id);
    expect(panel).toHaveAttribute("aria-labelledby", spells.id);
    expect([spells.tabIndex, items.tabIndex]).toEqual([0, -1]);

    spells.focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(items).toHaveAttribute("aria-selected", "true");
    expect(items).toHaveFocus();
    expect([spells.tabIndex, items.tabIndex]).toEqual([-1, 0]);
    expect(within(screen.getByRole("tabpanel")).getByRole("link", { name: /Компас блукальця/ })).toBeInTheDocument();

    await userEvent.keyboard("{End}");
    expect(screen.getByRole("tab", { name: /Види/ })).toHaveFocus();
    await userEvent.keyboard("{Home}");
    expect(spells).toHaveFocus();
    await userEvent.keyboard("{ArrowLeft}"); // wraps round to the last
    expect(screen.getByRole("tab", { name: /Види/ })).toHaveAttribute("aria-selected", "true");
  });

  it("shows «Ще нічого не створено» with «Створити закляття» when the library is empty", async () => {
    signedIn([], []);
    renderAt(<LibraryPage />, "/library");

    expect(await screen.findByText("Ще нічого не створено")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Створити закляття" })).toHaveAttribute("href", "/new?kind=spell");
  });

  it("asks to sign in without a session", async () => {
    stubApi({
      "GET /api/v1/me": NOT_SIGNED_IN,
      "GET /api/v1/mine": NOT_SIGNED_IN,
      "GET /api/v1/library/me": NOT_SIGNED_IN,
    });
    renderAt(<LibraryPage />, "/library");

    const links = await screen.findAllByRole("link", { name: "Увійти" });
    expect(links.some((link) => link.getAttribute("href") === "/api/v1/auth/login?return_to=%2Flibrary")).toBe(true);
  });
});
