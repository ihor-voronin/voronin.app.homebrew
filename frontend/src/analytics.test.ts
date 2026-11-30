import { describe, expect, it, vi } from "vitest";

import { beforeSend, pageTemplate, setCurrentPath, track, trackPageView } from "./analytics";

type Sent = Record<string, unknown>;
type Umami = { track: ReturnType<typeof vi.fn> };

function install(): Umami {
  const umami = { track: vi.fn() };
  (window as { umami?: unknown }).umami = umami;
  return umami;
}

/** What Umami would send for a call `umami.track(arg, data)`: the library resolves a function with its own payload. */
function sent(umami: Umami, call = 0): Sent {
  const [arg, data] = umami.track.mock.calls[call];
  const base = { url: "https://homebrew.voronin.app/e/hb-abcdefghij", title: "x", referrer: "", website: "w" };
  if (typeof arg === "function") return arg(base) as Sent;
  return { ...base, name: arg, data };
}

describe("pageTemplate()", () => {
  it.each([
    ["/", "/"],
    ["/e/hb-abcdefghij", "/e/[id]"],
    ["/e/hb-abcdefghij/", "/e/[id]"],
  ])("%s is public and reported as %s", (path, template) => {
    expect(pageTemplate(path)).toBe(template);
  });

  it.each(["/library", "/new", "/print", "/e/hb-abcdefghij/edit", "/api/v1/me", "/kb/spells/fireball", "/e", "/e/"])(
    "%s is not a page view",
    (path) => {
      expect(pageTemplate(path)).toBeNull();
    },
  );
});

describe("trackPageView()", () => {
  it("reports a card page as /e/[id], never with the real id", () => {
    const umami = install();

    trackPageView("/e/hb-abcdefghij");

    expect(umami.track).toHaveBeenCalledTimes(1);
    const payload = sent(umami);
    expect(payload.url).toBe("/e/[id]");
    expect(JSON.stringify(payload)).not.toContain("hb-abcdefghij");
  });

  it("reports the landing as /", () => {
    const umami = install();
    trackPageView("/");
    expect(sent(umami).url).toBe("/");
  });

  it.each(["/library", "/new", "/print", "/e/hb-abcdefghij/edit", "/nope"])("sends nothing for %s", (path) => {
    const umami = install();
    trackPageView(path);
    expect(umami.track).not.toHaveBeenCalled();
  });

  it("does not show the card's name as the page title", () => {
    const umami = install();
    trackPageView("/e/hb-abcdefghij");
    expect(sent(umami).title).toBe("homebrew");
  });

  it("is a no-op without Umami", () => {
    expect(() => trackPageView("/")).not.toThrow();
  });
});

describe("track()", () => {
  it("is a no-op without Umami", () => {
    expect((window as { umami?: unknown }).umami).toBeUndefined();
    expect(() => track("entry-create", { kind: "spell" })).not.toThrow();
  });

  it("sends the event with its properties and a url without ids", () => {
    const umami = install();
    setCurrentPath("/e/hb-abcdefghij");

    track("entry-publish", { kind: "item" });
    track("library-add");

    expect(sent(umami, 0)).toMatchObject({ name: "entry-publish", data: { kind: "item" }, url: "/e/[id]" });
    expect(sent(umami, 1)).toMatchObject({ name: "library-add", url: "/e/[id]" });
    expect(JSON.stringify([sent(umami, 0), sent(umami, 1)])).not.toContain("hb-abcdefghij");
  });

  it("an event's title is «homebrew» off the landing", () => {
    const umami = install();
    setCurrentPath("/library");
    track("library-add");
    expect(sent(umami).title).toBe("homebrew");
  });

  it("an event from a private screen carries only the screen's fixed path, templated", () => {
    const umami = install();
    setCurrentPath("/e/hb-abcdefghij/edit");
    track("entry-publish", { kind: "spell" });
    expect(sent(umami).url).toBe("/e/[id]/edit");
  });

  it("never lets a failing analytics script break the page", () => {
    (window as { umami?: unknown }).umami = {
      track: () => {
        throw new Error("blocked");
      },
    };
    expect(() => track("library-add")).not.toThrow();
    expect(() => trackPageView("/")).not.toThrow();
  });
});

describe("beforeSend() (the safety net on whatever Umami is about to send)", () => {
  const payload = {
    url: "https://homebrew.voronin.app/e/hb-abcdefghij/edit",
    referrer: "/e/hb-zzzzzzzzzz",
    title: "Заклинання — homebrew закляття для D&D 5e",
    name: "entry-create",
  };

  it("replaces entry ids in the url and the referrer", () => {
    const out = beforeSend("event", payload) as Sent;
    expect(out.url).toBe("/e/[id]/edit");
    expect(out.referrer).toBe("/e/[id]");
    expect(JSON.stringify(out)).not.toMatch(/hb-[a-z2-7]{10}/);
  });

  it("drops an automatic page view of a private page", () => {
    expect(beforeSend("event", { url: "https://homebrew.voronin.app/library", referrer: "" })).toBeUndefined();
  });

  it("keeps a page view of a public page, with the template", () => {
    expect(beforeSend("event", { url: "/e/[id]", referrer: "" })).toMatchObject({ url: "/e/[id]" });
  });

  it("keeps an external referrer", () => {
    const out = beforeSend("event", { url: "/", referrer: "https://t.me/somechat" }) as Sent;
    expect(out.referrer).toBe("https://t.me/somechat");
  });

  it.each(["/e/hb-abcdefghij/foo?x=1", "/kb/spells/fireball", "/e/hb-abcdefghij/edit/x", "/api/v1/me"])(
    "drops an event whose url is not a known screen: %s",
    (url) => {
      expect(beforeSend("event", { url: `https://homebrew.voronin.app${url}`, name: "library-add" })).toBeUndefined();
    },
  );

  it.each([
    ["/", "homebrew.voronin.app — конструктор homebrew для D&D 5e"],
    ["/e/hb-abcdefghij?x=1", "homebrew"],
    ["/new", "homebrew"],
  ])("overwrites the title of an event on %s", (url, expected) => {
    const out = beforeSend("event", { url, name: "entry-create", title: "Мій Вогняний Спис — homebrew" }) as Sent;
    expect(out.title).toBe(expected);
    expect(String(out.url)).not.toContain("?");
  });

  it("drops anything that is not an event (errors, performance)", () => {
    expect(beforeSend("error", { url: "/" })).toBeUndefined();
    expect(beforeSend("performance", { url: "/" })).toBeUndefined();
  });
});
