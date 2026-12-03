import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ME, NOT_SIGNED_IN, stubApi } from "../../test/api";
import { nav } from "../../app/navigation";
import { ID, PROBLEM, libraryItem, problemBody } from "../../test/fixtures";
import { REFERENCE_KEYS } from "../../test/referenceKeys";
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

const SOURCE = {
  document_key: "deepm",
  document_title: "Deep Magic for 5th Edition",
  publisher: "Kobold Press",
  authors: "Dan Dillon, Chris Harris",
  game_system: "5e-2014",
  license: "OGL-1.0a",
  url: "https://open5e.com/spells/deepm_abhorrent-apparition",
};
const FORK_ID = "hb-bbbbbbbbbb";

function renderCard(path = `/e/${ID}`) {
  renderAt(
    <Routes>
      <Route path="/e/:id" element={<CardPage />} />
      <Route path="/e/:id/edit" element={<p>Редактор копії</p>} />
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

describe("CardPage: the source of an open material", () => {
  function importedCard(source: object | null = SOURCE, over: object = {}, signedIn = false) {
    stubApi({
      "GET /api/v1/me": signedIn ? { status: 200, body: ME } : NOT_SIGNED_IN,
      [`GET /api/v1/entries/${ID}`]: {
        status: 200,
        body: entry("spell", {
          visibility: "public",
          author: { name: "Відкриті матеріали", picture: null },
          source,
          based_on: null,
          ...over,
        }),
      },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: SPELL },
      "GET /api/v1/library/me": { status: 200, body: { items: [] } },
      [`POST /api/v1/entries/${ID}/fork`]: { status: 201, body: { id: FORK_ID, draft_rev: 1 } },
    });
    renderCard();
  }

  it("credits the book, publisher, authors, license and the original, and says it is a translation", async () => {
    importedCard();

    const block = await screen.findByRole("region", { name: "Джерело" });
    expect(block).toHaveTextContent(
      "Джерело: Deep Magic for 5th Edition, Kobold Press · Автори: Dan Dillon, Chris Harris · Ліцензія: OGL-1.0a · Оригінал ↗",
    );
    expect(block).toHaveTextContent("Переклад українською: homebrew.voronin.app (перекладено й адаптовано)");
    expect(within(block).getByRole("link", { name: "OGL-1.0a" })).toHaveAttribute("href", "/licenses#deepm");
  });

  it("the original opens in a new tab with noopener noreferrer, and no link on the page carries an entry id", async () => {
    importedCard();

    const original = await screen.findByRole("link", { name: "Оригінал (нове вікно)" }); // not «↗» to a screen reader
    expect(original).toHaveAttribute("href", SOURCE.url);
    expect(original).toHaveAttribute("target", "_blank");
    expect(original).toHaveAttribute("rel", "noopener noreferrer");
    expect(document.querySelector("a[href*='hb-'], [download]")).toBeNull();
  });

  it("an address that is not http(s) is never a link", async () => {
    importedCard({ ...SOURCE, url: "javascript:alert(1)" });

    const block = await screen.findByRole("region", { name: "Джерело" });
    expect(within(block).queryByRole("link", { name: /Оригінал/ })).not.toBeInTheDocument();
    expect(document.querySelector("a[href^='javascript']")).toBeNull();
  });

  it("leaves out an empty publisher or authors instead of printing a gap", async () => {
    importedCard({ ...SOURCE, publisher: "", authors: "" });

    const block = await screen.findByRole("region", { name: "Джерело" });
    expect(block).toHaveTextContent("Джерело: Deep Magic for 5th Edition · Ліцензія: OGL-1.0a · Оригінал ↗");
  });

  it("marks another system", async () => {
    importedCard({ ...SOURCE, game_system: "a5e" });
    expect(await screen.findByText("Інша система: Advanced 5th Edition")).toBeInTheDocument();
  });

  it("marks the 2024 rules", async () => {
    importedCard({ ...SOURCE, game_system: "5e-2024" });
    expect(await screen.findByText("Правила 2024")).toBeInTheDocument();
  });

  it("has no system marker for 5e 2014", async () => {
    importedCard();
    await screen.findByRole("region", { name: "Джерело" });
    expect(screen.queryByText(/Інша система|Правила 2024/)).not.toBeInTheDocument();
  });

  it("a user's entry shows no source and no copy button", async () => {
    importedCard(null);
    await screen.findByRole("heading", { level: 1, name: "Іскристий ланцюг" });

    expect(screen.queryByRole("region", { name: "Джерело" })).not.toBeInTheDocument();
    expect(screen.queryByText(/Переклад українською/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Створити копію" })).not.toBeInTheDocument();
  });

  it("a fork says «На основі» with the same fields and has no copy button", async () => {
    importedCard(null, { based_on: { ...SOURCE, game_system: "a5e" } });

    const block = await screen.findByRole("region", { name: "Джерело" });
    expect(block).toHaveTextContent(
      "На основі: Deep Magic for 5th Edition, Kobold Press · Автори: Dan Dillon, Chris Harris · Ліцензія: OGL-1.0a · Оригінал ↗",
    );
    expect(block).not.toHaveTextContent("Джерело:");
    expect(block).toHaveTextContent("Переклад українською: homebrew.voronin.app (перекладено й адаптовано)");
    expect(screen.getByText("Інша система: Advanced 5th Edition")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Створити копію" })).not.toBeInTheDocument();
  });

  it("«Створити копію» forks as a signed-in reader and opens the copy in the editor", async () => {
    importedCard(SOURCE, {}, true);

    await userEvent.click(await screen.findByRole("button", { name: "Створити копію" }));

    expect(await screen.findByText("Редактор копії")).toBeInTheDocument();
  });

  it("anonymous «Створити копію» goes through sign-in and back to this card (a button: no entry id in an href)", async () => {
    const goto = vi.spyOn(nav, "goto").mockImplementation(() => undefined);
    importedCard();

    const button = await screen.findByRole("button", { name: "Створити копію" });
    await waitFor(() => expect(button).toBeEnabled());
    await userEvent.click(button);

    expect(goto).toHaveBeenCalledWith(`/api/v1/auth/login?return_to=${encodeURIComponent(`/e/${ID}`)}`);
  });

  it("the author of a copy does not see the button on their own card", async () => {
    importedCard(SOURCE, { show_author: true }, true);

    await screen.findByRole("link", { name: "Редагувати" });
    expect(screen.queryByRole("button", { name: "Створити копію" })).not.toBeInTheDocument();
  });

  it("a failed copy says so and keeps the card", async () => {
    stubApi({
      "GET /api/v1/me": { status: 200, body: ME },
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("spell", { visibility: "public", source: SOURCE, based_on: null }) },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: SPELL },
      "GET /api/v1/library/me": { status: 200, body: { items: [] } },
      [`POST /api/v1/entries/${ID}/fork`]: { status: 409, contentType: PROBLEM, body: problemBody(409, "limit", "Забагато записів") },
    });
    renderCard();

    await userEvent.click(await screen.findByRole("button", { name: "Створити копію" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Забагато записів"); // the server's reason
    expect(screen.getByRole("heading", { level: 1, name: "Іскристий ланцюг" })).toBeInTheDocument();
  });

  it("a copy over the entry limit says which limit, not «try in a minute»", async () => {
    stubApi({
      "GET /api/v1/me": { status: 200, body: ME },
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("spell", { visibility: "public", source: SOURCE, based_on: null }) },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: SPELL },
      "GET /api/v1/library/me": { status: 200, body: { items: [] } },
      [`POST /api/v1/entries/${ID}/fork`]: {
        status: 429,
        contentType: PROBLEM,
        body: problemBody(429, "limit", "Ліміт вичерпано", { detail: "Не більше 200 записів на автора." }),
      },
    });
    renderCard();

    await userEvent.click(await screen.findByRole("button", { name: "Створити копію" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Ліміт вичерпано");
    expect(alert).toHaveTextContent("Не більше 200 записів на автора.");
    expect(alert).not.toHaveTextContent("за хвилину");
  });
});

describe("CardPage: what the entry gives", () => {
  const CLOAK = {
    compendium: {
      category: "item",
      name_uk: "Латні обладунки Сходу",
      text_uk: "Обладунок.",
      data: {
        item_type: "armor",
        rarity: "rare",
        item_base: { kind: "armor", key: "plate" },
        magic_bonus: 1,
        effects: {
          format: 1,
          charges: { max: 7, recharge: { on: "dawn", amount: "1d6+1" } },
          grants: [{ id: "dv", type: "sense", sense: "darkvision", range: 60, mode: "set" }],
          coverage: "partial",
        },
      },
    },
    mechanics: null,
  };

  it("lists the rows, the base with its bonus, the charges and the badge, for a guest", async () => {
    open({
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("item") },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: CLOAK },
      "GET /api/v1/reference/keys": { status: 200, body: REFERENCE_KEYS },
    });

    expect(await screen.findByRole("heading", { level: 2, name: "Що дає на листі" })).toBeInTheDocument();
    expect(await screen.findByText("Латна броня +1")).toBeInTheDocument();
    expect(screen.getByText("7 зарядів · відновлюються на світанку: 1к6+1")).toBeInTheDocument();
    expect(screen.getByText(/^Темний зір 60 фт — від предмета «Латні обладунки Сходу»$/)).toBeInTheDocument();
    expect(screen.getByText("Частково автоматично")).toBeInTheDocument();
  });

  it("groups a class's feature effects under the feature and its level", async () => {
    const klass = {
      compendium: {
        category: "class",
        name_uk: "Вартовий",
        text_uk: "Клас.",
        data: {
          homebrew: {
            features: [
              {
                name: "Нічний зір",
                level: 3,
                text_uk: "…",
                uses: null,
                effects: { format: 1, grants: [{ id: "dv", type: "sense", sense: "darkvision", range: 60, mode: "set" }], coverage: "full" },
              },
              { name: "Без ефектів", level: 1, text_uk: "…", uses: null },
            ],
          },
        },
      },
      mechanics: null,
    };
    open({
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("class") },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: klass },
      "GET /api/v1/reference/keys": { status: 200, body: REFERENCE_KEYS },
    });

    expect(await screen.findByRole("heading", { level: 3, name: "Нічний зір · 3-й рівень" })).toBeInTheDocument();
    expect(screen.getByText("Автоматично на листі")).toBeInTheDocument();
    expect(screen.queryByText(/Без ефектів/)).not.toBeInTheDocument();
  });

  it("shows nothing for an entry without effects, and still shows the rows when the labels cannot be loaded", async () => {
    open({
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("spell") },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: SPELL },
    });
    await screen.findByRole("heading", { level: 1, name: "Іскристий ланцюг" });
    expect(screen.queryByText("Що дає на листі")).not.toBeInTheDocument();
  });

  it("works without the keys endpoint: the keys stand in for the labels", async () => {
    open({
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("item") },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: CLOAK },
    });

    expect(await screen.findByText("Що дає на листі")).toBeInTheDocument();
    expect(await screen.findByText("Обладунок +1")).toBeInTheDocument();
  });

  it("names spells in Ukrainian: dnd's name for a book spell, the entry's name_uk for a homebrew one, never an id", async () => {
    const SPELL_ID = "hb-ccccccccc1";
    const GONE_ID = "hb-ddddddddd2";
    const wand = {
      compendium: {
        category: "feat",
        name_uk: "Дар",
        text_uk: "Дар.",
        data: {
          effects: {
            format: 1,
            grants: [
              { id: "a", type: "spell", spell: { name_en: "Fireball" } },
              { id: "b", type: "spell", spell: { homebrew: SPELL_ID } },
              { id: "c", type: "spell", spell: { homebrew: GONE_ID } },
            ],
            coverage: "full",
          },
        },
      },
      mechanics: null,
    };
    open({
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("feat") },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: wand },
      "GET /api/v1/reference/keys": { status: 200, body: REFERENCE_KEYS },
      "GET /api/v1/reference/spells": { status: 200, body: [{ name_uk: "Вогняна куля", name_en: "Fireball" }] },
      [`GET /api/v1/entries/${SPELL_ID}`]: { status: 200, body: entry("spell", { id: SPELL_ID }) },
      [`GET /api/v1/entries/${SPELL_ID}/versions/3`]: { status: 200, body: SPELL },
    });

    expect(await screen.findByText(/^Закляття: Вогняна куля — /)).toBeInTheDocument();
    expect(await screen.findByText(/^Закляття: Іскристий ланцюг — /)).toBeInTheDocument();
    expect(await screen.findByText(/^Закляття: закляття — /)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/hb-/);
  });
});

