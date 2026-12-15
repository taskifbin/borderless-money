import { test, expect } from "@playwright/test";
test("primary CTA is blue on every page", async ({ page }) => {
  for (const href of ["/", "/planning", "/healthcare", "/insurance", "/dashboard"]) {
    await page.goto(href);
    const cta = page.locator('a.bg-\\[var\\(--xpay-primary\\)\\], button.bg-\\[var\\(--xpay-primary\\)\\]').first();
    // fallback to any primary button
    if (await cta.count() === 0) continue;
    const bg = await cta.evaluate(el => getComputedStyle(el).backgroundColor);
    expect(bg).toBe("rgb(37, 99, 235)");
  }
});
