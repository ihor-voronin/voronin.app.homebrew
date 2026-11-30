import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { initAnalytics } from "../analytics";
import { NOT_SIGNED_IN, stubApi } from "../test/api";
import { grantConsent, gtagEvents, pageConfigs, queue } from "../test/gtag";
import { renderAt } from "../test/render";
import { App } from "./App";

describe("App routes", () => {
  it.each([
    ["/", "Власне homebrew для D&D 5e"],
    ["/library", "Моє homebrew"],
    ["/new", "Новий запис"],
    ["/catalog", "Каталог"],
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

describe("page views (GA4, manual, only after consent)", () => {
  // each VoConsent.page() is a `config` with the template and title, then a bare page_view
  const views = () => pageConfigs();
  const origin = () => window.location.origin;

  it("the first render and each client-side move send one page view with the template and title", async () => {
    grantConsent();
    initAnalytics();
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    renderAt(<App />, "/");
    await screen.findByRole("heading", { level: 1, name: "Власне homebrew для D&D 5e" });
    expect(views()).toEqual([[`${origin()}/`, "homebrew"]]);

    await userEvent.click(screen.getAllByRole("link", { name: "Моє homebrew" })[0]);

    await screen.findByRole("heading", { level: 1, name: "Моє homebrew" });
    expect(views()).toEqual([
      [`${origin()}/`, "homebrew"],
      [`${origin()}/library`, "Бібліотека"],
    ]);
  });

  it.each([
    ["/e/hb-abcdefghij/edit", "/e/:id/edit", "Редактор"],
    ["/e/hb-abcdefghij", "/e/:id", "Картка"],
    ["/nope", "/:other", "homebrew"],
    ["/catalog", "/catalog", "Каталог"],
    ["/catalog?q=секрет&kind=spell&level=2&page=2", "/catalog", "Каталог"],
  ])("%s is reported as %s, never with the real id", async (path, expected, title) => {
    grantConsent();
    initAnalytics();
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    renderAt(<App />, path);
    await screen.findByRole("link", { name: "Увійти" });

    expect(views()).toEqual([[`${origin()}${expected}`, title]]);
    expect(JSON.stringify(queue())).not.toContain("секрет");
    expect(JSON.stringify(queue())).not.toMatch(/hb-[a-z2-7]{10}/);
  });

  it("sends nothing before consent, then the current route once the visitor agrees", async () => {
    const choose = grantConsent(null);
    initAnalytics();
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    renderAt(<App />, "/library");
    await screen.findByRole("link", { name: "Увійти" });
    expect(gtagEvents()).toEqual([]);

    act(() => choose("granted"));

    expect(views()).toEqual([[`${origin()}/library`, "Бібліотека"]]);
  });
});

describe("the footer", () => {
  it("links «Ліцензії» next to the brand's own links", async () => {
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    renderAt(<App />, "/");

    const footer = (await screen.findByRole("link", { name: "Ліцензії" })).closest("footer");
    expect(footer).not.toBeNull();
    expect(screen.getByRole("link", { name: "Ліцензії" })).toHaveAttribute("href", "/licenses");
    expect(screen.getByRole("link", { name: "Конфіденційність" })).toBeInTheDocument();
  });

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
