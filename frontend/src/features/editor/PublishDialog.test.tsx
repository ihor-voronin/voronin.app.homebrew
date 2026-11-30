import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { stubApi } from "../../test/api";
import { ID, PROBLEM, problemBody } from "../../test/fixtures";
import { gtagEvents, grantConsent } from "../../test/gtag";
import { renderAt } from "../../test/render";
import { PublishDialog } from "./PublishDialog";

function setup(routes: Parameters<typeof stubApi>[0] = {}, latestVersion = 1, visibility: "private" | "link" | "public" = "link") {
  const fetchMock = stubApi({
    [`PUT /api/v1/entries/${ID}/sharing`]: { status: 200, body: { visibility: "private", show_author: false } },
    [`POST /api/v1/entries/${ID}/publish`]: { status: 200, body: { n: 1, changed: true } },
    ...routes,
  });
  const onPublished = vi.fn();
  const onProblems = vi.fn();
  renderAt(
    <PublishDialog
      open
      id={ID}
      kind="spell"
      initial={{ visibility, showAuthor: true }}
      latestVersion={latestVersion}
      onClose={() => {}}
      onPublished={onPublished}
      onProblems={onProblems}
    />,
  );
  return { fetchMock, onPublished, onProblems };
}

describe("PublishDialog", () => {
  it("wraps its fields in a form with the technical id and name GA4 records (no entry id or name)", () => {
    setup();
    const forms = document.querySelectorAll("dialog form");
    expect(forms).toHaveLength(1);
    expect(forms[0]).toHaveAttribute("id", "entry-publish");
    expect(forms[0]).toHaveAttribute("name", "entry-publish");
    expect(forms[0].contains(screen.getByRole("radio", { name: /Приватний/ }))).toBe(true);
  });

  it("sends visibility and show_author", async () => {
    const { fetchMock, onPublished } = setup();

    expect(screen.getByRole("radio", { name: /За посиланням/ })).toBeChecked();
    await userEvent.click(screen.getByRole("radio", { name: /Приватний/ }));
    await userEvent.click(screen.getByRole("checkbox", { name: /Показувати ім'я автора/ }));
    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));

    await waitFor(() => expect(onPublished).toHaveBeenCalledWith(1));
    const calls = fetchMock.mock.calls.map(([url, init]) => [String(url), init?.method, init?.body]);
    expect(calls[0]).toEqual([
      `/api/v1/entries/${ID}/sharing`,
      "PUT",
      JSON.stringify({ visibility: "private", show_author: false }),
    ]);
    expect(calls[1][0]).toBe(`/api/v1/entries/${ID}/publish`);
    expect(calls[1][1]).toBe("POST");
  });

  it("offers three options, «Публічний (у каталозі)» first", () => {
    setup();
    const labels = screen.getAllByRole("radio").map((radio) => radio.closest("label")?.textContent ?? "");
    expect(labels).toHaveLength(3);
    expect(labels[0]).toContain("Публічний (у каталозі)");
    expect(labels[1]).toContain("За посиланням");
    expect(labels[2]).toContain("Приватний");
  });

  it("a first publish (latest_version 0) preselects «Публічний (у каталозі)» and sends public", async () => {
    const { fetchMock, onPublished } = setup({}, 0, "link");
    expect(screen.getByRole("radio", { name: /Публічний \(у каталозі\)/ })).toBeChecked();

    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));
    await waitFor(() => expect(onPublished).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][1]?.body).toBe(JSON.stringify({ visibility: "public", show_author: true }));
  });

  it.each([["private"], ["link"], ["public"]] as const)("a republish keeps the current visibility (%s)", (visibility) => {
    setup({}, 2, visibility);
    const checked = screen.getAllByRole("radio").filter((radio) => (radio as HTMLInputElement).checked);
    expect(checked).toHaveLength(1);
    const names = { private: /Приватний/, link: /За посиланням/, public: /Публічний/ };
    expect(checked[0].closest("label")?.textContent).toMatch(names[visibility]);
  });

  it("the confirm button submits the entry-publish form (GA4 records form_submit), and a submit publishes once", async () => {
    const { fetchMock, onPublished } = setup();

    const confirm = screen.getByRole("button", { name: "Опублікувати" });
    expect(confirm).toHaveAttribute("type", "submit");
    expect(confirm).toHaveAttribute("form", "entry-publish");

    fireEvent.submit(document.querySelector("form#entry-publish")!);

    await waitFor(() => expect(onPublished).toHaveBeenCalledWith(1));
    expect(fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/publish"))).toHaveLength(1);
  });

  it("tracks entry_publish with kind", async () => {
    grantConsent();
    const { onPublished } = setup();

    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));

    await waitFor(() => expect(onPublished).toHaveBeenCalled());
    expect(gtagEvents()).toEqual([["entry_publish", expect.objectContaining({ kind: "spell" })]]);
  });

  it("hands the 422 problems to the editor and does not track", async () => {
    grantConsent();
    const problems = [{ path: "data.school", message: "Немає поля" }];
    const { onProblems, onPublished } = setup({
      [`POST /api/v1/entries/${ID}/publish`]: {
        status: 422,
        contentType: PROBLEM,
        body: problemBody(422, "invalid", "Запис ще не можна опублікувати", { problems }),
      },
    });

    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));

    await waitFor(() => expect(onProblems).toHaveBeenCalledWith(problems));
    expect(onPublished).not.toHaveBeenCalled();
    expect(gtagEvents()).toEqual([]);
  });
});
