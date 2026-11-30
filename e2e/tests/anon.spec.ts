import { expect, test } from "../lib/fixtures.ts";

test.describe("анонім", () => {
  test("головна сторінка відображається без помилок консолі та CSP", async ({ page }) => {
    const response = await page.goto("/");
    expect(response?.status()).toBe(200);
    await expect(page).toHaveTitle(/homebrew/i);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByRole("link", { name: "Увійти" }).first()).toBeVisible();
    // Дати застосунку допрацювати (/me, аналітика) і зібрати все, що вони могли зламати.
    await page.waitForLoadState("networkidle");
  });

  test("/healthz відповідає {\"status\":\"ok\"}", async ({ request }) => {
    const response = await request.get("/healthz");
    expect(response.status()).toBe(200);
    expect(await response.json()).toEqual({ status: "ok" });
  });

  test("заголовки безпеки на /", async ({ request }) => {
    const headers = (await request.get("/")).headers();
    expect(headers["content-security-policy"]).toContain("default-src 'self'");
    expect(headers["strict-transport-security"]).toContain("max-age=");
    expect(headers["x-content-type-options"]).toBe("nosniff");
  });

  test.describe("очікувані відмови 4xx", () => {
    // Браузер пише в консоль кожну відповідь 4xx: тут вони й є предметом перевірки.
    test.use({ watchOptions: { ignore: (m) => /status of (404|401)/.test(m.text()) } });

    test("/no-such-page показує 404", async ({ page }) => {
      const response = await page.goto("/no-such-page");
      expect(response?.status()).toBe(404);
      await expect(page.getByRole("heading", { level: 1 })).toContainText("Такого запису в майстерні немає");
    });

    test("без сесії /api/v1/me → 401, а /library пропонує вхід", async ({ page, request }) => {
      expect((await request.get("/api/v1/me")).status()).toBe(401);
      await page.goto("/library");
      await expect(page.getByText("Увійдіть, щоб побачити свої записи")).toBeVisible();
    });
  });
});
