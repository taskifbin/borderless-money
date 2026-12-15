import { test, expect } from "@playwright/test";
test("Get Started and Sign In are real links", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator('a[href="/auth/signup"]')).toBeVisible();
  await expect(page.locator('a[href="/auth/signin"]')).toBeVisible();
});
test("no decorative buttons on landing", async ({ page }) => {
  await page.goto("/");
  const dead = await page.locator('button:not([aria-pressed]):not([aria-label]):not([type="submit"])').evaluateAll(
    els => els.filter(e => !e.getAttribute('aria-pressed') && !e.getAttribute('aria-expanded'))
  );
  expect(dead.length).toBe(0);
});
