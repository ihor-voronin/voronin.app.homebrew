import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { nav } from "../../app/navigation";
import { ME, stubApi } from "../../test/api";
import { ID, PROBLEM, SPELL_DRAFT, draftState, problemBody } from "../../test/fixtures";
import { REFERENCE_KEYS } from "../../test/referenceKeys";
import { renderAt } from "../../test/render";
import { EditorPage } from "./EditorPage";

const DRAFT = `/api/v1/entries/${ID}/draft`;
const KEY = `homebrew:draft:${ID}`;

function routes(extra: Parameters<typeof stubApi>[0] = {}) {
  return {
    "GET /api/v1/me": { status: 200, body: ME },
    [`GET ${DRAFT}`]: { status: 200, body: draftState() },
    [`PUT ${DRAFT}`]: { status: 200, body: { draft_rev: 2 } },
    ...extra,
  };
}

function renderEditor() {
  return renderAt(
    <Routes>
      <Route path="/e/:id/edit" element={<EditorPage />} />
    </Routes>,
    `/e/${ID}/edit`,
  );
}

async function nameField() {
  return (await screen.findByLabelText("Назва українською")) as HTMLInputElement;
}

async function typeName(value: string) {
  fireEvent.change(await nameField(), { target: { value } });
  await act(async () => {
    await vi.advanceTimersByTimeAsync(1100);
  });
}

