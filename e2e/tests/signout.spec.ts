import { expect, test } from "../lib/fixtures.ts";
import { hasState, missingMessage } from "../lib/env.ts";
import { apiMe } from "../lib/entries.ts";
import { BASE_URL } from "../lib/env.ts";

// Опційний проєкт: тест СПОЖИВАЄ збережену сесію main. Після нього: npm run login -- main.
test.describe("вихід кнопкою homebrew", () => {
  test.skip(!hasState("main"), missingMessage("main"));

  test("«Вийти» (POST /api/v1/auth/logout) закриває сесію й повертає на головну", async ({ page, context }) => {
    await apiMe(context);
    await page.goto("/");
    await expect(page.locator(".app-user-name")).toBeVisible();
    await page.getByRole("button", { name: "Вийти" }).click();

    // Через id.voronin.app (end_session з id_token_hint) браузер повертається на homebrew.
    await page.waitForURL((url) => url.origin === new URL(BASE_URL).origin, { timeout: 30_000 });
    await expect(page.getByRole("link", { name: "Увійти" }).first()).toBeVisible();
    expect((await context.request.get("/api/v1/me")).status()).toBe(401);
  });
});
