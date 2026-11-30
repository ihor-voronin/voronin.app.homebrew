import { BASE_URL, hasState, missingMessage } from "../lib/env.ts";
import { archive, createSpell, e2eName, tracker } from "../lib/entries.ts";
import { expect, test } from "../lib/fixtures.ts";

const created = tracker("main");

test.describe("перевірки й помилки", () => {
  test.skip(!hasState("main"), missingMessage("main"));
  test.setTimeout(120_000);
  test.afterAll(async ({ browser }) => created.cleanup(browser));
  // Відповіді 4xx браузер пише в консоль: тут вони й є предметом перевірки.
  test.use({ watchOptions: { ignore: (m) => /status of (404|410|413|422)/.test(m.text()) } });

  test("неповна чернетка не публікується: українська помилка й перелік полів; завелика чернетка → 413", async ({
    page,
    context,
  }) => {
    const id = created.add(await createSpell(page, e2eName("неповне")));

    // Школа не обрана: діалог закривається, зверху помилка, під полем — що саме заповнити.
    await page.getByRole("button", { name: "Опублікувати" }).first().click();
    const dialog = page.getByRole("dialog");
    await dialog.getByRole("radio", { name: /Приватний/ }).check();
    await dialog.getByRole("button", { name: "Опублікувати" }).click();
    await expect(page.getByText("Запис ще не можна опублікувати")).toBeVisible();
    await expect(page.getByText("Заповніть поле «Школа»").first()).toBeVisible();
    await expect(page).toHaveURL(new RegExp(`/e/${id}/edit$`));

    // Те саме на рівні API: 422 з переліком полів (`problems`), версій немає.
    const refused = await context.request.post(`${BASE_URL}/api/v1/entries/${id}/publish`);
    expect(refused.status()).toBe(422);
    const body = (await refused.json()) as { problems: { path: string; message: string }[] };
    expect(body.problems.map((problem) => problem.path)).toContain("data.school");
    expect(body.problems.find((problem) => problem.path === "data.school")?.message).toBe("Заповніть поле «Школа»");

    // Чернетка понад 256 КБ: 413 «Чернетка завелика» (тіло 300 КБ < 512 КБ ліміту Caddy).
    const draftResponse = await context.request.get(`${BASE_URL}/api/v1/entries/${id}/draft`);
    const state = (await draftResponse.json()) as { draft: Record<string, unknown>; draft_rev: number };
    const huge = await context.request.put(`${BASE_URL}/api/v1/entries/${id}/draft`, {
      data: { draft: { ...state.draft, text_uk: "a".repeat(300_000) }, draft_rev: state.draft_rev },
    });
    expect(huge.status()).toBe(413);
    expect(((await huge.json()) as { title: string }).title).toBe("Чернетка завелика");

    expect(await archive(context, id)).toBe(204);
  });

  test("невідомі адреси: картка дає 404 сторінку, редактор чужого/невідомого запису — «Не знайдено»", async ({ page, context }) => {
    const missing = "hb-aaaaaaaaaa";
    const card = await page.goto(`/e/${missing}`);
    expect(card?.status()).toBe(404);
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Такого запису в майстерні немає");

    const malformed = await page.goto("/e/not-an-id");
    expect(malformed?.status()).toBe(404);

    // Редактор: сторінка застосунку, а відповідь API — 404, і застосунок каже про це по-людськи.
    expect((await context.request.get(`${BASE_URL}/api/v1/entries/${missing}/draft`)).status()).toBe(404);
    await page.goto(`/e/${missing}/edit`);
    await expect(page.getByText("Не знайдено", { exact: true })).toBeVisible();
    await expect(page.getByText("Такого запису немає або він недоступний. Перевірте посилання.")).toBeVisible();
  });
});
