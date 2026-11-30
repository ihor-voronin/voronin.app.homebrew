import { beforeEach, describe, expect, it, vi } from "vitest";

import { entryRoute, initAnalytics, pageView, screenOf, track } from "./analytics";
import { grantConsent as consent, pageConfigs, queue } from "./test/gtag";

const events = () => queue().filter((command) => command[0] === "event");
const custom = () => events().filter((command) => command[1] !== "page_view");
const views = () => events().filter((command) => command[1] === "page_view");
const origin = () => window.location.origin;

beforeEach(() => {
  initAnalytics();
});

/** The visitor had agreed before the page opened: consent.js's grant came before the app started. */
function agreed() {
  const choose = consent("granted");
  window.dataLayer = []; // the beforeEach listener already saw that grant: this is a fresh page
  initAnalytics();
  return choose;
}

describe("screenOf(): the template and the generic title of a route", () => {
  it.each([
    ["/", "/", "homebrew"],
    ["/library", "/library", "Бібліотека"],
    ["/library/", "/library", "Бібліотека"],
    ["/new", "/new", "Новий запис"],
    ["/catalog", "/catalog", "Каталог"],
    ["/licenses", "/licenses", "Ліцензії"],
    ["/licenses#vom", "/licenses", "Ліцензії"],
    ["/licenses/", "/licenses", "Ліцензії"],
    ["/catalog?q=вогонь&kind=spell&page=2", "/catalog", "Каталог"],
    ["/e/hb-abcdefghij", "/e/:id", "Картка"],
    ["/e/hb-abcdefghij/", "/e/:id", "Картка"],
    ["/e/hb-abcdefghij/edit", "/e/:id/edit", "Редактор"],
    ["/nope", "/:other", "homebrew"],
    ["/kb/spells/fireball", "/:other", "homebrew"],
    ["/api/v1/me", "/:other", "homebrew"],
    ["/e", "/:other", "homebrew"],
    ["/e/hb-abcdefghij/edit/x", "/:other", "homebrew"],
    ["/library?q=Спис#x", "/library", "Бібліотека"],
  ])("%s is reported as %s «%s»", (path, template, title) => {
    expect(screenOf(path)).toEqual({ template, title });
  });
});

describe("before consent", () => {
  it("sends nothing: no event, no page view, no config, no script", () => {
    consent(null);

    pageView("/library");
    track("entry_create", { kind: "spell" });

    expect(events()).toEqual([]);
    expect(queue().some((command) => command[0] === "config" || command[0] === "js")).toBe(false);
    expect(document.querySelector("script[src*='googletagmanager']")).toBeNull();
  });

  it("never touches the dataLayer and never defines window.gtag (consent.js reads it as «Google is loaded»)", () => {
    consent(null);
    pageView("/library");
    pageView("/e/hb-abcdefghij");
    track("library_add");
    expect(window.gtag).toBeUndefined();
    expect(window.dataLayer).toBeUndefined();
  });

  it("does not even call the helpers before the visitor agrees, or after a refusal", () => {
    consent("denied");
    const page = vi.spyOn(window.VoConsent!, "page");
    const event = vi.spyOn(window.VoConsent!, "event");
    pageView("/library");
    track("library_add");
    expect(page).not.toHaveBeenCalled();
    expect(event).not.toHaveBeenCalled();
    expect(events()).toEqual([]);
  });

  it("does nothing without consent.js at all (no GA id)", () => {
    expect(() => pageView("/new")).not.toThrow();
    expect(() => track("library_add")).not.toThrow();
    expect(events()).toEqual([]);
  });
});

describe("page views after the visitor agrees: VoConsent.page(template, title)", () => {
  it("calls the helper once per route with the table's template and title", () => {
    agreed();
    const page = vi.spyOn(window.VoConsent!, "page");

    for (const path of ["/", "/library", "/new", "/e/hb-abcdefghij", "/e/hb-abcdefghij/edit", "/nope"]) pageView(path);

    expect(page.mock.calls).toEqual([
      ["/", "homebrew"],
      ["/library", "Бібліотека"],
      ["/new", "Новий запис"],
      ["/e/:id", "Картка"],
      ["/e/:id/edit", "Редактор"],
      ["/:other", "homebrew"],
    ]);
  });

  it("the helper sets the defaults (config) and sends a bare page_view; the app adds no overrides of its own", () => {
    agreed();
    pageView("/e/hb-abcdefghij");
    track("entry_publish", { kind: "spell" });

    expect(pageConfigs()).toEqual([[`${origin()}/e/:id`, "Картка"]]);
    expect(views()).toEqual([["event", "page_view"]]);
    expect(custom()).toEqual([["event", "entry_publish", { kind: "spell" }]]);
  });

  it("does not repeat a page view for the route it is already on (StrictMode runs effects twice)", () => {
    agreed();
    pageView("/library");
    pageView("/library");
    pageView("/new");
    expect(views()).toHaveLength(2);
  });

  it("moving between two cards is two page views", () => {
    agreed();
    pageView("/e/hb-aaaaaaaaaa");
    pageView("/e/hb-bbbbbbbbbb");
    expect(views()).toHaveLength(2);
  });

  it("never lets a real id, a query, a hash or a title reach the queue", () => {
    agreed();
    document.title = "Мій Вогняний Спис — homebrew закляття для D&D 5e";

    pageView("/library?q=Спис");
    pageView("/e/hb-abcdefghij?name=secret#frag");
    pageView("/e/hb-abcdefghij/edit");
    pageView("/secret-page");
    track("entry_publish", { kind: "spell" });

    const text = JSON.stringify(queue());
    expect(text).not.toMatch(/hb-[a-z2-7]{10}/);
    expect(text).not.toContain("Спис");
    expect(text).not.toContain("secret");
    expect(text).not.toContain("frag");
    expect(text).not.toContain("?");
  });

  it("the grant itself sends no automatic page view (manual mode)", () => {
    agreed();
    expect(views()).toEqual([]);
  });

  it("stops again when the visitor takes it back", () => {
    const choose = agreed();
    choose("denied");
    pageView("/library");
    track("library_add");
    expect(events()).toEqual([]);
  });

  it("never lets a failing helper break the page", () => {
    agreed();
    window.VoConsent!.page = () => {
      throw new Error("blocked");
    };
    window.VoConsent!.event = () => {
      throw new Error("blocked");
    };
    expect(() => track("library_add")).not.toThrow();
    expect(() => pageView("/library")).not.toThrow();
  });
});

