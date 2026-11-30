import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { NOT_SIGNED_IN, stubApi } from "../test/api";
import { renderAt } from "../test/render";
import { App } from "./App";

describe("App routes", () => {
  it.each([
    ["/", "Власне homebrew для D&D 5e"],
    ["/library", "Моє homebrew"],
    ["/new", "Новий запис"],
    ["/print?ids=hb-aaaaaaaaaa", "Друк карток"],
  ])("%s", async (path, heading) => {
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    renderAt(<App />, path);

    expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeInTheDocument();
  });

  it("an unknown path is the 404 inside the app", async () => {
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    renderAt(<App />, "/kb/spells/fireball");

    expect(await screen.findByRole("heading", { level: 1, name: "Такої сторінки немає" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "На головну" })).toHaveAttribute("href", "/");
  });

  it.each([
    ["expired", "Вхід тривав задовго — спробуйте ще раз."],
    ["failed", "Не вдалося увійти. Спробуйте ще раз."],
    ["cancelled", "Вхід скасовано."],
    ["unavailable", "id.voronin.app зараз недоступний. Спробуйте за хвилину."],
  ])("?login_error=%s shows a Notice", async (code, text) => {
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    renderAt(<App />, `/?login_error=${code}`);

    expect(await screen.findByRole("alert")).toHaveTextContent(text);
  });

  it("an unknown login_error code shows nothing", async () => {
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    renderAt(<App />, "/?login_error=whatever");

    await screen.findByRole("link", { name: "Увійти" });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

describe("page views", () => {
  function umami() {
    const mock = { track: vi.fn() };
    (window as { umami?: unknown }).umami = mock;
    return mock;
  }
  const urls = (mock: { track: ReturnType<typeof vi.fn> }) =>
    mock.track.mock.calls.map(([arg]) => (typeof arg === "function" ? arg({ url: "real" }).url : arg));

  it("reports the landing as /", async () => {
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    const mock = umami();
    renderAt(<App />, "/");
    await screen.findByRole("heading", { level: 1, name: "Власне homebrew для D&D 5e" });
    expect(urls(mock)).toEqual(["/"]);
  });

  it("a client-side move from the landing to /library sends no page view for /library", async () => {
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    const mock = umami();
    renderAt(<App />, "/");
    await screen.findByRole("heading", { level: 1, name: "Власне homebrew для D&D 5e" });

    await userEvent.click(screen.getAllByRole("link", { name: "Моє homebrew" })[0]);

    await screen.findByRole("heading", { level: 1, name: "Моє homebrew" });
    expect(urls(mock)).toEqual(["/"]);
  });

  it.each(["/library", "/new", "/e/hb-abcdefghij/edit", "/nope"])("%s sends no page view on arrival", async (path) => {
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    const mock = umami();
    renderAt(<App />, path);
    await screen.findByRole("link", { name: "Увійти" });
    expect(mock.track).not.toHaveBeenCalled();
  });
});
