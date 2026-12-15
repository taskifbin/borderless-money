import { test, expect } from "@playwright/test";
test("sign up → dashboard", async ({ page }) => {
  await page.goto("/auth/signup");
  await page.fill('input[type=email]', `test-${Date.now()}@xpay.com`);
  await page.fill('input[name=password]', "TestPass123!");
  await page.fill('input[name="confirm"]', "TestPass123!");
  await page.click('button[type=submit]');
  await page.waitForURL(/\/dashboard/);
  await expect(page.locator("text=Welcome back")).toBeVisible();
});
test("protected route redirects to sign in", async ({ page }) => {
  await page.context().clearCookies();
  await page.goto("/planning");
  await page.waitForURL(/\/auth\/signin\?next=\/planning/);
});
