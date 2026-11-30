import { beforeEach, describe, expect, it } from "vitest";

import { entryRoute, initAnalytics, pageView, screenOf, track } from "./analytics";
import { grantConsent as consent, queue } from "./test/gtag";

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
    expect(window.gtag).toBeUndefined();
    expect(window.dataLayer).toBeUndefined();
  });

  it("sends nothing when consent was refused, and nothing without consent.js at all", () => {
    consent("denied");
    pageView("/library");
    track("library_add");
    expect(events()).toEqual([]);

    delete (window as { VoConsent?: unknown }).VoConsent;
    expect(() => pageView("/new")).not.toThrow();
    expect(() => track("library_add")).not.toThrow();
    expect(events()).toEqual([]);
  });
});

describe("page views after the visitor agrees", () => {
  it("one page_view per route change, with exactly the template and the generic title", () => {
    agreed();

    pageView("/");
    pageView("/library");
    pageView("/new");
    pageView("/e/hb-abcdefghij");
    pageView("/e/hb-abcdefghij/edit");
    pageView("/nope");

    expect(views()).toEqual([
      ["event", "page_view", { page_location: `${origin()}/`, page_title: "homebrew", page_referrer: "" }],
      ["event", "page_view", { page_location: `${origin()}/library`, page_title: "Бібліотека", page_referrer: `${origin()}/` }],
      ["event", "page_view", { page_location: `${origin()}/new`, page_title: "Новий запис", page_referrer: `${origin()}/library` }],
      ["event", "page_view", { page_location: `${origin()}/e/:id`, page_title: "Картка", page_referrer: `${origin()}/new` }],
      ["event", "page_view", { page_location: `${origin()}/e/:id/edit`, page_title: "Редактор", page_referrer: `${origin()}/e/:id` }],
      ["event", "page_view", { page_location: `${origin()}/:other`, page_title: "homebrew", page_referrer: `${origin()}/e/:id/edit` }],
    ]);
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

  it("sets no page defaults and sends no page_path", () => {
    agreed();
    pageView("/library");
    expect(queue().some((command) => command[0] === "set")).toBe(false);
    expect(JSON.stringify(views())).not.toMatch(/page_path/);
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

  it("never lets a failing gtag break the page", () => {
    agreed();
    (window as { gtag?: unknown }).gtag = () => {
      throw new Error("blocked");
    };
    expect(() => track("library_add")).not.toThrow();
    expect(() => pageView("/library")).not.toThrow();
  });
});

describe("the visitor agrees while on a route (vo:consent)", () => {
  it("sends the page_view of the current route, once, right after the grant", () => {
    const choose = consent(null);
    pageView("/e/hb-abcdefghij");
    expect(views()).toEqual([]);

    choose("granted");

    expect(views()).toEqual([["event", "page_view", { page_location: `${origin()}/e/:id`, page_title: "Картка", page_referrer: `${origin()}/` }]]);
  });

  it("then sends one per route change", () => {
    const choose = consent(null);
    pageView("/library");
    choose("granted");
    pageView("/new");
    expect(views().map((command) => (command[2] as { page_location: string }).page_location)).toEqual([
      `${origin()}/library`,
      `${origin()}/new`,
    ]);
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

describe("the page an event carries (consent.js's config holds the real path at load)", () => {
  it("an event after loading on a card sends the template and the generic title, never the id or the name", () => {
    window.history.replaceState(null, "", "/e/hb-abcdefghij");
    document.title = "Мій Вогняний Спис — homebrew закляття для D&D 5e";
    const choose = consent(null);
    initAnalytics();
    pageView("/e/hb-abcdefghij");
    choose("granted");

    track("entry_publish", { kind: "spell" });
    track("library_add");

    const found = events().filter((command) => command[1] !== "page_view");
    expect(found).toEqual([
      ["event", "entry_publish", { kind: "spell", page_location: `${origin()}/e/:id`, page_title: "Картка", page_referrer: "" }],
      ["event", "library_add", { page_location: `${origin()}/e/:id`, page_title: "Картка", page_referrer: "" }],
    ]);
    expect(JSON.stringify(queue())).not.toMatch(/hb-[a-z2-7]{10}|Спис/);
    window.history.replaceState(null, "", "/");
  });

  it("names the previous route as the templated referrer, in page views and events", () => {
    agreed();
    pageView("/e/hb-abcdefghij");
    pageView("/library");
    track("library_add");
    expect(views().at(-1)![2]).toMatchObject({ page_referrer: `${origin()}/e/:id` });
    expect(events().at(-1)![2]).toMatchObject({ page_referrer: `${origin()}/e/:id`, page_location: `${origin()}/library` });
  });
});

describe("events", () => {
  it("are sent in snake_case with their properties, after consent only", () => {
    const choose = consent(null);
    track("entry_create", { kind: "spell" });
    expect(events()).toEqual([]);

    choose("granted");
    expect(custom()).toEqual([]);
    track("entry_create", { kind: "spell" });
    track("entry_publish", { kind: "item" });
    track("library_add");

    const page = { page_location: `${origin()}/`, page_title: "homebrew", page_referrer: "" };
    expect(custom()).toEqual([
      ["event", "entry_create", { kind: "spell", ...page }],
      ["event", "entry_publish", { kind: "item", ...page }],
      ["event", "library_add", page],
    ]);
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
