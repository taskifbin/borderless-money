import { test, expect } from "@playwright/test";
test("no fabricated social proof", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("text=/4\\.9/")).toHaveCount(0);
  await expect(page.locator("text=/Trusted by/")).toHaveCount(0);
});
