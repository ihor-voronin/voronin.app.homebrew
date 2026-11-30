import * as Sentry from "@sentry/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { initErrors, scrubEvent } from "./errors";

vi.mock("@sentry/react", () => ({ init: vi.fn(), captureException: vi.fn() }));

// A fake DSN: never a real one in tests.
const CONFIG = { dsn: "https://webkey@sentry.invalid/2", release: "abc1234", environment: "production" };
const ID = "hb-abcdefghij";

function inject(config: unknown): void {
  const block = document.createElement("script");
  block.type = "application/json";
  block.id = "homebrew-errors";
  block.textContent = typeof config === "string" && config.startsWith("{") ? config : JSON.stringify(config);
  document.head.append(block);
}

beforeEach(() => {
  vi.mocked(Sentry.init).mockClear();
  vi.mocked(Sentry.captureException).mockClear();
});

afterEach(() => {
  document.getElementById("homebrew-errors")?.remove();
});

describe("initErrors()", () => {
  it("does nothing when the server injected no DSN", () => {
    expect(initErrors()).toBe(false);
    expect(Sentry.init).not.toHaveBeenCalled();
  });

  it.each([[{}], [{ dsn: "" }], [{ dsn: 42 }], ["https://k@x.invalid/1"], [null]])("ignores a malformed config %j", (config) => {
    inject(config);
    expect(initErrors()).toBe(false);
    expect(Sentry.init).not.toHaveBeenCalled();
  });

  it("starts the browser SDK with the injected values and no tracing, no replay, no PII", () => {
    inject(CONFIG);

    expect(initErrors()).toBe(true);

    expect(Sentry.init).toHaveBeenCalledTimes(1);
    const options = vi.mocked(Sentry.init).mock.calls[0][0]!;
    expect(options).toMatchObject({
      dsn: CONFIG.dsn,
      release: "abc1234",
      environment: "production",
      dataCollection: { userInfo: false, cookies: false, httpHeaders: false, httpBodies: [], urlQueryParams: false, stackFrameVariables: false },
      tracesSampleRate: 0,
      beforeSend: expect.any(Function),
    });
    expect(options).not.toHaveProperty("replaysSessionSampleRate");
    expect(options).not.toHaveProperty("replaysOnErrorSampleRate");
    expect(JSON.stringify(options.integrations ?? [])).not.toMatch(/replay|tracing/i);
  });

  it("drops console and typed-input breadcrumbs when they are recorded", () => {
    inject(CONFIG);
    initErrors();
    const before = vi.mocked(Sentry.init).mock.calls[0][0]!.beforeBreadcrumb!;

    expect(before({ category: "console", message: "draft text" })).toBeNull();
    expect(before({ category: "ui.input", message: "input.vo-input" })).toBeNull();
    expect(before({ category: "ui.click", message: "button" })).not.toBeNull();
  });

  it("blanks names in click breadcrumbs when they are recorded", () => {
    inject(CONFIG);
    initErrors();
    const before = vi.mocked(Sentry.init).mock.calls[0][0]!.beforeBreadcrumb!;

    const crumb = before({ category: "ui.click", message: 'main.vo-page > article.hb-card[aria-label="Вогняна куля"] > h1' });
    expect(crumb?.message).toBe("main.vo-page > article.hb-card[aria-label] > h1");
  });

  it("reports only after it started", async () => {
    vi.resetModules(); // `started` is the module's own state
    const fresh = await import("./errors");
    const sentry = await import("@sentry/react");
    const error = new Error("boom");

    fresh.reportError(error);
    expect(sentry.captureException).not.toHaveBeenCalled();

    inject(CONFIG);
    fresh.initErrors();
    fresh.reportError(error);
    expect(sentry.captureException).toHaveBeenCalledWith(error);
  });
});

