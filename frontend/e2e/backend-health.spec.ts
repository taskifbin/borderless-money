import { test, expect } from "@playwright/test";
test("no red banner when backend is up", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator('[role="alert"]')).toHaveCount(0);
});
