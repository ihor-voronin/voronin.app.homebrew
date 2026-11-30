import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ME, NOT_SIGNED_IN, stubApi } from "../test/api";
import { renderAt } from "../test/render";
import { Header } from "./Header";
import { nav } from "./navigation";

describe("Header", () => {
  it("shows «Увійти» without a session", async () => {
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    renderAt(<Header />, "/library");

    const signIn = await screen.findByRole("link", { name: "Увійти" });
    expect(signIn).toHaveAttribute("href", "/api/v1/auth/login?return_to=%2Flibrary");
    expect(screen.queryByRole("button", { name: "Вийти" })).not.toBeInTheDocument();
  });

  it("shows the name and «Вийти» with a session", async () => {
    stubApi({ "GET /api/v1/me": { status: 200, body: ME } });
    renderAt(<Header />);

    expect(await screen.findByText("Ігор")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Вийти" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Увійти" })).not.toBeInTheDocument();
  });

  it("draws the avatar from initials, never the account's third-party picture", async () => {
    stubApi({
      "GET /api/v1/me": { status: 200, body: { ...ME, picture: "https://lh3.googleusercontent.com/a/photo" } },
    });
    const { container } = renderAt(<Header />);

    const avatar = await screen.findByRole("img", { name: "Ігор" });
    expect(avatar).toHaveTextContent("І");
    expect(avatar.querySelector("img")).toBeNull();
    expect(container.innerHTML).not.toContain("googleusercontent");
  });

  it("has the homebrew mark and the sections «Моє homebrew» and «Новий запис»", async () => {
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    renderAt(<Header />, "/new");

    expect(await screen.findByRole("link", { name: "Увійти" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^homebrew\s?\.voronin\.app$/ })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "Моє homebrew" })).toHaveAttribute("href", "/library");
    const current = screen.getByRole("link", { name: "Новий запис" });
    expect(current).toHaveAttribute("href", "/new");
    expect(current).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Моє homebrew" })).not.toHaveAttribute("aria-current");
  });

  it("has «Каталог» in the nav, current on /catalog", async () => {
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    renderAt(<Header />, "/catalog?q=вогонь");

    const link = await screen.findByRole("link", { name: "Каталог" });
    expect(link).toHaveAttribute("href", "/catalog");
    expect(link).toHaveAttribute("aria-current", "page");
  });

  it("«Вийти» ends the session and goes where id.voronin.app says", async () => {
    const goto = vi.spyOn(nav, "goto").mockImplementation(() => undefined);
    const fetchMock = stubApi({
      "GET /api/v1/me": { status: 200, body: ME },
      "POST /api/v1/auth/logout": { status: 200, body: { redirect: "https://id.example/end" } },
    });
    renderAt(<Header />);

    await userEvent.click(await screen.findByRole("button", { name: "Вийти" }));

    await vi.waitFor(() => expect(goto).toHaveBeenCalledWith("https://id.example/end"));
    const posted = fetchMock.mock.calls.some(
      ([url, init]) => String(url) === "/api/v1/auth/logout" && (init as RequestInit | undefined)?.method === "POST",
    );
    expect(posted).toBe(true);
  });

  it("keeps the account beside the mark and the sections in their own nav (the phone layout hangs on this)", async () => {
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    const { container } = renderAt(<Header />, "/library");
    await screen.findByRole("link", { name: "Увійти" });

    const header = container.querySelector("header.vo-header") as HTMLElement;
    const children = Array.from(header.children).map((child) => child.className);
    expect(children).toEqual(["vo-header-brand", "vo-nav", "vo-header-end"]);
    expect(header.querySelector(".vo-nav")).not.toContainElement(screen.getByRole("link", { name: "Увійти" }));
  });
});