describe("scrubEvent()", () => {
  function dirty() {
    return {
      user: { id: "sub-1", email: "olena@example.com", ip_address: "{{auto}}" },
      request: {
        url: `https://homebrew.voronin.app/e/${ID}/edit?token=abc#frag`,
        headers: { Cookie: "homebrew_session=secret", "User-Agent": "x" },
        cookies: { homebrew_session: "secret" },
        data: { name_uk: "Вогняна куля" },
        query_string: "token=abc",
      },
      transaction: `/e/${ID}`,
      extra: { draft: "Вогняна куля" },
      contexts: { browser: { name: "Chrome" }, os: { name: "Windows" }, state: { name: "Вогняна куля" } },
      tags: { url: `/e/${ID}` },
      exception: { values: [{ type: "Error", value: `failed to load /e/${ID}` }] },
      breadcrumbs: [
        { category: "ui.input", message: "input#name", timestamp: 1 },
        { category: "console", message: "draft: Вогняна куля", level: "log", timestamp: 2 },
        { category: "ui.click", message: 'article.hb-card[aria-label="Вогняна куля"] > p', timestamp: 3 },
        { category: "navigation", data: { from: `/e/${ID}/edit`, to: "/library" }, timestamp: 4 },
        { category: "fetch", type: "http", data: { url: `/api/v1/entries/${ID}/draft?x=1`, method: "PUT", status_code: 200 } },
        { category: "xhr", type: "http", data: { url: "https://homebrew.voronin.app/some/private/page", method: "GET" } },
      ],
    };
  }

  it("drops the user, request headers, cookies, body and query", () => {
    const event = scrubEvent(dirty() as never);

    expect(event).not.toHaveProperty("user");
    expect(event).not.toHaveProperty("extra");
    for (const key of ["headers", "cookies", "data", "query_string"]) expect(event!.request).not.toHaveProperty(key);
  });

  it("reduces urls to the analytics templates", () => {
    const event = scrubEvent(dirty() as never)!;

    expect(event.request!.url).toBe("/e/[id]/edit");
    expect(event.transaction).toBe("/e/[id]");
    expect(event.tags).toEqual({ url: "/e/[id]" });
  });

  it.each([
    ["https://homebrew.voronin.app/", "/"],
    ["https://homebrew.voronin.app/library?x=1", "/library"],
    ["https://homebrew.voronin.app/catalog?q=secret", "/catalog"],
    ["https://homebrew.voronin.app/new", "/new"],
    [`https://homebrew.voronin.app/e/${ID}`, "/e/[id]"],
    [`https://homebrew.voronin.app/e/${ID}/edit`, "/e/[id]/edit"],
    ["https://homebrew.voronin.app/whatever/typed", "/[other]"],
  ])("the url %s is %s", (url, expected) => {
    expect(scrubEvent({ request: { url } } as never)!.request!.url).toBe(expected);
  });

  it("drops typed-input and console breadcrumbs and templates the rest", () => {
    const crumbs = scrubEvent(dirty() as never)!.breadcrumbs!;

    expect(crumbs.map((crumb) => crumb.category)).toEqual(["ui.click", "navigation", "fetch", "xhr"]);
    expect(crumbs[1].data).toEqual({ from: "/e/[id]/edit", to: "/library" });
    expect(crumbs[2].data).toEqual({ url: "/api/v1/entries/[id]/draft", method: "PUT", status_code: 200 });
    expect(crumbs[3].data).toEqual({ url: "/[other]", method: "GET" });
  });

  it("keeps only the SDK's own contexts and templates ids in messages", () => {
    const event = scrubEvent(dirty() as never)!;

    expect(Object.keys(event.contexts!).sort()).toEqual(["browser", "os"]);
    expect(event.exception!.values![0].value).toBe("failed to load /e/[id]");
  });

  it("leaves no id and no personal text anywhere", () => {
    const text = JSON.stringify(scrubEvent(dirty() as never));
    for (const secret of [ID, "olena", "sub-1", "Вогняна", "secret", "token=abc"]) expect(text).not.toContain(secret);
  });

  it.each([
    ['article.hb-card[aria-label="Вогняна куля"] > h1.hb-card-title', "article.hb-card[aria-label] > h1.hb-card-title"],
    ['li > button.vo-btn[type="button"][aria-label="Прибрати вміння «Лють»"]', 'li > button.vo-btn[type="button"][aria-label]'],
    ['span.vo-avatar[aria-label="Олена Іваненко"]', "span.vo-avatar[aria-label]"],
    ['img[alt="Вогняна куля"][title="Вогняна куля"]', "img[alt][title]"],
    ['input#q[name="Вогняна куля"][placeholder="Вогняна куля"][value="Вогняна куля"]', "input#q[name][placeholder][value]"],
    ['button[aria-label="Сказав "так" Вогняна"] > span', "button[aria-label] > span"],
    ['button[aria-label="незакрите "Вогняна', "button[aria-label]"],
  ])("blanks the text attributes of a ui breadcrumb: %s", (message, expected) => {
    const event = scrubEvent({ breadcrumbs: [{ category: "ui.click", message, timestamp: 1 }] } as never)!;
    expect(event.breadcrumbs![0].message).toBe(expected);
  });

  it("leaves other breadcrumbs' messages to the id templating", () => {
    const event = scrubEvent({ breadcrumbs: [{ category: "navigation", message: '[title="x"]', timestamp: 1 }] } as never)!;
    expect(event.breadcrumbs![0].message).toBe('[title="x"]');
  });

  it("cuts an exception message to 200 characters", () => {
    const event = scrubEvent({ exception: { values: [{ type: "Error", value: `x/e/${ID} ${"y".repeat(500)}` }] } } as never);
    const value = event.exception!.values![0].value!;
    expect(value).toHaveLength(200);
    expect(value).toMatch(/^x\/e\/\[id\] y+$/);
  });
});
