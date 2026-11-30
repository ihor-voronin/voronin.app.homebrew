import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { initAnalytics } from "../analytics";
import { NOT_SIGNED_IN, stubApi } from "../test/api";
import { grantConsent, gtagEvents, queue } from "../test/gtag";
import { renderAt } from "../test/render";
import { App } from "./App";

describe("App routes", () => {
  it.each([
    ["/", "Власне homebrew для D&D 5e"],
    ["/library", "Моє homebrew"],
    ["/new", "Новий запис"],
  ])("%s", async (path, heading) => {
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    renderAt(<App />, path);

    expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeInTheDocument();
  });

  it.each(["/kb/spells/fireball", "/print?ids=hb-aaaaaaaaaa"])("%s is the 404 inside the app", async (path) => {
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    renderAt(<App />, path);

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

describe("page views (GA4, only after consent)", () => {
  const views = () => gtagEvents().map(([name, params]) => [name, params?.page_location]);
  const origin = () => window.location.origin;

  it("a client-side move sends a page view with the templated location, once the visitor agreed", async () => {
    grantConsent();
    initAnalytics();
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    renderAt(<App />, "/");
    await screen.findByRole("heading", { level: 1, name: "Власне homebrew для D&D 5e" });
    expect(views()).toEqual([]); // the first page view is consent.js's own

    await userEvent.click(screen.getAllByRole("link", { name: "Моє homebrew" })[0]);

    await screen.findByRole("heading", { level: 1, name: "Моє homebrew" });
    expect(views()).toEqual([["page_view", `${origin()}/library`]]);
  });

  it.each([
    ["/e/hb-abcdefghij/edit", "/e/[id]/edit"],
    ["/e/hb-abcdefghij", "/e/[id]"],
    ["/nope", "/[other]"],
  ])("%s is reported as %s, never with the real id", async (path, expected) => {
    grantConsent();
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    renderAt(<App />, path);
    await screen.findByRole("link", { name: "Увійти" });

    expect(views()).toEqual([["page_view", `${origin()}${expected}`]]);
    expect(JSON.stringify(queue())).not.toMatch(/hb-[a-z2-7]{10}/);
  });

  it("sends nothing before consent, but keeps the location current for consent.js", async () => {
    grantConsent(null);
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    renderAt(<App />, "/library");
    await screen.findByRole("link", { name: "Увійти" });

    expect(gtagEvents()).toEqual([]);
    expect(queue().at(-1)).toEqual([
      "set",
      expect.objectContaining({ page_location: `${origin()}/library`, page_path: "/library" }),
    ]);
  });
});

describe("the footer", () => {
  it("has «Налаштування cookies» (data-consent-open) when the consent script is on the page", async () => {
    const script = document.createElement("script");
    script.dataset.ga = "G-TEST123";
    document.head.append(script);
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    renderAt(<App />, "/");

    const button = await screen.findByRole("button", { name: "Налаштування cookies" });
    expect(button).toHaveAttribute("data-consent-open");
    expect(button.closest("footer")).not.toBeNull();
  });

  it("has no such button without analytics: there is no banner to reopen", async () => {
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    renderAt(<App />, "/");

    await screen.findByRole("link", { name: "Увійти" });
    expect(screen.queryByRole("button", { name: "Налаштування cookies" })).not.toBeInTheDocument();
  });
});