describe("the visitor agrees while on a route (vo:consent)", () => {
  it("reports the current route once, right after the grant", () => {
    const choose = consent(null);
    pageView("/e/hb-abcdefghij");
    expect(views()).toEqual([]);

    choose("granted");

    expect(pageConfigs()).toEqual([[`${origin()}/e/:id`, "Картка"]]);
    expect(views()).toHaveLength(1);
  });

  it("then sends one per route change", () => {
    const choose = consent(null);
    pageView("/library");
    choose("granted");
    pageView("/new");
    expect(pageConfigs().map(([location]) => location)).toEqual([`${origin()}/library`, `${origin()}/new`]);
  });

  it("a refusal sends nothing; a later grant sends the current route", () => {
    const choose = consent(null);
    pageView("/library");
    choose("denied");
    expect(events()).toEqual([]);
    choose("granted");
    expect(views()).toHaveLength(1);
  });

  it("a grant when the route was already reported does not report it twice", () => {
    const choose = agreed();
    pageView("/library");
    choose("granted");
    expect(views()).toHaveLength(1);
  });

  it("a stale refusal then a grant: no consent update is queued before consent.js's own default", () => {
    const choose = consent("denied");
    pageView("/library");
    choose("granted");

    const commands = queue().map((command) => (command[0] === "consent" ? `consent:${String(command[1])}` : command[0]));
    expect(commands).not.toContain("consent:update");
    expect(commands.indexOf("consent:default")).toBeGreaterThan(-1);
  });
});

describe("entryRoute()", () => {
  it("names the kind and the id of a card or editor route, nothing else", () => {
    expect(entryRoute("/e/hb-abcdefghij")).toEqual({ kind: "card", id: "hb-abcdefghij" });
    expect(entryRoute("/e/hb-abcdefghij/edit?x=1")).toEqual({ kind: "edit", id: "hb-abcdefghij" });
    expect(entryRoute("/library")).toBeNull();
    expect(entryRoute("/e/hb-abcdefghij/edit/x")).toBeNull();
  });
});

describe("events: VoConsent.event(name, params)", () => {
  it("are sent in snake_case with just their properties, after consent only", () => {
    const choose = consent(null);
    track("entry_create", { kind: "spell" });
    expect(events()).toEqual([]);

    choose("granted");
    expect(custom()).toEqual([]);
    const event = vi.spyOn(window.VoConsent!, "event");
    track("entry_create", { kind: "spell" });
    track("entry_publish", { kind: "item" });
    track("library_add");

    expect(event.mock.calls).toEqual([
      ["entry_create", { kind: "spell" }],
      ["entry_publish", { kind: "item" }],
      ["library_add", undefined],
    ]);
    expect(custom()).toEqual([
      ["event", "entry_create", { kind: "spell" }],
      ["event", "entry_publish", { kind: "item" }],
      ["event", "library_add", {}],
    ]);
  });

  it("an event after loading on a card inherits the template and generic title from the helper, never the id or name", () => {
    window.history.replaceState(null, "", "/e/hb-abcdefghij");
    document.title = "Мій Вогняний Спис — homebrew закляття для D&D 5e";
    const choose = consent(null);
    initAnalytics();
    pageView("/e/hb-abcdefghij");
    choose("granted");

    track("library_add");

    expect(pageConfigs().at(-1)).toEqual([`${origin()}/e/:id`, "Картка"]);
    expect(JSON.stringify(queue())).not.toMatch(/hb-[a-z2-7]{10}|Спис/);
    window.history.replaceState(null, "", "/");
  });
});

describe("Umami is gone", () => {
  it("leaves no Umami hook or window.umami behind", async () => {
    const module = await import("./analytics");
    expect(Object.keys(module)).not.toContain("beforeSend");
    expect((window as { homebrewBeforeSend?: unknown }).homebrewBeforeSend).toBeUndefined();
    expect((window as { umami?: unknown }).umami).toBeUndefined();
  });
});
