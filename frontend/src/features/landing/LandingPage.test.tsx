import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useLocation } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { ME, NOT_SIGNED_IN, stubApi } from "../../test/api";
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
});
