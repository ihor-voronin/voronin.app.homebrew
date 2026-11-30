import { expect, test } from "@playwright/test";

import { hasState, missingMessage } from "../lib/env.ts";
import { apiMe } from "../lib/entries.ts";

const ID_URL = "https://id.voronin.app";

// Опційний проєкт: тест СПОЖИВАЄ збережену сесію main. Після нього: npm run login -- main.
test.describe("back-channel logout", () => {
  test.skip(!hasState("main"), missingMessage("main"));

  test("вихід на id.voronin.app закриває сесію homebrew упродовж ~10 с", async ({ page, context }) => {
    await apiMe(context); // сесія жива до виходу

    // Сторінка акаунта на id: кнопка «Вийти» (POST /account/logout → end_session на ZITADEL).
    // Саме id розсилає back-channel logout; homebrew при цьому сам не викликаємо.
    await page.goto(`${ID_URL}/account`);
    const signOut = page.getByRole("button", { name: "Вийти" });
    await expect(signOut, "id.voronin.app/account має показати «Вийти» (сесія на id жива?)").toBeVisible({ timeout: 30_000 });
    await signOut.click();
    await page.waitForURL(/id\.voronin\.app\/account\/signed-out|id\.voronin\.app\/ui\/v2\/login/, { timeout: 30_000 });

    await expect
      .poll(async () => (await context.request.get("/api/v1/me")).status(), {
        message: "homebrew /api/v1/me після виходу на id",
        timeout: 10_000,
        intervals: [500, 1_000],
      })
      .toBe(401);
  });
});
