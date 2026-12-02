import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useLocation } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { ME, NOT_SIGNED_IN, stubApi } from "../../test/api";
import { PROBLEM, problemBody } from "../../test/fixtures";
import { renderAt } from "../../test/render";
import { LandingPage } from "./LandingPage";

describe("LandingPage", () => {
  it("says what homebrew is, in the brass glow, with one h1", async () => {
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    const { container } = renderAt(<LandingPage />);

    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByText(/Власні класи, види, закляття й предмети для D&D 5e/)).toBeInTheDocument();
    expect(container.querySelector(".vo-glow")).not.toBeNull();
    expect(await screen.findByRole("link", { name: "Створити запис" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /dnd\.voronin\.app/ })).toHaveAttribute("href", "https://dnd.voronin.app");
  });

  it("«Створити запис» signs in first when there is no session", async () => {
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    renderAt(<LandingPage />);

    expect(await screen.findByRole("link", { name: "Створити запис" })).toHaveAttribute(
      "href",
      "/api/v1/auth/login?return_to=%2Fnew",
    );
  });

  it("«Створити запис» opens the editor for a signed-in user", async () => {
    stubApi({ "GET /api/v1/me": { status: 200, body: ME } });
    renderAt(<LandingPage />);

    await waitFor(() => expect(screen.getByRole("link", { name: "Створити запис" })).toHaveAttribute("href", "/new"));
  });

  it("has a search box that opens the catalog with ?q=, and nothing but the template in the form's action", async () => {
    stubApi({ "GET /api/v1/me": NOT_SIGNED_IN });
    function Where() {
      const { pathname, search } = useLocation();
      return <output data-testid="where">{pathname + search}</output>;
    }
    renderAt(
      <>
        <LandingPage />
        <Where />
      </>,
    );

    const field = screen.getByRole("searchbox", { name: "Пошук у каталозі" });
    const form = field.closest("form");
    expect(form).toHaveAttribute("id", "landing-search");
    expect(form).toHaveAttribute("name", "landing-search");
    expect(form).toHaveAttribute("action", "/catalog");
    await userEvent.type(field, "вогняна куля{Enter}");
    expect(screen.getByTestId("where")).toHaveTextContent(`/catalog?q=${encodeURIComponent("вогняна куля")}`);
  });

  describe("«Що є в каталозі»", () => {
    // The landing order, the owner's words, and where each button goes.
    const KINDS = [
      ["Клас", "class"],
      ["Підклас", "subclass"],
      ["Вид", "species"],
      ["Передісторія", "background"],
      ["Риса", "feat"],
      ["Додаткова риса", "optionalfeature"],
      ["Закляття", "spell"],
      ["Предмет", "item"],
    ] as const;
    const COUNTS = { class: 12, subclass: 0, species: 48, background: 51, feat: 73, optionalfeature: 5, spell: 1157, item: 20480 };
    const LOADED = {
      status: 200,
      body: { kinds: KINDS.map(([, kind]) => ({ kind, count: COUNTS[kind] })) },
    };
    const kindLinks = () =>
      screen.getAllByRole("link").filter((link) => link.getAttribute("href")?.startsWith("/catalog?kind="));

    it("is a section with the kinds as links to the catalog search for each kind, in the landing order", () => {
      stubApi({ "GET /api/v1/me": NOT_SIGNED_IN, "GET /api/v1/catalog/kinds": LOADED });
      renderAt(<LandingPage />);

      expect(screen.getByRole("heading", { level: 2, name: "Що є в каталозі" })).toBeInTheDocument();
      expect(
        screen.getByText("Усе, що довідник dnd знає, крім чудовиськ і правил. Оберіть, що шукати, — або створіть своє."),
      ).toBeInTheDocument();
      expect(kindLinks().map((link) => link.getAttribute("href"))).toEqual(KINDS.map(([, kind]) => `/catalog?kind=${kind}`));
      // While the counts load, the buttons are there without numbers.
      expect(kindLinks().map((link) => link.textContent)).toEqual(KINDS.map(([name]) => name));
    });

    it("shows each kind's count once loaded, thousands split by a narrow no-break space, and 0 too", async () => {
      stubApi({ "GET /api/v1/me": NOT_SIGNED_IN, "GET /api/v1/catalog/kinds": LOADED });
      renderAt(<LandingPage />);

      expect(await screen.findByRole("link", { name: "Закляття · 1\u202f157" })).toHaveAttribute("href", "/catalog?kind=spell");
      expect(screen.getByRole("link", { name: "Предмет · 20\u202f480" })).toHaveAttribute("href", "/catalog?kind=item");
      expect(screen.getByRole("link", { name: "Підклас · 0" })).toHaveAttribute("href", "/catalog?kind=subclass");
      expect(kindLinks().map((link) => link.textContent)).toEqual([
        "Клас · 12",
        "Підклас · 0",
        "Вид · 48",
        "Передісторія · 51",
        "Риса · 73",
        "Додаткова риса · 5",
        "Закляття · 1\u202f157",
        "Предмет · 20\u202f480",
      ]);
    });

    it("keeps the name and its count in one text box, so the button's flex gap cannot swallow the « · » spacing", async () => {
      stubApi({ "GET /api/v1/me": NOT_SIGNED_IN, "GET /api/v1/catalog/kinds": LOADED });
      renderAt(<LandingPage />);

      const spells = await screen.findByRole("link", { name: "Закляття · 1\u202f157" });
      // The flex items: the icon and one label; the count sits inside the label, after the name, in normal flow.
      expect(Array.from(spells.children).map((child) => child.tagName.toLowerCase())).toEqual(["svg", "span"]);
      const label = spells.querySelector(".app-home-kind-label");
      expect(label?.textContent).toBe("Закляття · 1\u202f157");
      expect(label?.firstChild?.textContent).toBe("Закляття");
      expect(label?.querySelector(".app-home-kind-count")?.textContent).toBe(" · 1\u202f157");
    });

    it("keeps the counts fresh for 5 minutes (the server caches them as long)", async () => {
      stubApi({ "GET /api/v1/me": NOT_SIGNED_IN, "GET /api/v1/catalog/kinds": LOADED });
      const { client } = renderAt(<LandingPage />);

      await screen.findByRole("link", { name: "Закляття · 1\u202f157" });
      const query = client.getQueryCache().find({ queryKey: ["catalog-kinds"] });
      expect((query?.options as { staleTime?: number } | undefined)?.staleTime).toBe(5 * 60 * 1000);
    });

    it("keeps the buttons, without numbers, when the counts fail", async () => {
      const fetchMock = stubApi({
        "GET /api/v1/me": NOT_SIGNED_IN,
        "GET /api/v1/catalog/kinds": { status: 503, body: problemBody(503, "unavailable", "Сервіс недоступний"), contentType: PROBLEM },
      });
      renderAt(<LandingPage />);

      await waitFor(() =>
        expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/api/v1/catalog/kinds"))).toBe(true),
      );
      await screen.findByRole("link", { name: "Створити запис" });
      expect(kindLinks().map((link) => link.textContent)).toEqual(KINDS.map(([name]) => name));
      expect(kindLinks().map((link) => link.getAttribute("href"))).toEqual(KINDS.map(([, kind]) => `/catalog?kind=${kind}`));
    });
  });
});