describe("CardPage «Мови»", () => {
  const SPECIES = {
    compendium: { category: "species", name_uk: "Морозянин", text_uk: "Вид.", data: { size: "medium", speed: 30 } },
    mechanics: {
      languages: ["common", "elvish"],
      languages_custom: [{ name_en: "Auran", name_uk: "ауранська" }],
      languages_any_standard: 1,
      languages_custom_any: [{ count: 2, text_uk: "мертві мови" }],
    },
  };

  it("names a species' languages by dnd's labels", async () => {
    open({
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("species") },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: SPECIES },
      "GET /api/v1/reference/keys": { status: 200, body: REFERENCE_KEYS },
    });

    const term = await screen.findByText("Мови");
    expect(term.closest("div")).toHaveTextContent("Спільна, ельфійська, ауранська, 1 на вибір, 2: мертві мови");
  });

  it("without the keys endpoint (after its one retry) the keys stand in for the labels", async () => {
    open({
      [`GET /api/v1/entries/${ID}`]: { status: 200, body: entry("species") },
      [`GET /api/v1/entries/${ID}/versions/3`]: { status: 200, body: SPECIES },
    });

    const term = await screen.findByText("Мови", {}, { timeout: 4000 });
    expect(term.closest("div")).toHaveTextContent("Common, elvish, ауранська, 1 на вибір, 2: мертві мови");
  });
});
