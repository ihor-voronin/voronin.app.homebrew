import { vi } from "vitest";

export type Reply = { status: number; body?: unknown; contentType?: string };

export const ME = { sub: "sub-1", name: "Ігор", picture: null };
export const NOT_SIGNED_IN: Reply = {
  status: 401,
  body: {
    type: "about:blank",
    status: 401,
    title: "Потрібно увійти",
    detail: "Увійдіть через id.voronin.app, щоб продовжити.",
    instance: "/api/v1/me",
    code: "unauthorized",
  },
  contentType: "application/problem+json",
};

/** Replaces `fetch` with answers by `"METHOD /path"` (query ignored); an unlisted request is a 404 problem. */
export function stubApi(routes: Record<string, Reply>): ReturnType<typeof vi.fn> {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const raw = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const url = new URL(raw, "http://localhost");
    const key = `${(init?.method ?? "GET").toUpperCase()} ${url.pathname}`;
    const reply: Reply = routes[key] ?? {
      status: 404,
      body: { type: "about:blank", status: 404, title: "Не знайдено", detail: key, instance: url.pathname, code: "not_found" },
      contentType: "application/problem+json",
    };
    const body = reply.body === undefined ? null : typeof reply.body === "string" ? reply.body : JSON.stringify(reply.body);
    return new Response(reply.status === 204 ? null : body, {
      status: reply.status,
      headers: { "Content-Type": reply.contentType ?? "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}
