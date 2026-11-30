import { expect, test } from "../lib/fixtures.ts";
import { hasState, missingMessage } from "../lib/env.ts";
import { apiMe } from "../lib/entries.ts";

test.describe("акаунт second", () => {
  test.skip(!hasState("second"), missingMessage("second"));

  test("сесія жива: /me 200, у шапці ім'я користувача", async ({ page, context }) => {
    const me = await apiMe(context);
    await page.goto("/");
    await expect(page.locator(".app-user-name")).toHaveText(me.name);
    await expect(page.getByRole("button", { name: "Вийти" })).toBeVisible();
  });
});
