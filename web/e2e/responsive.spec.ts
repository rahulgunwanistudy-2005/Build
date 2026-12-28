import { expect, test } from "@playwright/test";

for (const path of ["/", "/prepare", "/school"]) {
  test(`no horizontal page overflow on a phone: ${path}`, async ({ page }) => {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow).toBeLessThanOrEqual(1);
  });
}
