import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes, useLocation } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ME, NOT_SIGNED_IN, stubApi } from "../../test/api";
import { PROBLEM, problemBody } from "../../test/fixtures";
import { gtagEvents, grantConsent } from "../../test/gtag";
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

function catalogCalls(fetchMock: ReturnType<typeof stubApi>): string[] {
  return fetchMock.mock.calls.map(([url]) => String(url)).filter((url) => url.startsWith("/api/v1/catalog"));
}

const GUEST = { "GET /api/v1/me": NOT_SIGNED_IN };
const SIGNED = { "GET /api/v1/me": { status: 200, body: ME } };

describe("CatalogPage", () => {
  it("renders the results as they come: name, the ready-made line, the author, a link to the card", async () => {
    open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page() } });

    const first = await screen.findByRole("link", { name: /Іскристий ланцюг/ });
    expect(first).toHaveAttribute("href", "/e/hb-aaaaaaaaaa");
    expect(first).toHaveTextContent("Закляття, 2-й рівень, втілення");
    expect(first).toHaveTextContent("Ігор");
    expect(screen.getByRole("link", { name: /Жезл бурі/ })).toHaveAttribute("href", "/e/hb-bbbbbbbbbb");
    expect(screen.getByRole("heading", { level: 1, name: "Каталог" })).toBeInTheDocument();
  });

  it("marks a result of another system or the 2024 rules, and nothing for 5e 2014 or a user's entry", async () => {
    const a5e = { ...ITEM, id: "hb-cccccccccc", name_uk: "Чари A5E", game_system: "a5e" };
    const rules = { ...ITEM, id: "hb-dddddddddd", name_uk: "Чари 2024", game_system: "5e-2024" };
    const classic = { ...ITEM, id: "hb-eeeeeeeeee", name_uk: "Чари класичні", game_system: "5e-2014" };
    open({ ...GUEST, "GET /api/v1/catalog": { status: 200, body: page({ items: [a5e, rules, classic, OTHER], total: 4 }) } });

    expect(await screen.findByRole("link", { name: /Чари A5E/ })).toHaveTextContent("Інша система: Advanced 5th Edition");
    expect(screen.getByRole("link", { name: /Чари 2024/ })).toHaveTextContent("Правила 2024");
    expect(screen.getByRole("link", { name: /Чари класичні/ })).not.toHaveTextContent(/Інша система|Правила 2024/);
    expect(screen.getByRole("link", { name: /Жезл бурі/ })).not.toHaveTextContent(/Інша система|Правила 2024/);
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

    expect(await screen.findByRole("link", { name: /Улюблене/ })).toHaveTextContent("Закляття, 2-й рівень, втілення · Ігор · додали 42");
    expect(screen.getByRole("link", { name: /Рідкісне/ })).not.toHaveTextContent("додали");
    expect(screen.getByRole("link", { name: /Нове/ })).not.toHaveTextContent("додали");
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
