import type { BrowserContext, Page } from "@playwright/test";

import { hasState, missingMessage } from "../lib/env.ts";
import { apiPublishedSpell, archive, e2eName, tracker } from "../lib/entries.ts";
import { expect, test } from "../lib/fixtures.ts";

const created = tracker("main");
const GOOGLE = /google-analytics\.com|googletagmanager\.com|analytics\.google\.com/;

interface Hit {
  url: string;
  body: string;
}

/** Слухає запити до Google на рівні контексту (нічого не блокує й не підміняє). */
function listen(context: BrowserContext): Hit[] {
  const hits: Hit[] = [];
  context.on("request", (request) => {
    if (GOOGLE.test(request.url())) hits.push({ url: request.url(), body: request.postData() ?? "" });
  });
  return hits;
}

/** URL і тіло запиту як текст: кожна %-послідовність розкодовується окремо, тож одна «погана» не ламає решту. */
const readable = (hit: Hit): string =>
  `${hit.url} ${hit.body}`
    .replace(/\+/g, " ")
    .replace(/(?:%[0-9a-fA-F]{2})+/g, (chunk) => {
      try {
        return decodeURIComponent(chunk);
      } catch {
        return chunk;
      }
    });

/** Для звіту про помилку: подія (en), page_location (dl), заголовок (dt) і довжина тіла кожного запиту до GA. */
const dump = (hits: Hit[]): string =>
  hits
    .map((hit) => {
      const query = new URL(hit.url).searchParams;
      const fromBody = hit.body.replace(/\+/g, " ").slice(0, 300);
      return `${new URL(hit.url).pathname} en=${query.get("en")} dl=${query.get("dl")} dt=${query.get("dt")} body[${hit.body.length}]=${fromBody}`;
    })
    .join("\n");

async function visit(page: Page, paths: string[]): Promise<void> {
  for (const path of paths) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
  }
}

test.describe("аналітика й згода", () => {
  test.skip(!hasState("main"), missingMessage("main"));
  test.setTimeout(120_000);
  test.afterAll(async ({ browser }) => created.cleanup(browser));

  test("до згоди запитів до Google немає; після «Дозволити аналітику» вони без id, назви й справжніх шляхів", async ({
    page,
    context,
  }) => {
    // Збережений стан міг містити відповідь на банер: починаємо як нова людина (тільки сесія лишається).
    await context.clearCookies({ name: "vo_consent" });
    const name = e2eName("аналітика");
    const { id } = await apiPublishedSpell(context, name, { track: created.add });
    const hits = listen(context);

    await page.goto("/");
    await expect(page.getByRole("button", { name: "Дозволити аналітику" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Лише необхідні" })).toBeVisible();
    await visit(page, ["/library", `/e/${id}`, `/e/${id}/edit`]);
    expect(hits, "запити до Google до згоди").toHaveLength(0);

    await page.goto("/");
    await page.getByRole("button", { name: "Дозволити аналітику" }).click();
    await visit(page, ["/library", `/e/${id}`, `/e/${id}/edit`]);
    await expect.poll(() => hits.length, { message: "запити до Google після згоди", timeout: 20_000 }).toBeGreaterThan(0);
    // Дати двом page_view на сторінку долетіти.
    await page.waitForTimeout(3000);

    // 1) Витоки: id запису, назва, справжній шлях `/e/hb-…`.
    const leaks = hits.filter((hit) => {
      const text = readable(hit).toLowerCase();
      return text.includes(id) || /hb-[a-z2-7]{10}/.test(text) || text.includes(name.toLowerCase()) || text.includes("/e/hb");
    });
    expect(leaks.length, `запити до Google з id/назвою/справжнім шляхом:
${dump(leaks)}`).toBe(0);

    // 2) page_location має бути шаблоном `/e/:id`.
    expect(
      hits.some((hit) => readable(hit).includes("/e/:id")),
      `серед запитів до Google немає page_location зі шаблоном /e/:id. Усі запити:
${dump(hits)}`,
    ).toBe(true);

    expect(await archive(context, id)).toBe(204);
  });

  test("«Лише необхідні»: запитів до Google немає ніколи", async ({ page, context }) => {
    await context.clearCookies({ name: "vo_consent" });
    const hits = listen(context);
    await page.goto("/");
    await page.getByRole("button", { name: "Лише необхідні" }).click();
    await expect(page.getByRole("button", { name: "Лише необхідні" })).toHaveCount(0);
    await visit(page, ["/library", "/new", "/"]);
    await page.waitForTimeout(3000);
    expect(hits, "запити до Google після відмови").toHaveLength(0);
  });
});
