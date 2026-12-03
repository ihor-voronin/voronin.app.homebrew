import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes, useLocation } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { nav } from "../../app/navigation";
import { ME, NOT_SIGNED_IN, stubApi } from "../../test/api";
import { PROBLEM, problemBody } from "../../test/fixtures";
import { gtagEvents, grantConsent } from "../../test/gtag";
import { REFERENCE_KEYS } from "../../test/referenceKeys";
import { renderAt } from "../../test/render";
import { CatalogPage, paramsOf } from "./CatalogPage";

const ITEM = {
  id: "hb-aaaaaaaaaa",
  kind: "spell",
  name_uk: "Іскристий ланцюг",
  name_en: "Sparking Chain",
  line: "Закляття, 2-й рівень, втілення",
  author: "Ігор",
  version: 2,
};
const OTHER = { ...ITEM, id: "hb-bbbbbbbbbb", kind: "item", name_uk: "Жезл бурі", line: "Предмет, рідкісний", author: null };

function page(over: object = {}) {
  return { items: [ITEM, OTHER], page: 1, pages: 1, total: 2, ...over };
}

function Where() {
  const { pathname, search } = useLocation();
  return <output data-testid="where">{pathname + search}</output>;
}

function open(routes: Parameters<typeof stubApi>[0], path = "/catalog") {
  const fetchMock = stubApi(routes);
  renderAt(
    <>
      <Routes>
        <Route path="/catalog" element={<CatalogPage />} />
      </Routes>
      <Where />
    </>,
    path,
  );
  return fetchMock;
}

/** A result's whole row: its link to the card is the name, the rest of the row is around it. */
function rowOf(link: HTMLElement): HTMLElement {
  const row = link.closest("li");
  if (!row) throw new Error("not in a result row");
  return row;
}

function catalogCalls(fetchMock: ReturnType<typeof stubApi>): string[] {
  return fetchMock.mock.calls.map(([url]) => String(url)).filter((url) => url.startsWith("/api/v1/catalog"));
}

const GUEST = { "GET /api/v1/me": NOT_SIGNED_IN };
const SIGNED = { "GET /api/v1/me": { status: 200, body: ME } };

