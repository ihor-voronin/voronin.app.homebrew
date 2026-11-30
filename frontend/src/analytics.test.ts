import { beforeEach, describe, expect, it, vi } from "vitest";

import { initAnalytics, pageView, reportable, template, track } from "./analytics";
import { grantConsent as consent, queue } from "./test/gtag";


const events = () => queue().filter((command) => command[0] === "event");
const sets = () => queue().filter((command) => command[0] === "set");

function at(path: string): void {
  window.history.replaceState(null, "", path);
}

beforeEach(() => {
  at("/");
  initAnalytics();
});

describe("template() and reportable()", () => {
  it.each([
    ["/", "/"],
    ["/library", "/library"],
    ["/new", "/new"],
    ["/e/hb-abcdefghij", "/e/[id]"],
    ["/e/hb-abcdefghij/", "/e/[id]"],
    ["/e/hb-abcdefghij/edit", "/e/[id]/edit"],
  ])("%s is reported as %s", (path, expected) => {
    expect(template(path)).toBe(expected);
    expect(reportable(path)).toBe(expected);
  });

  it.each(["/nope", "/kb/spells/fireball", "/api/v1/me", "/e", "/e/hb-abcdefghij/edit/x"])(
    "%s is not one of the app's screens: it is reported as /[other]",
    (path) => {
      expect(reportable(path)).toBe("/[other]");
    },
  );
});

describe("before consent", () => {
  it("sends nothing: no event, no config, no page view, no script", () => {
    consent(null);

    track("entry_create", { kind: "spell" });
    pageView("/library");

    expect(events()).toEqual([]);
    expect(queue().some((command) => command[0] === "config" || command[0] === "js")).toBe(false);
    expect(document.querySelector("script[src*='googletagmanager']")).toBeNull();
  });

  it("never defines window.gtag itself (consent.js reads it as «Google is loaded»)", () => {
    consent(null);
    pageView("/library");
    expect(window.gtag).toBeUndefined();
  });

  it("a stale refusal then a grant: no consent update is queued before consent.js's own default", () => {
    // The cookie says denied: consent.js has no gtag yet, so it queues no update. Reopening the banner and agreeing
    // must leave `consent default granted` first, as Consent Mode lets the earliest command win.
    const choose = consent("denied");
    initAnalytics();
    pageView("/library");
    choose("granted");

    const commands = queue().map((command) => command[0] === "consent" ? `consent:${String(command[1])}` : command[0]);
    expect(commands).not.toContain("consent:update");
    expect(commands.indexOf("consent:default")).toBeGreaterThan(-1);
  });

  it("sends nothing when consent was refused, and nothing without consent.js at all", () => {
    consent("denied");
    track("library_add");
    expect(events()).toEqual([]);

    delete (window as { VoConsent?: unknown }).VoConsent;
    expect(() => track("library_add")).not.toThrow();
    expect(events()).toEqual([]);
  });

  it("only records, in the queue, where the visitor is, as a template, for the first page view consent.js sends", () => {
    at("/e/hb-abcdefghij");
    initAnalytics();

    expect(sets().at(-1)).toEqual([
      "set",
      {
        page_location: `${window.location.origin}/e/[id]`,
        page_path: "/e/[id]",
        page_title: "homebrew",
        page_referrer: "",
      },
    ]);
  });

  it("templates a referrer that is this site's, keeps an external one without its query", () => {
    vi.spyOn(document, "referrer", "get").mockReturnValue(`${window.location.origin}/e/hb-abcdefghij/edit?x=1`);
    initAnalytics();
    expect(sets().at(-1)![1]).toMatchObject({ page_referrer: `${window.location.origin}/e/[id]/edit` });

    vi.spyOn(document, "referrer", "get").mockReturnValue("https://t.me/somechat?start=secret");
    initAnalytics();
    expect(sets().at(-1)![1]).toMatchObject({ page_referrer: "https://t.me/somechat" });
  });
});

describe("after the visitor agrees (vo:consent granted)", () => {
  it("sends the events in snake_case with their properties, and nothing else", () => {
    const choose = consent(null);
    choose("granted");

    track("entry_create", { kind: "spell" });
    track("entry_publish", { kind: "item" });
    track("library_add");

    expect(events()).toEqual([
      ["event", "entry_create", { kind: "spell" }],
      ["event", "entry_publish", { kind: "item" }],
      ["event", "library_add", undefined],
    ]);
  });

  it("stops again when the visitor takes it back", () => {
    const choose = consent("granted");
    choose("denied");
    track("library_add");
    expect(events()).toEqual([]);
  });

  it("sends a page view for each client-side move, with a templated location, no query, no id", () => {
    consent("granted");

    pageView("/library");
    pageView("/e/hb-abcdefghij");
    pageView("/e/hb-zzzzzzzzzz/edit");
    pageView("/nope");

    const origin = window.location.origin;
    expect(events().map((command) => (command[2] as { page_location: string }).page_location)).toEqual([
      `${origin}/library`,
      `${origin}/e/[id]`,
      `${origin}/e/[id]/edit`,
      `${origin}/[other]`,
    ]);
    expect(events().every((command) => command[1] === "page_view")).toBe(true);
    // The location of the next event is the template as well (`set` is gtag's default for every later call).
    expect(sets().at(-1)![1]).toMatchObject({ page_path: "/[other]", page_title: "homebrew" });
  });

  it("names the previous screen as the referrer, templated", () => {
    consent("granted");
    pageView("/e/hb-abcdefghij");
    pageView("/library");
    expect(events()[1][2]).toMatchObject({ page_referrer: `${window.location.origin}/e/[id]` });
  });

  it("does not repeat a page view for the screen it is already on (the first one is consent.js's own)", () => {
    consent("granted");
    pageView("/");
    pageView("/library");
    pageView("/library");
    expect(events()).toHaveLength(1);
  });

  it("moving between two cards is two page views", () => {
    consent("granted");
    pageView("/e/hb-aaaaaaaaaa");
    pageView("/e/hb-bbbbbbbbbb");
    expect(events()).toHaveLength(2);
  });

  it("never lets a real entry id, a title or a query reach the queue", () => {
    consent("granted");
    at("/e/hb-abcdefghij?name=secret");
    document.title = "Мій Вогняний Спис — homebrew закляття для D&D 5e";
    initAnalytics();

    pageView("/library?q=Спис");
    pageView("/e/hb-abcdefghij/edit");
    track("entry_publish", { kind: "spell" });

    const text = JSON.stringify(queue());
    expect(text).not.toMatch(/hb-[a-z2-7]{10}/);
    expect(text).not.toContain("Спис");
    expect(text).not.toContain("secret");
    expect(text).not.toContain("?");
  });

  it("never lets a failing gtag break the page", () => {
    consent("granted");
    (window as { gtag?: unknown }).gtag = () => {
      throw new Error("blocked");
    };
    expect(() => track("library_add")).not.toThrow();
    expect(() => pageView("/library")).not.toThrow();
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
