import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ME, NOT_SIGNED_IN, stubApi } from "../../test/api";
import { nav } from "../../app/navigation";
import { ID, PROBLEM, libraryItem, problemBody } from "../../test/fixtures";
import { renderAt } from "../../test/render";
import { CardPage } from "./CardPage";

const SPELL = {
  compendium: {
    category: "spell",
    name_uk: "Іскристий ланцюг",
    name_en: "Sparking Chain",
    text_uk: "Ланцюг іскор.",
    data: { level: 2, school: "evocation", casting_time: "1 дія" },
  },
  mechanics: null,
};

function entry(category: string, over: object = {}) {
  return {
    id: ID,
    category,
    author: { name: "Ігор", picture: null },
    visibility: "link",
    latest_version: 3,
    versions: [1, 2, 3],
    ...over,
  };
}

function renderCard(path = `/e/${ID}`) {
  renderAt(
    <Routes>
      <Route path="/e/:id" element={<CardPage />} />
    </Routes>,
    path,
  );
}

function open(routes: Parameters<typeof stubApi>[0]) {
  stubApi({ "GET /api/v1/me": NOT_SIGNED_IN, ...routes });
  renderCard();
}

describe("CardPage", () => {
  it("shows the latest version with the author, PNG and add-to-character actions, and no print", async () => {
    open({
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("spell") },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: SPELL },
    });

    expect(await screen.findByRole("heading", { level: 1, name: "Іскристий ланцюг" })).toBeInTheDocument();
    expect(screen.getAllByText(/Ігор/).length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: "PNG" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Друк" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Додати до персонажа" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Зберегти в бібліотеку" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Редагувати" })).not.toBeInTheDocument();
  });

  it("carries no link to the PNG or to dnd.voronin.app/add: GA4 would record their addresses (the id is in them)", async () => {
    open({
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("spell") },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: SPELL },
    });
    await screen.findByRole("button", { name: "PNG" });

    expect(document.querySelector("a[href*='card.png']")).toBeNull();
    expect(document.querySelector("a[href*='dnd.voronin.app']")).toBeNull();
    expect(document.querySelector("[href*='hb-'], [download]")).toBeNull();
  });

  it("«PNG» downloads card.png from a detached link with a blob: address, never a tracked <a href> to the API", async () => {
    stubApi({
      "GET /api/v1/me": NOT_SIGNED_IN,
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("spell") },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: SPELL },
      [`GET /api/v1/entries/${ID}/versions/3/card.png`]: { status: 200, body: "PNGDATA", contentType: "image/png" },
    });
    const create = vi.fn(() => "blob:http://localhost/abc");
    const revoke = vi.fn();
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: create, revokeObjectURL: revoke }));
    const timers = vi.spyOn(globalThis, "setTimeout");
    const clicked: { download: string; href: string; connected: boolean }[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      clicked.push({ download: this.download, href: this.getAttribute("href") ?? "", connected: this.isConnected });
    });
    renderCard();

    await userEvent.click(await screen.findByRole("button", { name: "PNG" }));

    await waitFor(() => expect(clicked).toHaveLength(1));
    expect(clicked[0]).toEqual({ download: "card.png", href: "blob:http://localhost/abc", connected: false });
    expect(create).toHaveBeenCalledTimes(1);
    // by shape: on Node 22 `Response.blob()` is undici's Blob, not jsdom's global one
    expect((create.mock.calls[0] as unknown as [Blob])[0]).toMatchObject({ size: 7, type: "image/png" });
    // the blob address lives 30 s (a slow save dialog), then is revoked
    expect(revoke).not.toHaveBeenCalled();
    expect(timers.mock.calls.some(([, delay]) => delay === 30_000)).toBe(true);
    expect(document.querySelector("a[download]")).toBeNull();
  });

  it("«PNG» is busy and disabled while the file is fetched: no second download", async () => {
    let release: (value: Response) => void = () => {};
    const slow = new Promise<Response>((resolve) => (release = resolve));
    stubApi({
      "GET /api/v1/me": NOT_SIGNED_IN,
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("spell") },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: SPELL },
    });
    const base = globalThis.fetch;
    vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) =>
      String(input).endsWith("card.png") ? slow : base(input, init),
    );
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:x", revokeObjectURL: () => {} }));
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    renderCard();

    const button = await screen.findByRole("button", { name: "PNG" });
    await userEvent.click(button);
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");

    release(new Response("PNG"));
    await waitFor(() => expect(button).toBeEnabled());
  });

  it("a failed «PNG» download says so and leaves the page working", async () => {
    stubApi({
      "GET /api/v1/me": NOT_SIGNED_IN,
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("spell") },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: SPELL },
    });
    renderCard();

    await userEvent.click(await screen.findByRole("button", { name: "PNG" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Не вдалося завантажити PNG");
  });

  it("«Додати до персонажа» navigates to dnd with the server's id and the latest version (P11.1: not the typed address)", async () => {
    const typed = ID.toUpperCase();
    const assign = vi.fn();
    const real = window.location;
    Object.defineProperty(window, "location", { configurable: true, value: { ...real, assign, origin: real.origin } });
    try {
      stubApi({
        "GET /api/v1/me": NOT_SIGNED_IN,
        [`GET /api/v1/entries/${typed}`]: { status: 200, body: entry("spell") },
        [`GET /api/v1/entries/${typed}/versions/3`]: { status: 200, body: SPELL },
      });
      renderCard(`/e/${typed}`);

      await userEvent.click(await screen.findByRole("button", { name: "Додати до персонажа" }));

      expect(assign).toHaveBeenCalledWith(`https://dnd.voronin.app/add?hb=${ID}@3`);
    } finally {
      Object.defineProperty(window, "location", { configurable: true, value: real });
    }
  });

  it("hides «Додати до персонажа» for classes", async () => {
    open({
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("class") },
      [`GET /api/v1/entries/${ID}/versions/3`]: {
        status: 200,
        body: { compendium: { ...SPELL.compendium, category: "class", data: {} }, mechanics: { hit_die: 8 } },
      },
    });

    await screen.findByRole("heading", { level: 1, name: "Іскристий ланцюг" });
    expect(screen.queryByRole("button", { name: "Додати до персонажа" })).not.toBeInTheDocument();
  });

  it("offers «Редагувати» to the author and no «Зберегти»", async () => {
    stubApi({
      "GET /api/v1/me": { status: 200, body: ME },
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("spell", { show_author: true }) },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: SPELL },
      "GET /api/v1/library/me": { status: 200, body: { items: [libraryItem({ id: ID, origin: "created" })] } },
    });
    renderCard();

    expect(await screen.findByRole("link", { name: "Редагувати" })).toHaveAttribute("href", `/e/${ID}/edit`);
    expect(screen.queryByRole("button", { name: /Зберегти/ })).not.toBeInTheDocument();
  });

  it("another author's public or link entry: «Зберегти в бібліотеку» for a signed-in reader", async () => {
    const fetchMock = stubApi({
      "GET /api/v1/me": { status: 200, body: ME },
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("spell", { visibility: "public" }) },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: SPELL },
      "GET /api/v1/library/me": { status: 200, body: { items: [] } },
      [`POST /api/v1/library/${ID}`]: { status: 204 },
    });
    renderCard();

    const button = await screen.findByRole("button", { name: "Зберегти в бібліотеку" });
    await userEvent.click(button);
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([url, init]) => init?.method === "POST" && String(url) === `/api/v1/library/${ID}`)).toBe(true),
    );
    expect(screen.queryByRole("radio")).not.toBeInTheDocument();
    expect(screen.getByText("Публічний (у каталозі)", { selector: ".vo-tag" })).toBeInTheDocument();
  });

  it("anonymous «Зберегти в бібліотеку» sends to sign-in and back to this card (a button: no entry id in an href)", async () => {
    const goto = vi.spyOn(nav, "goto").mockImplementation(() => undefined);
    open({
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("spell", { visibility: "public" }) },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: SPELL },
    });

    const button = await screen.findByRole("button", { name: "Зберегти в бібліотеку" });
    await waitFor(() => expect(button).toBeEnabled());
    await userEvent.click(button);
    expect(goto).toHaveBeenCalledWith(`/api/v1/auth/login?return_to=${encodeURIComponent(`/e/${ID}`)}`);
  });

  it("the author sees the sharing settings with three options and the current one checked; «Застосувати» saves", async () => {
    const fetchMock = stubApi({
      "GET /api/v1/me": { status: 200, body: ME },
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("spell", { show_author: true, visibility: "link" }) },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: SPELL },
      "GET /api/v1/library/me": { status: 200, body: { items: [] } },
      [`PUT /api/v1/entries/${ID}/sharing`]: { status: 200, body: { visibility: "public", show_author: true } },
    });
    renderCard();

    expect(await screen.findAllByRole("radio")).toHaveLength(3);
    expect(screen.getByRole("radio", { name: /За посиланням/ })).toBeChecked();
    await userEvent.click(screen.getByRole("radio", { name: /Публічний \(у каталозі\)/ }));
    await userEvent.click(screen.getByRole("button", { name: "Застосувати" }));

    await waitFor(() => expect(fetchMock.mock.calls.some(([url, init]) => init?.method === "PUT" && String(url).endsWith("/sharing"))).toBe(true));
    const put = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT")!;
    expect(put[1]?.body).toBe(JSON.stringify({ visibility: "public", show_author: true }));
    expect(await screen.findByText("Збережено")).toBeInTheDocument();
  });

  it("shows a Notice for a missing or deleted entry", async () => {
    open({
      [`GET /api/v1/entries/${ID}`]: {
        status: 410,
        contentType: PROBLEM,
        body: problemBody(410, "gone", "Запис видалено", { detail: "Автор видалив цей запис." }),
      },
    });

    expect(await screen.findByRole("alert")).toHaveTextContent("Запис видалено");
  });
});