describe("CatalogPage", () => {
  it("renders the results as they come: name, the ready-made line, the author, a link to the card", async () => {
    open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } });

    const first = await screen.findByRole("link", { name: "Іскристий ланцюг" });
    expect(first).toHaveAttribute("href", "/e/hb-aaaaaaaaaa");
    expect(rowOf(first)).toHaveTextContent("Закляття, 2-й рівень, втілення");
    expect(rowOf(first)).toHaveTextContent("Ігор");
    expect(screen.getByRole("link", { name: /Жезл бурі/ })).toHaveAttribute("href", "/e/hb-bbbbbbbbbb");
    expect(screen.getByRole("heading", { level: 1, name: "Каталог" })).toBeInTheDocument();
  });

  it("marks a result of another system or the 2024 rules, and nothing for 5e 2014 or a user's entry", async () => {
    const a5e = { ...ITEM, id: "hb-cccccccccc", name_uk: "Чари A5E", game_system: "a5e" };
    const rules = { ...ITEM, id: "hb-dddddddddd", name_uk: "Чари 2024", game_system: "5e-2024" };
    const classic = { ...ITEM, id: "hb-eeeeeeeeee", name_uk: "Чари класичні", game_system: "5e-2014" };
    open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page({ items: [a5e, rules, classic, OTHER], total: 4 }) } });

    expect(rowOf(await screen.findByRole("link", { name: /Чари A5E/ }))).toHaveTextContent("Інша система: Advanced 5th Edition");
    expect(rowOf(screen.getByRole("link", { name: /Чари 2024/ }))).toHaveTextContent("Правила 2024");
    expect(rowOf(screen.getByRole("link", { name: /Чари класичні/ }))).not.toHaveTextContent(/Інша система|Правила 2024/);
    expect(rowOf(screen.getByRole("link", { name: /Жезл бурі/ }))).not.toHaveTextContent(/Інша система|Правила 2024/);
  });

  it("reads q, kind, level and page from the address and asks the API for them", async () => {
    const fetchMock = open(
      { ...SIGNED, "GET /api/v1/catalog": { status: 200, body: page({ page: 2, pages: 3, total: 60 }) } },
      "/catalog?q=вогонь&kind=spell&level=3&page=2",
    );
    await screen.findByRole("link", { name: /Іскристий ланцюг/ });

    const url = new URL(catalogCalls(fetchMock)[0], "http://x");
    expect(Object.fromEntries(url.searchParams)).toEqual({ q: "вогонь", kind: "spell", level: "3", page: "2" });
    expect(screen.getByRole("searchbox")).toHaveValue("вогонь");
  });

  it("typing updates ?q= after 300 ms of quiet, and Enter at once", async () => {
    open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } });
    await screen.findByRole("link", { name: /Іскристий ланцюг/ });
    vi.useFakeTimers();
    try {
      fireEvent.change(screen.getByRole("searchbox"), { target: { value: "вог" } });
      expect(screen.getByTestId("where")).toHaveTextContent(/^\/catalog$/);
      act(() => {
        vi.advanceTimersByTime(299);
      });
      expect(screen.getByTestId("where")).toHaveTextContent(/^\/catalog$/);
      act(() => {
        vi.advanceTimersByTime(2);
      });
      expect(screen.getByTestId("where")).toHaveTextContent(`/catalog?q=${encodeURIComponent("вог")}`);

      fireEvent.change(screen.getByRole("searchbox"), { target: { value: "вогонь" } });
      fireEvent.submit(screen.getByRole("searchbox"));
      expect(screen.getByTestId("where")).toHaveTextContent(`/catalog?q=${encodeURIComponent("вогонь")}`);
    } finally {
      vi.useRealTimers();
    }
  });

  it("an empty ?level= is no level filter, not cantrips", async () => {
    open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } }, "/catalog?kind=spell&level=");
    await screen.findByRole("link", { name: /Іскристий ланцюг/ });

    expect(paramsOf(new URLSearchParams("kind=spell&level="))).toMatchObject({ kind: "spell", level: null });
    expect(paramsOf(new URLSearchParams("kind=spell&level=0")).level).toBe(0);
  });

  it("opens with the kind from the address selected (the home page's kind buttons): its chip and its results", async () => {
    const story = { ...ITEM, id: "hb-ffffffffff", kind: "background", name_uk: "Мандрівний оповідач", line: "Передісторія" };
    const fetchMock = open(
      { ...GUEST, "GET /api/v1/catalog": { status: 200, body: page({ items: [story], total: 1 }) } },
      "/catalog?kind=background",
    );

    expect(await screen.findByRole("link", { name: /Мандрівний оповідач/ })).toHaveAttribute("href", "/e/hb-ffffffffff");
    expect(screen.getByRole("button", { name: "Передісторії" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Закляття" })).toHaveAttribute("aria-pressed", "false");
    const url = new URL(catalogCalls(fetchMock)[0], "http://x");
    expect(Object.fromEntries(url.searchParams)).toEqual({ kind: "background" });
  });

  it("kind chips set ?kind= (and toggle it off), dropping the filters of the other kind", async () => {
    const user = userEvent.setup();
    open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } }, "/catalog?kind=spell&level=2");
    await screen.findByRole("link", { name: /Іскристий ланцюг/ });

    const items = screen.getByRole("button", { name: "Предмети" });
    expect(screen.getByRole("button", { name: "Закляття" })).toHaveAttribute("aria-pressed", "true");
    await user.click(items);
    expect(screen.getByTestId("where")).toHaveTextContent(/^\/catalog\?kind=item$/);
    expect(items).toHaveAttribute("aria-pressed", "true");
    await user.click(items);
    expect(screen.getByTestId("where")).toHaveTextContent(/^\/catalog$/);
  });

  it("the kinds are one row of icon chips: the icon is decoration, the chip is named by its words", async () => {
    open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } });
    await screen.findByRole("link", { name: /Іскристий ланцюг/ });

    const row = screen.getByRole("group", { name: "Тип запису" });
    expect(row).toHaveClass("app-kinds");
    const chips = Array.from(row.querySelectorAll("button"));
    expect(chips.map((chip) => chip.textContent)).toEqual([
      "Закляття", "Предмети", "Риси", "Додаткові риси", "Передісторії", "Класи", "Підкласи", "Види",
    ]);
    for (const chip of chips) {
      const icon = chip.querySelector("svg");
      expect(icon).toHaveAttribute("aria-hidden", "true");
      expect(icon?.querySelectorAll("path").length).toBeGreaterThan(0);
    }
  });

  it("«Шукати й в описі» sets ?in_text=1, asks the API for it, and goes back to page 1", async () => {
    const user = userEvent.setup();
    const fetchMock = open(
      { ...SIGNED, "GET /api/v1/catalog": { status: 200, body: page({ pages: 3, total: 60 }) } },
      "/catalog?q=вогонь&page=2",
    );
    await screen.findByRole("link", { name: /Іскристий ланцюг/ });
    const toggle = screen.getByRole("switch", { name: "Шукати й в описі" });
    expect(toggle).not.toBeChecked();

    await user.click(toggle);
    expect(screen.getByTestId("where")).toHaveTextContent(`/catalog?q=${encodeURIComponent("вогонь")}&in_text=1`);
    expect(toggle).toBeChecked();
    await waitFor(() => expect(catalogCalls(fetchMock).some((url) => url.includes("in_text=1"))).toBe(true));

    await user.click(toggle);
    expect(screen.getByTestId("where")).toHaveTextContent(`/catalog?q=${encodeURIComponent("вогонь")}`);
  });

  it("the sort select: «Нові» by default, the others in ?sort=, an unknown one is «Нові»", async () => {
    const user = userEvent.setup();
    const fetchMock = open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } }, "/catalog?kind=spell");
    await screen.findByRole("link", { name: /Іскристий ланцюг/ });
    const select = screen.getByLabelText("Сортування");
    expect(select).toHaveValue("new");
    expect(Array.from((select as HTMLSelectElement).options).map((option) => option.text)).toEqual([
      "Нові", "За назвою", "Найчастіше додають",
    ]);

    await user.selectOptions(select, "popular");
    expect(screen.getByTestId("where")).toHaveTextContent(/^\/catalog\?kind=spell&sort=popular$/);
    await waitFor(() => expect(catalogCalls(fetchMock).some((url) => url.includes("sort=popular"))).toBe(true));
    await user.selectOptions(select, "new");
    expect(screen.getByTestId("where")).toHaveTextContent(/^\/catalog\?kind=spell$/);

    expect(paramsOf(new URLSearchParams("sort=name")).sort).toBe("name");
    expect(paramsOf(new URLSearchParams("sort=rating")).sort).toBe("new");
    expect(paramsOf(new URLSearchParams("in_text=yes")).in_text).toBe(false);
  });

  it("with a query the default sort says «Найкращі збіги»", async () => {
    open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } }, "/catalog?q=вогонь");
    await screen.findByRole("link", { name: /Іскристий ланцюг/ });

    const select = screen.getByLabelText("Сортування") as HTMLSelectElement;
    expect(select).toHaveValue("new");
    expect(Array.from(select.options).map((option) => option.text)).toEqual([
      "Найкращі збіги", "За назвою", "Найчастіше додають",
    ]);
  });

  it("«додали N» shows from five players up", async () => {
    const held = { ...ITEM, id: "hb-cccccccccc", name_uk: "Улюблене", added: 42 };
    const few = { ...OTHER, id: "hb-dddddddddd", name_uk: "Рідкісне", added: 4 };
    const none = { ...OTHER, id: "hb-eeeeeeeeee", name_uk: "Нове", added: null };
    open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page({ items: [held, few, none], total: 3 }) } });

    expect(rowOf(await screen.findByRole("link", { name: /Улюблене/ }))).toHaveTextContent("Закляття, 2-й рівень, втілення · Ігор · додали 42");
    expect(rowOf(screen.getByRole("link", { name: /Рідкісне/ }))).not.toHaveTextContent("додали");
    expect(rowOf(screen.getByRole("link", { name: /Нове/ }))).not.toHaveTextContent("додали");
  });

  it("shows the level select only for spells and the rarity select only for items", async () => {
    const user = userEvent.setup();
    open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } });
    await screen.findByRole("link", { name: /Іскристий ланцюг/ });
    expect(screen.queryByLabelText("Рівень")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Рідкість")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Закляття" }));
    await user.selectOptions(screen.getByLabelText("Рівень"), "3");
    expect(screen.getByTestId("where")).toHaveTextContent(/^\/catalog\?kind=spell&level=3$/);
    expect(screen.queryByLabelText("Рідкість")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Предмети" }));
    expect(screen.queryByLabelText("Рівень")).not.toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Рідкість"), "very rare");
    expect(screen.getByTestId("where")).toHaveTextContent(/^\/catalog\?kind=item&rarity=very\+rare$/);
  });

  it("anonymous: no pager, a «Увійдіть, щоб побачити всі N» link back to the same address", async () => {
    open(
      { ...GUEST, "GET /api/v1/catalog": { status: 200, body: page({ pages: 4, total: 90 }) } },
      "/catalog?q=вогонь&kind=spell",
    );
    const link = await screen.findByRole("link", { name: "Увійдіть, щоб побачити всі 90" });

    const target = `/catalog?q=${encodeURIComponent("вогонь")}&kind=spell`;
    expect(link).toHaveAttribute("href", `/api/v1/auth/login?return_to=${encodeURIComponent(target)}`);
    expect(screen.queryByRole("navigation", { name: "Сторінки" })).not.toBeInTheDocument();
  });

  it("anonymous with one page: neither the prompt nor a pager", async () => {
    open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } });
    await screen.findByRole("link", { name: /Іскристий ланцюг/ });
    expect(screen.queryByRole("link", { name: /Увійдіть/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Сторінки" })).not.toBeInTheDocument();
  });

  it("signed in: a pager moves ?page=", async () => {
    const user = userEvent.setup();
    open({ ...SIGNED, "GET /api/v1/catalog": { status: 200, body: page({ pages: 3, total: 60 }) } }, "/catalog?kind=spell");
    await screen.findByRole("link", { name: /Іскристий ланцюг/ });

    const pager = screen.getByRole("navigation", { name: "Сторінки" });
    expect(pager).toHaveTextContent("Сторінка 1 з 3");
    expect(screen.getByRole("button", { name: "Назад" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Далі" }));
    expect(screen.getByTestId("where")).toHaveTextContent(/^\/catalog\?kind=spell&page=2$/);
  });

  it("anonymous at ?page=2: the API's 401 sign_in_required is a sign-in prompt, not an error page", async () => {
    open(
      {
        ...GUEST,
        "GET /api/v1/catalog": {
          status: 401,
          contentType: PROBLEM,
          body: {
            ...problemBody(401, "sign_in_required", "Потрібно увійти"),
            detail: "Увійдіть, щоб переглянути всі записи каталогу.",
          },
        },
      },
      "/catalog?page=2",
    );

    expect(await screen.findByText("Увійдіть, щоб переглянути всі записи каталогу.")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Увійти" }).some((link) =>
      link.getAttribute("href") === `/api/v1/auth/login?return_to=${encodeURIComponent("/catalog?page=2")}`,
    )).toBe(true);
    expect(screen.getByRole("link", { name: "До перших записів" })).toHaveAttribute("href", "/catalog");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("an empty catalog invites the first publication", async () => {
    open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page({ items: [], pages: 0, total: 0 }) } });
    expect(await screen.findByText("Тут ще нічого немає — опублікуйте перший запис")).toBeInTheDocument();
  });

  it("no results for a query says so", async () => {
    open(
      { ...GUEST, "GET /api/v1/catalog": { status: 200, body: page({ items: [], pages: 0, total: 0 }) } },
      "/catalog?q=ніщо",
    );
    expect(await screen.findByText("Нічого не знайдено")).toBeInTheDocument();
    expect(screen.queryByText(/опублікуйте перший/)).not.toBeInTheDocument();
  });

  it("another failure is an error notice, not a blank page", async () => {
    open({
      ...GUEST,
      "GET /api/v1/catalog": { status: 503, contentType: PROBLEM, body: problemBody(503, "unavailable", "Сервіс недоступний") },
    });
    expect(await screen.findByText("Не вдалося завантажити каталог")).toBeInTheDocument();
  });

  it("the search box is a form with a technical id and a templated action: GA4 must not read the query from it", async () => {
    open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } }, "/catalog?q=секрет");
    await screen.findByRole("link", { name: /Іскристий ланцюг/ });

    const form = screen.getByRole("searchbox").closest("form");
    expect(form).toHaveAttribute("id", "catalog-search");
    expect(form).toHaveAttribute("name", "catalog-search");
    expect(form).toHaveAttribute("action", "/catalog");
    expect(form).toHaveAttribute("role", "search");
  });

  describe("what an entry gives", () => {
    const WAND = {
      ...OTHER,
      gives: {
        coverage: "full",
        grants: [
          { type: "spell", spell: { name_en: "Fireball" } },
          { type: "sense", sense: "darkvision", range: 60 },
          { type: "ability", ability: "str", mode: "bonus", value: 2 },
        ],
        more: 2,
        charges: { max: 7, on: "dawn" },
        base: "other",
        base_key: null,
        magic_bonus: null,
      },
    };
    const PLATE = {
      ...OTHER,
      id: "hb-cccccccccc",
      name_uk: "Світанкові лати",
      gives: {
        coverage: "partial",
        grants: [{ type: "defense", mode: "resistance", damage: ["fire"] }],
        more: 0,
        charges: null,
        base: "armor",
        base_key: "plate",
        magic_bonus: 1,
      },
    };
    const WITH_GIVES = {
      ...GUEST,
      "GET /api/v1/catalog": { status: 200, body: page({ items: [ITEM, WAND, PLATE], total: 3 }) },
      "GET /api/v1/reference/keys": { status: 200, body: REFERENCE_KEYS },
      "GET /api/v1/reference/spells": { status: 200, body: [{ name_en: "Fireball", name_uk: "Вогняна куля" }] },
    };

    it("a result shows its chips and the badge «Автоматично на листі» or «Частково»; a text-only one neither", async () => {
      open(WITH_GIVES);

      const wand = rowOf(await screen.findByRole("link", { name: /Жезл бурі/ }));
      await waitFor(() => expect(wand).toHaveTextContent("Вогняна куля"));
      expect(wand).toHaveTextContent("Автоматично на листі");
      expect(wand).toHaveTextContent("7 зарядів · світанок");
      expect(wand).toHaveTextContent(/Темний зір 60 фт/i);
      expect(wand).toHaveTextContent("Сила +2");
      expect(wand).toHaveTextContent("ще 2");
      const plate = rowOf(screen.getByRole("link", { name: /Світанкові лати/ }));
      expect(plate).toHaveTextContent("Частково");
      expect(plate).not.toHaveTextContent("Автоматично на листі");
      expect(plate).toHaveTextContent(/\+1/);
      expect(plate).toHaveTextContent(/Опір: вогонь/i);
      const spell = rowOf(screen.getByRole("link", { name: /Іскристий ланцюг/ }));
      expect(spell).not.toHaveTextContent(/Автоматично|Частково/);
    });

    it("no effects among the results: the labels are never asked for", async () => {
      const fetchMock = open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } });
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });

      const asked = fetchMock.mock.calls.map(([url]) => String(url));
      expect(asked.some((url) => url.includes("/reference/"))).toBe(false);
    });

    it("the filters a kind takes: an item all of them, a feat the common ones, a spell none", async () => {
      open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } }, "/catalog?kind=item");
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });
      await userEvent.setup().click(screen.getByText("Що дає на листі"));
      for (const label of ["Що дає", "Автоматично на листі", "Тег", "Закляття, яке дає", "Налаштування", "Заряди", "Магічний бонус", "Базовий предмет"]) {
        expect(screen.getByLabelText(label)).toBeInTheDocument();
      }
    });

    it("a filter goes to the address and the API, back to page 1; a kind change drops the filters it does not take", async () => {
      const user = userEvent.setup();
      const fetchMock = open({ ...SIGNED, "GET /api/v1/catalog": { status: 200, body: page({ pages: 3 }) } }, "/catalog?kind=item&page=2");
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });
      await user.click(screen.getByText("Що дає на листі"));

      await user.selectOptions(screen.getByLabelText("Що дає"), "sense");
      await user.selectOptions(screen.getByLabelText("Налаштування"), "1");
      await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent(/^\/catalog\?kind=item&effect=sense&attunement=1$/));
      await waitFor(() => expect(catalogCalls(fetchMock).at(-1)).toBe("/api/v1/catalog?kind=item&effect=sense&attunement=1"));
      expect(screen.getByText(/фільтрів: 2/)).toBeInTheDocument();

      await user.click(screen.getByRole("button", { name: "Риси" }));
      expect(screen.getByTestId("where")).toHaveTextContent(/^\/catalog\?kind=feat&effect=sense$/);
      await user.click(screen.getByRole("button", { name: "Закляття" }));
      expect(screen.getByTestId("where")).toHaveTextContent(/^\/catalog\?kind=spell$/);
      expect(screen.queryByText("Що дає на листі")).not.toBeInTheDocument();
    });

    it("«Скинути фільтри» clears them all", async () => {
      const user = userEvent.setup();
      open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } }, "/catalog?kind=item&tag=charges&coverage=full");
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });

      await user.click(screen.getByRole("button", { name: "Скинути фільтри" }));  // open: a filter is set

      expect(screen.getByTestId("where")).toHaveTextContent(/^\/catalog\?kind=item$/);
    });

    it("the address is made safe: an unknown value or a filter the kind does not take is dropped", () => {
      expect(paramsOf(new URLSearchParams("kind=item&effect=flight&attunement=yes&magic_bonus=3&base=armor"))).toMatchObject({
        effect: null,
        attunement: null,
        magic_bonus: "3",
        base: "armor",
      });
      expect(paramsOf(new URLSearchParams("kind=feat&attunement=1&tag=movement"))).toMatchObject({ attunement: null, tag: "movement" });
      expect(paramsOf(new URLSearchParams("kind=spell&effect=sense"))).toMatchObject({ effect: null });
      expect(paramsOf(new URLSearchParams("coverage=none&spell=fireball&charges=1"))).toMatchObject({
        coverage: "none",
        spell: "fireball",
        charges: null,
      });
      expect(paramsOf(new URLSearchParams("spell=<b>"))).toMatchObject({ spell: null });
    });

    it("the spell filter lists the book's spells in Ukrainian and sends the English name lowercased", async () => {
      const user = userEvent.setup();
      open({ ...WITH_GIVES, "GET /api/v1/catalog": { status: 200, body: page() } }, "/catalog?kind=feat");
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });
      await user.click(screen.getByText("Що дає на листі"));
      await screen.findByRole("option", { name: "Вогняна куля" });

      await user.selectOptions(screen.getByLabelText("Закляття, яке дає"), "fireball");

      expect(screen.getByTestId("where")).toHaveTextContent(/^\/catalog\?kind=feat&spell=fireball$/);
    });

    it("filters send nothing of their own to analytics", async () => {
      grantConsent();
      const user = userEvent.setup();
      open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } }, "/catalog?kind=item");
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });
      await user.click(screen.getByText("Що дає на листі"));
      await user.selectOptions(screen.getByLabelText("Тег"), "charges");
      await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent(/tag=charges/));

      expect(gtagEvents().some(([name]) => name === "catalog_search")).toBe(false);
      expect(JSON.stringify(window.dataLayer)).not.toMatch(/charges|tag=/);
    });
  });

  describe("the kind's own filters, source and system", () => {
    const SECTION = "Властивості й джерело";
    const labelsIn = (select: HTMLElement) => Array.from((select as HTMLSelectElement).options).map((option) => option.text);

    it.each([
      ["spell", ["Школа", "Клас", "Ритуал", "Концентрація", "Час накладання", "Джерело", "Система правил"]],
      ["item", ["Тип предмета", "Джерело", "Система правил"]],
      ["subclass", ["Клас", "Джерело", "Система правил"]],
      ["species", ["Вид чи підвид", "Розмір", "Швидкість", "Темний зір", "Джерело", "Система правил"]],
      ["feat", ["Передумова", "Характеристика", "Джерело", "Система правил"]],
      ["optionalfeature", ["Різновид", "Джерело", "Система правил"]],
      ["background", ["Навичка", "Джерело", "Система правил"]],
      ["class", ["Джерело", "Система правил"]],
    ])("%s: its selects", async (kind, labels) => {
      open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() }, "GET /api/v1/reference/keys": { status: 200, body: REFERENCE_KEYS } }, `/catalog?kind=${kind}`);
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });
      await userEvent.setup().click(screen.getByText(SECTION));

      const section = screen.getByText(SECTION).closest("details") as HTMLElement;
      const shown = Array.from(section.querySelectorAll("label")).map((label) => label.textContent);
      expect(shown).toEqual(labels);
    });

    it("without a kind: source and system only", async () => {
      open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } });
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });
      await userEvent.setup().click(screen.getByText(SECTION));

      expect(labelsIn(screen.getByLabelText("Джерело"))).toEqual(["Будь-яке", "Відкриті матеріали", "Гравці"]);
      expect(labelsIn(screen.getByLabelText("Система правил"))).toEqual(["Будь-яка", "5e (2014)", "Advanced 5th Edition", "5e (2024)"]);
      expect(screen.queryByLabelText("Школа")).not.toBeInTheDocument();
    });

    it("a spell's words: the schools and classes as the card says them, the casting times", async () => {
      open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } }, "/catalog?kind=spell");
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });
      await userEvent.setup().click(screen.getByText(SECTION));

      expect(labelsIn(screen.getByLabelText("Школа"))).toContain("Втілення");
      expect(labelsIn(screen.getByLabelText("Клас"))).toEqual(expect.arrayContaining(["Маг", "Чаклун", "Артифіцер"]));
      expect(labelsIn(screen.getByLabelText("Ритуал"))).toEqual(["Будь-яке", "Так", "Ні"]);
      expect(labelsIn(screen.getByLabelText("Час накладання"))).toEqual([
        "Будь-який", "Дія", "Бонусна дія", "Реакція", "Довше (хвилини, години)", "Інше",
      ]);
    });

    it("a species' sizes, the usual walking speeds and darkvision", async () => {
      open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } }, "/catalog?kind=species");
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });
      await userEvent.setup().click(screen.getByText(SECTION));

      expect(labelsIn(screen.getByLabelText("Вид чи підвид"))).toEqual(["Будь-який", "Основний вид", "Підвид"]);
      expect(labelsIn(screen.getByLabelText("Розмір"))).toContain("Малий");
      expect(labelsIn(screen.getByLabelText("Швидкість"))).toEqual(["Будь-яка", "20 фт", "25 фт", "30 фт", "35 фт", "40 фт", "50 фт"]);
      expect(labelsIn(screen.getByLabelText("Темний зір"))).toEqual(["Будь-який", "Є", "Немає"]);
    });

    it("a speed from a link that the list does not have is still shown as chosen", async () => {
      open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } }, "/catalog?kind=species&speed=45");
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });

      expect(screen.getByLabelText("Швидкість")).toHaveValue("45");
      expect(labelsIn(screen.getByLabelText("Швидкість"))).toContain("45 фт");
    });

    it("a homebrew class from a link: shown as chosen for a subclass, dropped for a spell", async () => {
      open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } }, "/catalog?kind=subclass&class=homebrew/class/hb-abcdefgh23");
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });

      expect(screen.getByLabelText("Клас")).toHaveValue("homebrew/class/hb-abcdefgh23");
      expect(labelsIn(screen.getByLabelText("Клас"))).toContain("Клас автора (homebrew)");
    });

    it("a background's skills and a feat's abilities are dnd's words, Culture and Engineering among them", async () => {
      const user = userEvent.setup();
      open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() }, "GET /api/v1/reference/keys": { status: 200, body: REFERENCE_KEYS } }, "/catalog?kind=background");
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });
      await user.click(screen.getByText(SECTION));

      await waitFor(() => expect(labelsIn(screen.getByLabelText("Навичка"))).toContain("Спостережливість"));
      const skills = labelsIn(screen.getByLabelText("Навичка"));
      expect(skills).toHaveLength(21);
      expect(skills).toEqual(expect.arrayContaining(["Культура", "Інженерія", "Скритність"]));

      await user.click(screen.getByRole("button", { name: "Риси" }));
      await user.click(screen.getByText(SECTION));
      expect(labelsIn(screen.getByLabelText("Характеристика"))).toEqual(["Будь-яка", "Сила", "Спритність", "Статура", "Інтелект", "Мудрість", "Харизма"]);
    });

    it("a filter goes to the address and the API, back to page 1; a kind change drops it, source and system stay", async () => {
      const user = userEvent.setup();
      const fetchMock = open({ ...SIGNED, "GET /api/v1/catalog": { status: 200, body: page({ pages: 3 }) } }, "/catalog?kind=spell&page=2");
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });
      await user.click(screen.getByText(SECTION));

      await user.selectOptions(screen.getByLabelText("Школа"), "evocation");
      await user.selectOptions(screen.getByLabelText("Час накладання"), "bonus");
      await user.selectOptions(screen.getByLabelText("Джерело"), "open");
      await user.selectOptions(screen.getByLabelText("Система правил"), "5e-2024");
      const url = "/catalog?kind=spell&school=evocation&cast=bonus&source=open&system=5e-2024";
      await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent(url));
      await waitFor(() => expect(catalogCalls(fetchMock).at(-1)).toBe(`/api/v1${url}`));
      expect(screen.getByText(/вибрано: 4/)).toBeInTheDocument();

      await user.click(screen.getByRole("button", { name: "Предмети" }));
      expect(screen.getByTestId("where")).toHaveTextContent(/^\/catalog\?kind=item&source=open&system=5e-2024$/);
    });

    it("«Скинути» clears this section's filters only", async () => {
      const user = userEvent.setup();
      open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } }, "/catalog?kind=item&type=ring&source=players&tag=charges");
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });

      const section = screen.getByText(SECTION).closest("details") as HTMLElement;
      await user.click(within(section).getByRole("button", { name: "Скинути" }));  // open: a filter is set

      expect(screen.getByTestId("where")).toHaveTextContent(/^\/catalog\?kind=item&tag=charges$/);
    });
  });

  describe("an author's entries", () => {
    const HANDLED = { ...ITEM, author_handle: "aabcdefgh23" };

    it("the author's name links to their entries; the row still links to the card", async () => {
      open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page({ items: [HANDLED, OTHER] }) } });

      const card = await screen.findByRole("link", { name: "Іскристий ланцюг" });
      expect(card).toHaveAttribute("href", "/e/hb-aaaaaaaaaa");
      const author = within(rowOf(card)).getByRole("link", { name: "Ігор" });
      expect(author).toHaveAttribute("href", "/catalog?author=aabcdefgh23");
      expect(card).not.toContainElement(author);
    });

    it("no handle (a hidden or unknown author): no author link", async () => {
      const named = { ...ITEM, author: "Ігор", author_handle: null };
      open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page({ items: [named] }) } });

      const row = rowOf(await screen.findByRole("link", { name: "Іскристий ланцюг" }));
      expect(row).toHaveTextContent("Ігор");
      // The card and a guest's «До бібліотеки» (a sign-in link), no author link.
      expect(within(row).getAllByRole("link").map((link) => link.textContent)).toEqual(["Іскристий ланцюг", "+ До бібліотеки"]);
    });

    it("clicking the name filters by the author: a chip «Автор: …» that takes it off again", async () => {
      const user = userEvent.setup();
      const fetchMock = open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page({ items: [HANDLED] }) } }, "/catalog?kind=spell");
      const card = await screen.findByRole("link", { name: "Іскристий ланцюг" });

      await user.click(within(rowOf(card)).getByRole("link", { name: "Ігор" }));
      expect(screen.getByTestId("where")).toHaveTextContent(/^\/catalog\?author=aabcdefgh23$/);
      await waitFor(() => expect(catalogCalls(fetchMock).at(-1)).toBe("/api/v1/catalog?author=aabcdefgh23"));

      const chip = await screen.findByRole("button", { name: "Прибрати фільтр «Автор: Ігор»" });
      expect(chip).toHaveTextContent("Автор: Ігор");
      await user.click(chip);
      expect(screen.getByTestId("where")).toHaveTextContent(/^\/catalog$/);
    });

    it("an author filter with no results still shows its chip, «Автор: цей автор»", async () => {
      open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page({ items: [], pages: 0, total: 0 }) } }, "/catalog?author=aabcdefgh23");

      expect(await screen.findByText("Нічого не знайдено")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Прибрати фільтр «Автор: цей автор»" })).toBeInTheDocument();
    });
  });

  describe("search words as a filter", () => {
    it("a known phrase offers «Шукати як фільтр: …»: the filter is set and the phrase leaves the query", async () => {
      const user = userEvent.setup();
      const fetchMock = open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } }, `/catalog?kind=species&q=${encodeURIComponent("темний зір")}`);
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });

      await user.click(screen.getByRole("button", { name: "Шукати як фільтр: темний зір" }));

      expect(screen.getByTestId("where")).toHaveTextContent(/^\/catalog\?kind=species&darkvision=1$/);
      expect(screen.getByRole("searchbox")).toHaveValue("");
      await waitFor(() => expect(catalogCalls(fetchMock).at(-1)).toBe("/api/v1/catalog?kind=species&darkvision=1"));
      expect(screen.queryByRole("button", { name: /Шукати як фільтр/ })).not.toBeInTheDocument();
    });

    it("the rest of the query stays; a spell's word picks spells", async () => {
      const user = userEvent.setup();
      open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } }, `/catalog?q=${encodeURIComponent("щит ритуал")}`);
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });

      await user.click(screen.getByRole("button", { name: "Шукати як фільтр: закляття-ритуали" }));

      expect(screen.getByTestId("where")).toHaveTextContent(`/catalog?q=${encodeURIComponent("щит")}&kind=spell&ritual=1`);
      expect(screen.getByRole("searchbox")).toHaveValue("щит");
    });

    it("no chip for a word the chosen kind cannot filter by", async () => {
      open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } }, `/catalog?kind=item&q=${encodeURIComponent("ритуал")}`);
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });

      expect(screen.queryByRole("button", { name: /Шукати як фільтр/ })).not.toBeInTheDocument();
    });
  });

  describe("analytics", () => {
    it("reports the page as /catalog «Каталог» whatever the query, and a search as {kind} only", async () => {
      grantConsent();
      const user = userEvent.setup();
      open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } }, "/catalog?q=секрет&kind=spell&level=2");
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });
      const field = screen.getByRole("searchbox");
      await user.clear(field);
      await user.type(field, "вогонь{Enter}");
      await waitFor(() => expect(gtagEvents().some(([name]) => name === "catalog_search")).toBe(true));

      expect(gtagEvents().filter(([name]) => name === "catalog_search").at(-1)).toEqual(["catalog_search", { kind: "spell" }]);
      expect(JSON.stringify(window.dataLayer)).not.toMatch(/вогонь|секрет|level|hb-aaaaaaaaaa/);
    });

    it("the description toggle and the sort send nothing of their own", async () => {
      grantConsent();
      const user = userEvent.setup();
      open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } }, "/catalog?q=секрет");
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });
      await user.click(screen.getByRole("switch", { name: "Шукати й в описі" }));
      await user.selectOptions(screen.getByLabelText("Сортування"), "popular");
      await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent(/sort=popular/));

      expect(gtagEvents().some(([name]) => name === "catalog_search")).toBe(false);
      expect(JSON.stringify(window.dataLayer)).not.toMatch(/секрет|in_text|popular/);
    });

    it("a search without a kind carries no properties at all", async () => {
      grantConsent();
      const user = userEvent.setup();
      open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } });
      await screen.findByRole("link", { name: /Іскристий ланцюг/ });
      await user.type(screen.getByRole("searchbox"), "вогонь{Enter}");

      await waitFor(() => expect(gtagEvents().some(([name]) => name === "catalog_search")).toBe(true));
      expect(gtagEvents().filter(([name]) => name === "catalog_search").at(-1)).toEqual(["catalog_search", {}]);
    });
  });
});

