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
    const sharing = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/sharing"));
    expect(sharing?.[1]?.body).toBe(JSON.stringify({ visibility: "public", show_author: true }));
  });

  it("going public publishes first, so the sharing checks the version just published (a name the draft fixed)", async () => {
    // The server as it is: making the entry public checks its latest published version, whose name clashes until the
    // draft's new name is published.
    let published = false;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = new URL(String(input), "http://localhost").pathname;
      const json = { "Content-Type": "application/json" };
      if (init?.method === "POST" && path === `/api/v1/entries/${ID}/publish`) {
        published = true;
        return new Response(JSON.stringify({ n: 2, changed: true }), { status: 200, headers: json });
      }
      if (init?.method === "PUT" && path === `/api/v1/entries/${ID}/sharing`) {
        if (!published) {
          const problems = [{ path: "name_uk", message: "Назва «Напіврослик» уже є у книзі гравця: змініть назву", code: "name_taken" }];
          const body = problemBody(409, "name_taken", "Назва «Напіврослик» уже зайнята", { problems, name: "Напіврослик", clash: "dnd" });
          return new Response(JSON.stringify(body), { status: 409, headers: { "Content-Type": PROBLEM } });
        }
        return new Response(JSON.stringify({ visibility: "public", show_author: true }), { status: 200, headers: json });
      }
      return new Response(null, { status: 404 });
    });
    vi.stubGlobal("fetch", fetchMock);
    const onPublished = vi.fn();
    const onProblems = vi.fn();
    renderAt(
      <PublishDialog
        open
        id={ID}
        kind="species"
        initial={{ visibility: "link", showAuthor: true }}
        latestVersion={1}
        onClose={() => {}}
        onPublished={onPublished}
        onProblems={onProblems}
      />,
    );

    await userEvent.click(screen.getByRole("radio", { name: /Публічний \(у каталозі\)/ }));
    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));

    await waitFor(() => expect(onPublished).toHaveBeenCalledWith(2));
    expect(onProblems).not.toHaveBeenCalled();
    const calls = fetchMock.mock.calls.map(([url, init]) => `${init?.method} ${new URL(String(url), "http://localhost").pathname}`);
    expect(calls).toEqual([`POST /api/v1/entries/${ID}/publish`, `PUT /api/v1/entries/${ID}/sharing`]);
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

  it("hands a 409 name_taken to the editor as a problem of the name field", async () => {
    const problems = [{ path: "name_uk", message: "Назва «Напіврослик» уже є у книзі гравця: змініть назву", code: "name_taken" }];
    const { onProblems, onPublished } = setup({
      [`PUT /api/v1/entries/${ID}/sharing`]: {
        status: 409,
        contentType: PROBLEM,
        body: problemBody(409, "name_taken", "Назва «Напіврослик» уже зайнята", { problems, name: "Напіврослик", clash: "dnd" }),
      },
    });

    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));

    await waitFor(() => expect(onProblems).toHaveBeenCalledWith(problems));
    expect(onPublished).not.toHaveBeenCalled();
  });

  it("hands a publish's parent_not_public (a 422 invalid with the code on the problem) to the editor", async () => {
    const problems = [{ path: "data.subrace_of", message: "Батьківський вид hb-parentaaaa не відкритий для всіх", code: "parent_not_public" }];
    const { onProblems } = setup({
      [`POST /api/v1/entries/${ID}/publish`]: {
        status: 422,
        contentType: PROBLEM,
        body: problemBody(422, "invalid", "Запис ще не можна опублікувати", { problems }),
      },
    });

    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));

    await waitFor(() => expect(onProblems).toHaveBeenCalledWith(problems));
  });

  it("hands a sharing's 409 parent_not_public to the editor", async () => {
    const problems = [{ path: "data.subrace_of", message: "Батьківський вид hb-parentaaaa не відкритий для всіх", code: "parent_not_public" }];
    const { onProblems } = setup({
      [`PUT /api/v1/entries/${ID}/sharing`]: {
        status: 409,
        contentType: PROBLEM,
        body: problemBody(409, "parent_not_public", "Батьківський запис не відкритий для всіх", { problems }),
      },
    });

    await userEvent.click(screen.getByRole("radio", { name: /Публічний \(у каталозі\)/ }));
    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));

    await waitFor(() => expect(onProblems).toHaveBeenCalledWith(problems));
  });

  it("a version published whose sharing then fails still refreshes the editor, and says it did not become public", async () => {
    const problems = [{ path: "name_uk", message: "Назва «Напіврослик» уже є у книзі гравця: змініть назву", code: "name_taken" }];
    const { fetchMock, onProblems, onPublished } = setup({
      [`PUT /api/v1/entries/${ID}/sharing`]: {
        status: 409,
        contentType: PROBLEM,
        body: problemBody(409, "name_taken", "Назва «Напіврослик» уже зайнята", { problems, name: "Напіврослик", clash: "dnd" }),
      },
    });

    await userEvent.click(screen.getByRole("radio", { name: /Публічний \(у каталозі\)/ }));
    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));

    expect(
      await screen.findByText("Версію 1 опубліковано, але публічною вона не стала: Назва «Напіврослик» уже є у книзі гравця: змініть назву"),
    ).toBeInTheDocument();
    expect(onPublished).toHaveBeenCalledWith(1, true);
    expect(onProblems).toHaveBeenCalledWith(problems);
    expect(fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/publish"))).toHaveLength(1);
    expect(screen.getByRole("dialog")).toBeInTheDocument(); // stays open: the message is read here
  });

  it("a sharing that fails on the server after the publish says so too", async () => {
    const { onProblems, onPublished } = setup({
      [`PUT /api/v1/entries/${ID}/sharing`]: {
        status: 503,
        contentType: PROBLEM,
        body: problemBody(503, "unavailable", "Сервіс тимчасово недоступний"),
      },
    });

    await userEvent.click(screen.getByRole("radio", { name: /Публічний \(у каталозі\)/ }));
    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));

    expect(await screen.findByText(/^Версію 1 опубліковано, але публічною вона не стала: Сервіс тимчасово недоступний/)).toBeInTheDocument();
    expect(onPublished).toHaveBeenCalledWith(1, true);
    expect(onProblems).not.toHaveBeenCalled();
  });

  it("keeps another 409 in the dialog", async () => {
    const { onProblems } = setup({
      [`POST /api/v1/entries/${ID}/publish`]: {
        status: 409,
        contentType: PROBLEM,
        body: problemBody(409, "conflict", "Публікація не вдалася"),
      },
    });

    await userEvent.click(screen.getByRole("button", { name: "Опублікувати" }));

    expect(await screen.findByText(/Публікація не вдалася/)).toBeInTheDocument();
    expect(onProblems).not.toHaveBeenCalled();
  });
});
