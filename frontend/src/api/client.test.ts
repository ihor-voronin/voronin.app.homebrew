import { describe, expect, it, vi } from "vitest";

import { nav } from "../app/navigation";
import { ME, NOT_SIGNED_IN, stubApi } from "../test/api";
import {
  ApiError,
  createEntry,
  getEntry,
  getLibrary,
  getMe,
  getMine,
  logout,
  publish,
  saveDraft,
  saveToLibrary,
  setSharing,
  unsave,
} from "./client";

const PROBLEM = "application/problem+json";
const ID = "hb-aaaaaaaaaa";

describe("api client errors", () => {
  it("parses problem+json into a typed error", async () => {
    stubApi({
      [`GET /api/v1/entries/${ID}`]: {
        status: 422,
        contentType: PROBLEM,
        body: {
          type: "about:blank",
          status: 422,
          title: "Некоректні дані",
          detail: "Перевірте виділене.",
          instance: `/api/v1/entries/${ID}`,
          code: "invalid",
          problems: [{ path: "draft", message: "Назва порожня" }],
        },
      },
    });

    const error = await getEntry(ID).catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 422,
      code: "invalid",
      title: "Некоректні дані",
      detail: "Перевірте виділене.",
      problems: [{ path: "draft", message: "Назва порожня" }],
    });
  });

  it("makes an error of an answer that is not a problem (an HTML 502 from the edge)", async () => {
    stubApi({ "GET /api/v1/mine": { status: 502, contentType: "text/html", body: "<html>bad gateway</html>" } });

    const error = await getMine().catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 502, code: "http_502" });
    expect((error as ApiError).title).not.toContain("<");
  });

  it("makes an error of a network failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    await expect(getMine()).rejects.toMatchObject({ status: 0, code: "network" });
  });
});

describe("getMe()", () => {
  it("is the user, or null without a session (not an error)", async () => {
    stubApi({ "GET /api/v1/me": { status: 200, body: ME } });
    await expect(getMe()).resolves.toEqual(ME);

    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    await expect(getMe()).resolves.toBeNull();
  });
});

describe("a 401 on a saving action", () => {
  it("sends the browser to sign-in and back to the current page", async () => {
    const goto = vi.spyOn(nav, "goto").mockImplementation(() => undefined);
    window.history.pushState({}, "", `/e/${ID}/edit?tab=text`);
    stubApi({ "POST /api/v1/entries": NOT_SIGNED_IN });

    await expect(createEntry("spell", { name_uk: "x" })).rejects.toMatchObject({ status: 401 });

    expect(goto).toHaveBeenCalledWith(`/api/v1/auth/login?return_to=${encodeURIComponent(`/e/${ID}/edit?tab=text`)}`);
  });

  it.each([
    ["saveDraft", () => saveDraft(ID, {}, 1), `PUT /api/v1/entries/${ID}/draft`],
    ["publish", () => publish(ID), `POST /api/v1/entries/${ID}/publish`],
    ["setSharing", () => setSharing(ID, "link", true), `PUT /api/v1/entries/${ID}/sharing`],
    ["saveToLibrary", () => saveToLibrary(ID), `POST /api/v1/library/${ID}`],
    ["unsave", () => unsave(ID), `DELETE /api/v1/library/${ID}`],
  ])("%s too", async (_name, action, route) => {
    const goto = vi.spyOn(nav, "goto").mockImplementation(() => undefined);
    stubApi({ [route]: NOT_SIGNED_IN });

    await expect(action()).rejects.toBeInstanceOf(ApiError);

    expect(goto).toHaveBeenCalledOnce();
  });

  it("is not a redirect for reads (the page shows what it can without a session)", async () => {
    const goto = vi.spyOn(nav, "goto").mockImplementation(() => undefined);
    stubApi({ "GET /api/v1/library/me": NOT_SIGNED_IN, "GET /api/v1/mine": NOT_SIGNED_IN });

    await expect(getLibrary()).rejects.toMatchObject({ status: 401 });
    await expect(getMine()).rejects.toMatchObject({ status: 401 });

    expect(goto).not.toHaveBeenCalled();
  });
});

describe("requests", () => {
  it("send JSON bodies and read the answers", async () => {
    const fetchMock = stubApi({
      "POST /api/v1/entries": { status: 201, body: { id: ID, draft_rev: 1 } },
      [`PUT /api/v1/entries/${ID}/draft`]: { status: 200, body: { draft_rev: 2 } },
      [`POST /api/v1/entries/${ID}/publish`]: { status: 200, body: { n: 1, changed: true } },
      [`PUT /api/v1/entries/${ID}/sharing`]: { status: 200, body: { visibility: "link", show_author: false } },
      [`POST /api/v1/library/${ID}`]: { status: 204 },
    });

    await expect(createEntry("spell", { name_uk: "x" })).resolves.toEqual({ id: ID, draft_rev: 1 });
    await expect(saveDraft(ID, { name_uk: "y" }, 1)).resolves.toEqual({ draft_rev: 2 });
    await expect(publish(ID)).resolves.toEqual({ n: 1, changed: true });
    await expect(setSharing(ID, "link", false)).resolves.toEqual({ visibility: "link", show_author: false });
    await expect(saveToLibrary(ID)).resolves.toBeUndefined();

    const sent = fetchMock.mock.calls.map(([, init]) => (init as RequestInit).body);
    expect(JSON.parse(sent[0] as string)).toEqual({ category: "spell", draft: { name_uk: "x" } });
    expect(JSON.parse(sent[1] as string)).toEqual({ draft: { name_uk: "y" }, draft_rev: 1 });
    expect(JSON.parse(sent[3] as string)).toEqual({ visibility: "link", show_author: false });
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect((init.headers as Record<string, string>)["Content-Type"]).toBe("application/json");
  });

  it("logout() posts and returns where id.voronin.app ends the session", async () => {
    const fetchMock = stubApi({
      "POST /api/v1/auth/logout": { status: 200, body: { redirect: "https://id.example/oidc/v1/end_session?x=1" } },
    });

    await expect(logout()).resolves.toBe("https://id.example/oidc/v1/end_session?x=1");
    expect((fetchMock.mock.calls[0][1] as RequestInit).method).toBe("POST");
  });
});
