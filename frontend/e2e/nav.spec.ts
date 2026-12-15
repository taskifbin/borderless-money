import { test, expect } from "@playwright/test";
test("every TopNav link resolves", async ({ page }) => {
  for (const href of ["/", "/planning", "/healthcare", "/insurance"]) {
    await page.goto(href);
    await expect(page.locator("text=Application error")).toHaveCount(0);
    await expect(page.locator("h1").first()).toBeVisible();
  }
});
