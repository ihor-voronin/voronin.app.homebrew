import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { stubApi } from "../../test/api";
import { ID, PROBLEM, problemBody } from "../../test/fixtures";
import { gtagEvents, grantConsent } from "../../test/gtag";
import { renderAt } from "../../test/render";
import { PublishDialog } from "./PublishDialog";

function setup(routes: Parameters<typeof stubApi>[0] = {}) {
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
      initial={{ visibility: "link", showAuthor: true }}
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
