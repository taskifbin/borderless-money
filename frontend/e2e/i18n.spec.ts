import { test, expect } from "@playwright/test";
test("lang toggle persists across navigation", async ({ page }) => {
  await page.goto("/");
  await page.click('button[aria-label*="বাংলা"]');
  await page.click('a[href="/planning"]');
  await expect(page.locator('html')).toHaveAttribute("lang", "bn");
});
test("lang persists on hard reload", async ({ page }) => {
  await page.goto("/");
  await page.click('button[aria-label*="বাংলা"]');
  await page.reload();
  await expect(page.locator('html')).toHaveAttribute("lang", "bn");
});
