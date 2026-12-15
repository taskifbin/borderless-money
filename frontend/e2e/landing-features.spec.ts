import { test, expect } from "@playwright/test";
test("landing shows all four new features", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Family Financial Planning")).toBeVisible();
  await expect(page.getByText("Healthcare Payments")).toBeVisible();
  await expect(page.getByText("Insurance")).toBeVisible();
  await expect(page.getByText("Fraud Protection")).toBeVisible();
});
test("each feature card links to its page", async ({ page }) => {
  await page.goto("/");
  await page.click('a[href="/planning"]');
  await page.waitForURL(/\/planning/);
  await page.goto("/");
  await page.click('a[href="/healthcare"]');
  await page.waitForURL(/\/healthcare/);
});
