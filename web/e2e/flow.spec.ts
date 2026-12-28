import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { finishedRehearsal } from "./helpers";

async function expectNoSeriousA11yIssues(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  const serious = violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(serious.map((v) => `${v.id}: ${v.nodes.length} nodes`)).toEqual([]);
}

test("landing explains the policy and switches to Vietnamese", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Rehearse tomorrow's lesson in English");
  await expect(page.getByText(/2371/).first()).toBeVisible();
  await expectNoSeriousA11yIssues(page);
  await page.getByRole("button", { name: /Vietnamese/ }).click();
  await expect(page.getByRole("link", { name: "Chuẩn bị bài dạy" })).toBeVisible();
});

test("a Vietnamese lesson plan becomes an English prep pack", async ({ page }) => {
  await page.goto("/prepare");
  await page.getByRole("button", { name: "Try the photosynthesis sample" }).click();
  await page.getByRole("button", { name: "Build my English pack" }).click();
  await expect(page).toHaveURL(/\/lessons\//);
  await expect(page.getByRole("heading", { name: "Subject terms" })).toBeVisible();
  await expect(page.getByText("chlorophyll").first()).toBeVisible();
  await expect(page.getByText("/ˈklɔːrəfɪl/")).toBeVisible();
  await expect(
    page
      .getByRole("link", { name: "Start the rehearsal" })
      .or(page.getByRole("button", { name: "Start the rehearsal" })),
  ).toBeVisible();
  await expectNoSeriousA11yIssues(page);
});

test("the readiness report shows score, terms and three drills", async ({ page, request }) => {
  const id = await finishedRehearsal(request);
  await page.goto(`/report/${id}`);
  await expect(page.getByRole("heading", { name: "Readiness report" })).toBeVisible();
  await expect(page.getByRole("button", { name: "chlorophyll" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Three drills for tonight" })).toBeVisible();
  await expect(page.getByText(/not an official MoET standard/)).toBeVisible();
  await expectNoSeriousA11yIssues(page);
});

test("the school view is labelled demo data and includes this device's rehearsal", async ({ page, request }) => {
  const id = await finishedRehearsal(request);
  await page.goto("/");
  await page.evaluate((rid) => localStorage.setItem("classact.mine", JSON.stringify([rid])), id);
  await page.goto("/school");
  await expect(page.getByText("Demo data: seeded teachers at a sample bilingual school.")).toBeVisible();
  await expect(page.getByRole("rowheader", { name: "You (this device)" })).toBeVisible();
  await expect(page.getByRole("rowheader")).toHaveCount(31);

  const chart = page.getByRole("img", { name: "Average readiness by week" });
  await chart.focus();
  await page.keyboard.press("Home");
  await expect(page.getByRole("status").filter({ hasText: "Week of" })).toBeVisible();
  await expectNoSeriousA11yIssues(page);
});

test("sign-in explains itself when auth is not configured", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByText(/Sign-in is not set up/)).toBeVisible();
  await page.getByRole("link", { name: "Open the demo school" }).click();
  await expect(page).toHaveURL(/\/school/);
});