describe("CatalogPage «+ До бібліотеки»", () => {
  const LIBRARY = "GET /api/v1/library/me";
  const THIRD = { ...ITEM, id: "hb-cccccccccc", name_uk: "Мій щит", kind: "item", line: "Предмет" };
  const saved = (id: string, origin: "saved" | "created") => ({
    id,
    category: "spell",
    name_uk: "Запис",
    author_name: "Ігор",
    latest_version: 1,
    origin,
    available: true,
  });

  function libraryCalls(fetchMock: ReturnType<typeof stubApi>): string[] {
    return fetchMock.mock.calls.map(([url]) => String(url)).filter((url) => url.startsWith("/api/v1/library"));
  }

  it("signed in: saves from the row with one click, then says «У бібліотеці»; the card link stays whole", async () => {
    grantConsent();
    const user = userEvent.setup();
    const fetchMock = open({
      ...SIGNED,
      "GET /api/v1/catalog": { status: 200, body: page() },
      [LIBRARY]: { status: 200, body: { items: [] } },
      "POST /api/v1/library/hb-aaaaaaaaaa": { status: 204 },
    });

    const link = await screen.findByRole("link", { name: "Іскристий ланцюг" });
    const add = await within(rowOf(link)).findByRole("button", { name: "До бібліотеки" });
    expect(add).not.toHaveAttribute("aria-disabled");
    expect(add).toHaveAccessibleDescription("Іскристий ланцюг");
    expect(add).toHaveTextContent(/^\+ До бібліотеки/);
    expect(link.contains(add)).toBe(false);

    await user.click(add);

    expect(await within(rowOf(link)).findByRole("button", { name: "У бібліотеці", description: "Іскристий ланцюг" })).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url, init]) => String(url) === "/api/v1/library/hb-aaaaaaaaaa" && init?.method === "POST")).toBe(true);
    expect(link).toHaveAttribute("href", "/e/hb-aaaaaaaaaa");
    // The same event as the card page's, with no id and no name.
    expect(gtagEvents().filter(([name]) => name === "library_add")).toHaveLength(1);
    expect(JSON.stringify(window.dataLayer)).not.toMatch(/hb-aaaaaaaaaa|Іскристий/);
  });

  it("asks the library once for the whole page: a saved entry says «У бібліотеці» at once, the player's own has no button", async () => {
    const fetchMock = open({
      ...SIGNED,
      "GET /api/v1/catalog": { status: 200, body: page({ items: [ITEM, OTHER, THIRD], total: 3 }) },
      [LIBRARY]: { status: 200, body: { items: [saved("hb-bbbbbbbbbb", "saved"), saved("hb-cccccccccc", "created")] } },
    });

    const first = rowOf(await screen.findByRole("link", { name: "Іскристий ланцюг" }));
    expect(await within(first).findByRole("button", { name: "До бібліотеки" })).not.toHaveAttribute("aria-disabled");
    const other = rowOf(screen.getByRole("link", { name: "Жезл бурі" }));
    expect(await within(other).findByRole("button", { name: "У бібліотеці", description: "Жезл бурі" })).toBeInTheDocument();
    const own = rowOf(screen.getByRole("link", { name: "Мій щит" }));
    expect(within(own).queryByRole("button")).not.toBeInTheDocument();
    expect(within(own).queryByRole("link", { name: /бібліотец/ })).not.toBeInTheDocument();
    expect(libraryCalls(fetchMock)).toEqual(["/api/v1/library/me"]);
  });

  it("the row only adds: a saved entry's «У бібліотеці» does nothing and keeps the focus", async () => {
    const user = userEvent.setup();
    const fetchMock = open({
      ...SIGNED,
      "GET /api/v1/catalog": { status: 200, body: page() },
      [LIBRARY]: { status: 200, body: { items: [saved("hb-bbbbbbbbbb", "saved")] } },
    });
    const row = rowOf(await screen.findByRole("link", { name: "Жезл бурі" }));
    const button = await within(row).findByRole("button", { name: "У бібліотеці", description: "Жезл бурі" });
    expect(button).toHaveAttribute("aria-disabled", "true");
    expect(button).not.toBeDisabled(); // focusable: never the `disabled` attribute

    await user.click(button);
    button.focus();
    await user.keyboard("{Enter}");

    expect(document.activeElement).toBe(button);
    expect(within(row).getByRole("button", { name: "У бібліотеці" })).toBe(button);
    expect(fetchMock.mock.calls.filter(([, init]) => init?.method && init.method !== "GET")).toEqual([]);
  });

  it("Enter saves and the focus stays on the row's button while it saves and after", async () => {
    const user = userEvent.setup();
    let answer: (value: Response) => void = () => undefined;
    const base = open({
      ...SIGNED,
      "GET /api/v1/catalog": { status: 200, body: page() },
      [LIBRARY]: { status: 200, body: { items: [] } },
    }) as unknown as typeof fetch;
    vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) =>
      init?.method === "POST" ? new Promise<Response>((resolve) => (answer = resolve)) : base(input, init),
    );
    const row = rowOf(await screen.findByRole("link", { name: "Іскристий ланцюг" }));
    const button = await within(row).findByRole("button", { name: "До бібліотеки" });
    await waitFor(() => expect(button).not.toHaveAttribute("aria-disabled"));

    button.focus();
    await user.keyboard("{Enter}");

    await waitFor(() => expect(button).toHaveAttribute("aria-busy", "true"));
    expect(button).toHaveAttribute("aria-disabled", "true");
    expect(document.activeElement).toBe(button);
    await user.keyboard("{Enter}"); // a second press while it saves sends nothing more
    answer(new Response(null, { status: 204 }));
    await waitFor(() => expect(button).toHaveTextContent("У бібліотеці"));
    expect(document.activeElement).toBe(button);
  });

  it("a guest gets a link to sign in that comes back to the same catalog address", async () => {
    open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } }, "/catalog?q=вогонь&kind=spell");
    const row = rowOf(await screen.findByRole("link", { name: "Іскристий ланцюг" }));

    const add = within(row).getByRole("link", { name: "До бібліотеки", description: "Іскристий ланцюг" });

    const target = `/catalog?q=${encodeURIComponent("вогонь")}&kind=spell`;
    expect(add).toHaveAttribute("href", `/api/v1/auth/login?return_to=${encodeURIComponent(target)}`);
    expect(add).toHaveTextContent(/^\+ До бібліотеки/);
    expect(within(row).queryByRole("button")).not.toBeInTheDocument();
  });

  it("a failed save is a short message in the row, never a broken row", async () => {
    const user = userEvent.setup();
    const notFound = { status: 404, contentType: PROBLEM, body: problemBody(404, "not_found", "Не знайдено") };
    const conflict = { status: 409, contentType: PROBLEM, body: problemBody(409, "conflict", "Конфлікт") };
    open({
      ...SIGNED,
      "GET /api/v1/catalog": { status: 200, body: page() },
      [LIBRARY]: { status: 200, body: { items: [] } },
      "POST /api/v1/library/hb-aaaaaaaaaa": notFound,
      "POST /api/v1/library/hb-bbbbbbbbbb": conflict,
    });
    const first = rowOf(await screen.findByRole("link", { name: "Іскристий ланцюг" }));
    const other = rowOf(screen.getByRole("link", { name: "Жезл бурі" }));

    await user.click(await within(first).findByRole("button", { name: "До бібліотеки" }));
    await user.click(within(other).getByRole("button", { name: "До бібліотеки" }));

    expect(await within(first).findByText("Запис більше недоступний.")).toBeInTheDocument();
    expect(await within(other).findByText("Не вдалося зберегти. Спробуйте ще раз.")).toBeInTheDocument();
    expect(within(first).getByRole("link", { name: "Іскристий ланцюг" })).toHaveAttribute("href", "/e/hb-aaaaaaaaaa");
    expect(within(first).getByRole("button", { name: "До бібліотеки" })).not.toHaveAttribute("aria-disabled");
    expect(within(first).getByRole("status")).toHaveTextContent("Запис більше недоступний.");
  });

  it("no connection: says so in the row", async () => {
    const user = userEvent.setup();
    const base = open({
      ...SIGNED,
      "GET /api/v1/catalog": { status: 200, body: page() },
      [LIBRARY]: { status: 200, body: { items: [] } },
    }) as unknown as typeof fetch;
    vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) =>
      init?.method === "POST" ? Promise.reject(new TypeError("Failed to fetch")) : base(input, init),
    );
    const row = rowOf(await screen.findByRole("link", { name: "Іскристий ланцюг" }));

    await user.click(await within(row).findByRole("button", { name: "До бібліотеки" }));

    expect(await within(row).findByText("Немає зв'язку. Спробуйте ще раз.")).toBeInTheDocument();
  });

  it("an expired session: the row says so and sign-in starts (back to the address the browser is at)", async () => {
    const goto = vi.spyOn(nav, "goto").mockImplementation(() => undefined);
    const user = userEvent.setup();
    open(
      {
        ...SIGNED,
        "GET /api/v1/catalog": { status: 200, body: page() },
        [LIBRARY]: { status: 200, body: { items: [] } },
        "POST /api/v1/library/hb-aaaaaaaaaa": NOT_SIGNED_IN,
      },
      "/catalog?kind=spell",
    );
    const row = rowOf(await screen.findByRole("link", { name: "Іскристий ланцюг" }));

    await user.click(await within(row).findByRole("button", { name: "До бібліотеки" }));

    expect(await within(row).findByText("Сесія завершилася: увійдіть знову.")).toBeInTheDocument();
    // `currentPath()`: the catalog's address in a browser (jsdom's location stays «/» under a MemoryRouter).
    expect(goto).toHaveBeenCalledWith(`/api/v1/auth/login?return_to=${encodeURIComponent(window.location.pathname + window.location.search)}`);
    goto.mockRestore();
  });

  it("while the library loads the button waits (aria-disabled, still focusable)", async () => {
    let answer: (value: Response) => void = () => undefined;
    const base = open({ ...SIGNED, "GET /api/v1/catalog": { status: 200, body: page() } }) as unknown as typeof fetch;
    vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) =>
      String(input) === "/api/v1/library/me" ? new Promise<Response>((resolve) => (answer = resolve)) : base(input, init),
    );
    const row = rowOf(await screen.findByRole("link", { name: "Іскристий ланцюг" }));

    expect(await within(row).findByRole("button", { name: "До бібліотеки" })).toHaveAttribute("aria-disabled", "true");
    answer(new Response(JSON.stringify({ items: [] }), { status: 200, headers: { "Content-Type": "application/json" } }));
    await waitFor(() => expect(within(row).getByRole("button", { name: "До бібліотеки" })).not.toHaveAttribute("aria-disabled"));
  });

  it("while who the reader is loads, each row holds a waiting button (no shift when it becomes a link)", async () => {
    const base = stubApi({ "GET /api/v1/catalog": { status: 200, body: page() } }) as unknown as typeof fetch;
    vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) =>
      String(input) === "/api/v1/me" ? new Promise<Response>(() => undefined) : base(input, init),
    );
    renderAt(
      <Routes>
        <Route path="/catalog" element={<CatalogPage />} />
      </Routes>,
      "/catalog",
    );
    const row = rowOf(await screen.findByRole("link", { name: "Іскристий ланцюг" }));

    expect(within(row).getByRole("button", { name: "До бібліотеки" })).toHaveAttribute("aria-disabled", "true");
  });
});
