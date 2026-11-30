import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { stubApi } from "../../test/api";
import { ID } from "../../test/fixtures";
import { renderAt } from "../../test/render";
import { NewPage } from "./NewPage";

function renderNew(path = "/new") {
  return renderAt(
    <Routes>
      <Route path="/new" element={<NewPage />} />
      <Route path="/e/:id/edit" element={<p>Редактор відкрито</p>} />
    </Routes>,
    path,
  );
}

describe("NewPage", () => {
  it("creates the draft of the chosen kind, tracks entry-create and opens the editor", async () => {
    const track = vi.fn();
    (window as { umami?: unknown }).umami = { track };
    const fetchMock = stubApi({ "POST /api/v1/entries": { status: 201, body: { id: ID, draft_rev: 1 } } });
    renderNew();

    const create = screen.getByRole("button", { name: "Створити" });
    expect(create).toBeDisabled();
    await userEvent.click(screen.getByRole("radio", { name: /Предмет/ }));
    await userEvent.type(screen.getByLabelText(/Назва українською/), "Компас");
    await userEvent.click(create);

    expect(await screen.findByText("Редактор відкрито")).toBeInTheDocument();
    const body = JSON.parse(String(fetchMock.mock.calls[0][1]?.body));
    expect(body.category).toBe("item");
    expect(body.draft.name_uk).toBe("Компас");
    expect(body.draft.data).toMatchObject({ magical: false, rarity: null });
    expect(track).toHaveBeenCalledTimes(1);
    expect(track.mock.calls[0][0]({ url: "real" })).toMatchObject({ name: "entry-create", data: { kind: "item" } });
  });

  it("preselects ?kind= and offers every kind, classes, subclasses and species too", async () => {
    stubApi({});
    renderNew("/new?kind=species");

    await waitFor(() => expect(screen.getByRole("radio", { name: /Вид/ })).toBeChecked());
    expect(screen.getByRole("radio", { name: /^Клас/ })).toBeEnabled();
    expect(screen.getByRole("radio", { name: /Підклас/ })).toBeEnabled();
    expect(screen.queryByText("Скоро")).not.toBeInTheDocument();
  });
});