describe("EditorPage", () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("its form has the technical id and name GA4 records, never the entry's id or name", async () => {
    stubApi(routes());
    renderEditor();
    await nameField();

    const forms = [...document.querySelectorAll("form")];
    expect(forms.map((form) => [form.id, form.getAttribute("name")])).toEqual([
      ["entry-editor", "entry-editor"],
      ["entry-publish", "entry-publish"],
    ]);
  });

  it("its forms' action is the route template, so GA4's form_destination carries no entry id", async () => {
    // At the real address: without an `action` attribute, `form.action` would be document.URL, id included.
    const before = window.location.href;
    window.history.replaceState(null, "", `/e/${ID}/edit`);
    try {
      stubApi(routes());
      renderEditor();
      await nameField();

      const forms = [...document.querySelectorAll("form")];
      expect(forms).toHaveLength(2);
      for (const form of forms) {
        expect(form.getAttribute("action")).toBe("/e/:id/edit");
        expect(form.action).not.toMatch(/hb-/);
      }
    } finally {
      window.history.replaceState(null, "", before);
    }
  });

  it("Enter in a text field submits nothing and opens no publish dialog", async () => {
    const fetchMock = stubApi(routes());
    renderEditor();

    const field = await nameField();
    fireEvent.submit(field.closest("form")!);
    fireEvent.keyDown(field, { key: "Enter" });

    expect(document.querySelector("dialog[open]")).toBeNull();
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/publish"))).toBe(false);
  });

  it("autosaves one second after the last change with draft_rev", async () => {
    const fetchMock = stubApi(routes());
    renderEditor();

    fireEvent.change(await nameField(), { target: { value: "Нова назва" } });
    expect(fetchMock.mock.calls.filter(([, init]) => init?.method === "PUT")).toHaveLength(0);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1100);
    });

    const put = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT");
    expect(put).toBeDefined();
    const body = JSON.parse(String(put?.[1]?.body));
    expect(body.draft_rev).toBe(1);
    expect(body.draft.name_uk).toBe("Нова назва");
    await waitFor(() => expect(screen.getByText("Збережено")).toBeInTheDocument());
    expect(localStorage.getItem(KEY)).toBeNull();
  });

  it("shows problems next to fields after a 422", async () => {
    stubApi(
      routes({
        [`PUT /api/v1/entries/${ID}/sharing`]: { status: 200, body: { visibility: "link", show_author: true } },
        [`POST /api/v1/entries/${ID}/publish`]: {
          status: 422,
          contentType: PROBLEM,
          body: problemBody(422, "invalid", "Запис ще не можна опублікувати", {
            problems: [
              { path: "data.casting_time", message: "Немає поля; невідоме значення пишіть як null" },
              { path: "id", message: "Id має бути homebrew/spell/hb-…" },
            ],
          }),
        },
      }),
    );
    renderEditor();

    await nameField();
    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Опублікувати" }));

    const field = await screen.findByLabelText("Час накладання");
    await waitFor(() => expect(field).toHaveAccessibleDescription(/Немає поля/));
    expect(field).toHaveAttribute("aria-invalid", "true");
    // The summary says how many and carries what no field shows.
    expect(screen.getByText("Запис ще не можна опублікувати")).toBeInTheDocument();
    expect(screen.getByText(/Id має бути/)).toBeInTheDocument();
  });

  it("shows a feature's effects problems on its card, a record feature's other problems in the summary", async () => {
    const subclass = {
      name_uk: "Шлях бурі",
      name_en: null,
      text_uk: "",
      data: { class: "barbarian", level: 3 },
      mechanics: null,
      features: [
        { name: "Пізнє", level: 6, text_uk: "", uses: null },
        {
          name: "Раннє",
          level: 3,
          text_uk: "",
          uses: null,
          effects: { format: 1, grants: [{ id: "bonus-1", type: "bonus", value: 1 }], coverage: "full" },
        },
      ],
    };
    stubApi(
      routes({
        [`GET ${DRAFT}`]: { status: 200, body: { ...draftState(subclass), category: "subclass" } },
        "GET /api/v1/reference/keys": { status: 200, body: REFERENCE_KEYS },
        [`PUT /api/v1/entries/${ID}/sharing`]: { status: 200, body: { visibility: "link", show_author: true } },
        [`POST /api/v1/entries/${ID}/publish`]: {
          status: 422,
          contentType: PROBLEM,
          body: problemBody(422, "invalid", "Запис ще не можна опублікувати", {
            problems: [
              { path: "features.1.effects.grants.0.target", message: "Немає обовʼязкового поля", code: "effect_invalid" },
              { path: "data.homebrew.features.1.text", message: "Текст уміння «Пізнє» порожній" },
            ],
          }),
        },
      }),
    );
    renderEditor();

    await nameField();
    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Опублікувати" }));

    const card = within(await screen.findByRole("group", { name: "Ефект 1: Бонус" }));
    await waitFor(() => expect(card.getByLabelText("До чого")).toHaveAccessibleDescription(/Немає обовʼязкового поля/));
    const summary = within(screen.getByText("Запис ще не можна опублікувати").closest(".vo-notice") as HTMLElement);
    expect(summary.getByText("Текст уміння «Пізнє» порожній")).toBeInTheDocument();
    expect(summary.queryByText("Немає обовʼязкового поля")).not.toBeInTheDocument();
  });

  it("shows a feature's over-long name and text under its own fields, not in the summary", async () => {
    const subclass = {
      name_uk: "Шлях бурі",
      name_en: null,
      text_uk: "",
      data: { class: "barbarian", level: 3 },
      mechanics: null,
      features: [{ name: "я".repeat(121), level: 3, text_uk: "Текст", uses: null }],
    };
    stubApi(
      routes({
        [`GET ${DRAFT}`]: { status: 200, body: { ...draftState(subclass), category: "subclass" } },
        "GET /api/v1/reference/keys": { status: 200, body: REFERENCE_KEYS },
        [`PUT /api/v1/entries/${ID}/sharing`]: { status: 200, body: { visibility: "link", show_author: true } },
        [`POST /api/v1/entries/${ID}/publish`]: {
          status: 422,
          contentType: PROBLEM,
          body: problemBody(422, "invalid", "Запис ще не можна опублікувати", {
            problems: [
              { path: "features.0.name", message: "Не довше 120 символів: зараз 121, скоротіть на 1" },
              { path: "features.0.text_uk", message: "Не довше 20\u00a0000 символів: зараз 20\u00a0001, скоротіть на 1" },
            ],
          }),
        },
      }),
    );
    renderEditor();

    const name = await screen.findByLabelText("Назва вміння");
    expect(name).toHaveAccessibleDescription(/121 \/ 120 — скоротіть на 1/);
    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Опублікувати" }));

    await waitFor(() => expect(name).toHaveAccessibleDescription(/Не довше 120 символів: зараз 121/));
    expect(screen.getByLabelText("Опис")).toHaveAccessibleDescription(/Не довше 20\u00a0000 символів/);
    const summary = within(screen.getByText("Запис ще не можна опублікувати").closest(".vo-notice") as HTMLElement);
    expect(summary.queryByText(/Не довше/)).not.toBeInTheDocument();
  });

  it("shows a taken name on the name field with the clashing name (409 name_taken)", async () => {
    const problems = [{ path: "name_uk", message: "Назва «Іскристий ланцюг» уже є у відкритому записі hb-otherentry: змініть назву", code: "name_taken" }];
    stubApi(
      routes({
        [`PUT /api/v1/entries/${ID}/sharing`]: { status: 200, body: { visibility: "public", show_author: true } },
        [`POST /api/v1/entries/${ID}/publish`]: {
          status: 409,
          contentType: PROBLEM,
          body: problemBody(409, "name_taken", "Назва «Іскристий ланцюг» уже зайнята", { problems, name: "Іскристий ланцюг", clash: "hb-otherentry" }),
        },
      }),
    );
    renderEditor();

    const name = await nameField();
    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Опублікувати" }));

    await waitFor(() => expect(name).toHaveAccessibleDescription(/Назва «Іскристий ланцюг» уже є у відкритому записі/));
    expect(name).toHaveAttribute("aria-invalid", "true");
  });

  it("on 409 offers reload and keeps the local text", async () => {
    stubApi(
      routes({
        [`PUT ${DRAFT}`]: {
          status: 409,
          contentType: PROBLEM,
          body: problemBody(409, "stale_draft", "Запис змінено в іншій вкладці"),
        },
      }),
    );
    const reload = vi.spyOn(nav, "reload").mockImplementation(() => {});
    renderEditor();

    await typeName("Моя правка");

    expect(await screen.findByText("Запис змінено в іншій вкладці")).toBeInTheDocument();
    expect((await nameField()).value).toBe("Моя правка");
    expect(localStorage.getItem(KEY)).toContain("Моя правка");
    await userEvent.click(screen.getByRole("button", { name: "Перезавантажити" }));
    expect(reload).toHaveBeenCalled();
  });

  it("drops a length problem once its field is edited: the counter and the error never disagree", async () => {
    const long = "я".repeat(135);
    stubApi(
      routes({
        [`GET ${DRAFT}`]: { status: 200, body: draftState({ ...SPELL_DRAFT, name_uk: long }) },
        [`PUT /api/v1/entries/${ID}/sharing`]: { status: 200, body: { visibility: "link", show_author: true } },
        [`POST /api/v1/entries/${ID}/publish`]: {
          status: 422,
          contentType: PROBLEM,
          body: problemBody(422, "invalid", "Запис ще не можна опублікувати", {
            problems: [
              { path: "name_uk", message: "Не довше 120 символів: зараз 135, скоротіть на 15", code: "too_long" },
              { path: "data.casting_time", message: "Немає поля; невідоме значення пишіть як null" },
            ],
          }),
        },
      }),
    );
    renderEditor();

    const name = await nameField();
    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Опублікувати" }));
    await waitFor(() => expect(name).toHaveAccessibleDescription(/зараз 135, скоротіть на 15/));

    // Still too long after an edit: the live counter and the editor's own error, not the stale «зараз 135».
    await typeName("я".repeat(130));
    expect(name).not.toHaveAccessibleDescription(/зараз 135/);
    expect(name).toHaveAccessibleDescription(/130 \/ 120 — скоротіть на 10/);
    expect(name).toHaveAttribute("aria-invalid", "true");

    // Within the limit: no error at all.
    await typeName("я".repeat(110));
    expect(name).not.toHaveAttribute("aria-invalid");
    expect(name).not.toHaveAccessibleDescription(/скоротіть/);
    // A problem of another kind stays until the next publish, as before.
    expect(screen.getByLabelText("Час накладання")).toHaveAccessibleDescription(/Немає поля/);
  });

  it("shows the contract's refusal of an over-long effect text under that field, and drops it once edited", async () => {
    const item = {
      name_uk: "Посох",
      name_en: null,
      text_uk: "Текст.",
      data: {
        item_type: "staff",
        magical: true,
        attunement: false,
        effects: { format: 1, grants: [{ id: "note-a", type: "note", place: "defenses", text: "я".repeat(505) }], coverage: "partial" },
      },
      mechanics: null,
      features: [],
    };
    stubApi(
      routes({
        [`GET ${DRAFT}`]: { status: 200, body: { ...draftState(item), category: "item" } },
        "GET /api/v1/reference/keys": { status: 200, body: REFERENCE_KEYS },
        [`PUT /api/v1/entries/${ID}/sharing`]: { status: 200, body: { visibility: "link", show_author: true } },
        [`POST /api/v1/entries/${ID}/publish`]: {
          status: 422,
          contentType: PROBLEM,
          body: problemBody(422, "invalid", "Запис ще не можна опублікувати", {
            problems: [
              { path: "data.effects.grants.0.text", message: "Не довше 500 символів: зараз 505, скоротіть на 5", code: "too_long" },
            ],
          }),
        },
      }),
    );
    renderEditor();

    const text = await screen.findByLabelText("Текст примітки");
    expect(text).toHaveValue("я".repeat(505)); // never cut: the counter shows the overflow
    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Опублікувати" }));
    await waitFor(() => expect(text).toHaveAccessibleDescription(/Не довше 500 символів: зараз 505, скоротіть на 5/));

    fireEvent.change(text, { target: { value: "я".repeat(400) } });

    expect(text).not.toHaveAccessibleDescription(/Не довше/);
    expect(text).not.toHaveAttribute("aria-invalid");
    expect(text).toHaveAccessibleDescription(/400 \/ 500/);
  });

  it("a feature's problems follow it: one before it taken out, then it renamed (no other feature's problem on it)", async () => {
    const effects = (id: string) => ({ format: 1, grants: [{ id, type: "bonus", value: 1 }], coverage: "full" });
    const subclass = {
      name_uk: "Шлях бурі",
      name_en: null,
      text_uk: "",
      data: { class: "barbarian", level: 3 },
      mechanics: null,
      features: [
        { name: "Перше", level: 3, text_uk: "", uses: null, effects: effects("bonus-1") },
        { name: "Друге", level: 6, text_uk: "", uses: null, effects: effects("bonus-2") },
      ],
    };
    stubApi(
      routes({
        [`GET ${DRAFT}`]: { status: 200, body: { ...draftState(subclass), category: "subclass" } },
        "GET /api/v1/reference/keys": { status: 200, body: REFERENCE_KEYS },
        [`PUT /api/v1/entries/${ID}/sharing`]: { status: 200, body: { visibility: "link", show_author: true } },
        [`POST /api/v1/entries/${ID}/publish`]: {
          status: 422,
          contentType: PROBLEM,
          body: problemBody(422, "invalid", "Запис ще не можна опублікувати", {
            problems: [
              { path: "features.0.effects.grants.0.target", message: "Проблема першого", code: "effect_invalid" },
              { path: "features.1.effects.grants.0.target", message: "Проблема другого", code: "effect_invalid" },
            ],
          }),
        },
      }),
    );
    renderEditor();

    await nameField();
    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Опублікувати" }));
    await waitFor(() => expect(screen.getAllByLabelText("До чого")[1]).toHaveAccessibleDescription(/Проблема другого/));

    await userEvent.click(screen.getByRole("button", { name: "Прибрати вміння «Перше»" }));
    const target = () => {
      const fields = screen.getAllByLabelText("До чого");
      expect(fields).toHaveLength(1);
      return fields[0];
    };
    expect(target()).toHaveAccessibleDescription(/Проблема другого/);
    expect(target()).not.toHaveAccessibleDescription(/Проблема першого/);

    fireEvent.change(screen.getByLabelText("Назва вміння"), { target: { value: "Друге, нове" } });
    expect(target()).toHaveAccessibleDescription(/Проблема другого/);
    expect(target()).not.toHaveAccessibleDescription(/Проблема першого/);
  });

  it("a starting-equipment row's problem goes with the row: «Додати предмет» after it does not put it on the next row", async () => {
    const background = {
      name_uk: "Портовий",
      name_en: null,
      text_uk: "",
      data: { feature: "Свій у порту" },
      mechanics: {
        starting_equipment: [{ _: [{ item: "lantern" }, { item: "Torch" }, { item: "Rope" }] }],
      },
      features: [],
    };
    stubApi(
      routes({
        [`GET ${DRAFT}`]: { status: 200, body: { ...draftState(background), category: "background" } },
        "GET /api/v1/reference/keys": { status: 200, body: REFERENCE_KEYS },
        [`PUT /api/v1/entries/${ID}/sharing`]: { status: 200, body: { visibility: "link", show_author: true } },
        [`POST /api/v1/entries/${ID}/publish`]: {
          status: 422,
          contentType: PROBLEM,
          body: problemBody(422, "invalid", "Запис ще не можна опублікувати", {
            problems: [
              { path: "mechanics.starting_equipment.0._.1.item", message: "Факел малими літерами" },
              { path: "mechanics.starting_equipment.0._.2.item", message: "Мотузка малими літерами" },
            ],
          }),
        },
      }),
    );
    renderEditor();

    await nameField();
    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Опублікувати" }));
    const list = () => within(screen.getByRole("group", { name: "Стартове спорядження" }));
    await waitFor(() => expect(list().getByText(/Рядок 2: Факел малими літерами/)).toBeInTheDocument());

    await userEvent.click(screen.getByRole("button", { name: "Прибрати предмет 2" }));
    expect(list().queryByText(/Факел/)).not.toBeInTheDocument();
    expect(list().getByText(/Рядок 2: Мотузка малими літерами/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Додати предмет" }));
    expect(list().queryByText(/Факел/)).not.toBeInTheDocument();
    expect(list().getByText(/Рядок 2: Мотузка малими літерами/)).toBeInTheDocument();
    expect(list().queryByText(/Рядок 3/)).not.toBeInTheDocument();
  });

  it("says plainly when a draft is too big to save", async () => {
    stubApi(
      routes({
        [`PUT ${DRAFT}`]: {
          status: 413,
          contentType: PROBLEM,
          body: problemBody(413, "too_large", "Чернетка завелика", {
            detail: "Чернетка займає 300 КБ, а можна не більше 256 КБ. Скоротіть текст.",
          }),
        },
      }),
    );
    renderEditor();

    await typeName("Нова назва");

    expect(await screen.findByText("Чернетка завелика")).toBeInTheDocument();
    expect(screen.getByText(/Чернетка займає 300 КБ, а можна не більше 256 КБ/)).toBeInTheDocument();
    expect(screen.getByText(/Зміни лишилися в цьому браузері/)).toBeInTheDocument();
  });

  it("restores an unsaved draft from localStorage after a failed save", async () => {
    const failing = {
      [`PUT ${DRAFT}`]: {
        status: 500,
        contentType: PROBLEM,
        body: problemBody(500, "internal", "Сервіс тимчасово недоступний"),
      },
    };
    stubApi(routes(failing));
    const first = renderEditor();

    await typeName("Несхоронена назва");
    await screen.findByText("Не вдалося зберегти");
    expect(localStorage.getItem(KEY)).toContain("Несхоронена назва");
    first.unmount();

    // A reload: the server still has the old draft (and still fails), the browser has the newer one.
    stubApi(routes(failing));
    renderEditor();

    expect((await nameField()).value).toBe(SPELL_DRAFT.name_uk);
    expect(await screen.findByText("Є незбережені зміни з цього браузера")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Відновити" }));
    expect((await nameField()).value).toBe("Несхоронена назва");
    expect(screen.queryByText("Є незбережені зміни з цього браузера")).not.toBeInTheDocument();
  });

  it("«Відновити» after a refused publish clears the publish's problems: they were found in another draft", async () => {
    const local = { ...SPELL_DRAFT, name_uk: "Локальна", data: { ...SPELL_DRAFT.data, casting_time: "1 бонусна дія" } };
    localStorage.setItem(KEY, JSON.stringify({ draft: local, rev: 1 }));
    stubApi(
      routes({
        [`PUT /api/v1/entries/${ID}/sharing`]: { status: 200, body: { visibility: "link", show_author: true } },
        [`POST /api/v1/entries/${ID}/publish`]: {
          status: 422,
          contentType: PROBLEM,
          body: problemBody(422, "invalid", "Запис ще не можна опублікувати", {
            problems: [
              { path: "data.casting_time", message: "Немає поля; невідоме значення пишіть як null" },
              { path: "data.classes.1", message: "Клас — як у довіднику dnd" },
            ],
          }),
        },
      }),
    );
    renderEditor();

    await nameField();
    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Опублікувати" }));
    const field = await screen.findByLabelText("Час накладання");
    await waitFor(() => expect(field).toHaveAccessibleDescription(/Немає поля/));

    await userEvent.click(screen.getByRole("button", { name: "Відновити" }));

    expect((await nameField()).value).toBe("Локальна");
    expect(screen.getByLabelText("Час накладання")).not.toHaveAccessibleDescription(/Немає поля/);
    expect(screen.queryByText(/Клас — як у довіднику/)).not.toBeInTheDocument();
    expect(screen.queryByText("Запис ще не можна опублікувати")).not.toBeInTheDocument();
  });

  it("drops the local copy on «Відкинути»", async () => {
    localStorage.setItem(KEY, JSON.stringify({ draft: { ...SPELL_DRAFT, name_uk: "Старе" }, rev: 1 }));
    stubApi(routes());
    renderEditor();

    await userEvent.click(await screen.findByRole("button", { name: "Відкинути" }));

    expect(localStorage.getItem(KEY)).toBeNull();
    expect((await nameField()).value).toBe(SPELL_DRAFT.name_uk);
  });

  it("has «Редагувати» and «Перегляд» tabs for a phone, the preview being the card", async () => {
    stubApi(routes());
    renderEditor();

    await nameField();
    expect(screen.getByRole("tab", { name: "Редагувати" })).toHaveAttribute("aria-selected", "true");
    await userEvent.click(screen.getByRole("tab", { name: "Перегляд" }));
    expect(screen.getByRole("heading", { level: 2, name: SPELL_DRAFT.name_uk })).toBeInTheDocument();
  });

  it("after publishing drops the cached card and refreshes the lists", async () => {
    stubApi(
      routes({
        [`PUT /api/v1/entries/${ID}/sharing`]: { status: 200, body: { visibility: "link", show_author: true } },
        [`POST /api/v1/entries/${ID}/publish`]: { status: 200, body: { n: 2, changed: true, problems: [] } },
      }),
    );
    const { client } = renderEditor();
    client.setQueryData(["entry", ID], { id: ID, latest_version: 1 });
    client.setQueryData(["mine"], { entries: [] });
    client.setQueryData(["library"], { items: [] });

    await nameField();
    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Опублікувати" }));

    await waitFor(() => expect(client.getQueryData(["entry", ID])).toBeUndefined());
    expect(client.getQueryState(["mine"])?.isInvalidated).toBe(true);
    expect(client.getQueryState(["library"])?.isInvalidated).toBe(true);
  });

  it("moves between its tabs with the arrow keys, Home and End (roving tabindex)", async () => {
    stubApi(routes());
    renderEditor();
    await nameField();

    const edit = screen.getByRole("tab", { name: "Редагувати" });
    const preview = screen.getByRole("tab", { name: "Перегляд" });
    expect(edit).toHaveAttribute("aria-controls", "editor-panes");
    expect([edit.tabIndex, preview.tabIndex]).toEqual([0, -1]);

    edit.focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(preview).toHaveAttribute("aria-selected", "true");
    expect(preview).toHaveFocus();
    expect([edit.tabIndex, preview.tabIndex]).toEqual([-1, 0]);
    expect(document.getElementById("editor-panes")).toHaveAttribute("data-pane", "preview");

    await userEvent.keyboard("{ArrowRight}"); // wraps round
    expect(edit).toHaveAttribute("aria-selected", "true");
    expect(edit).toHaveFocus();
    await userEvent.keyboard("{End}");
    expect(preview).toHaveFocus();
    await userEvent.keyboard("{Home}");
    expect(edit).toHaveFocus();
    await userEvent.keyboard("{ArrowLeft}");
    expect(preview).toHaveAttribute("aria-selected", "true");
  });
});

describe("EditorPage preview «Мови»", () => {
  it("the preview card of a background names its languages by dnd's labels", async () => {
    const background = {
      name_uk: "Портовий",
      text_uk: "",
      data: { feature: "Свій у порту" },
      mechanics: { languages: ["elvish"], languages_any_standard: 1 },
      features: [],
    };
    stubApi(
      routes({
        [`GET ${DRAFT}`]: { status: 200, body: { ...draftState(background), category: "background" } },
        "GET /api/v1/reference/keys": { status: 200, body: REFERENCE_KEYS },
      }),
    );
    renderEditor();

    const preview = within(await screen.findByRole("complementary", { name: "Перегляд картки" }));
    const term = await preview.findByText("Мови");
    expect(term.closest("div")).toHaveTextContent("Ельфійська, 1 на вибір");
  });
});
