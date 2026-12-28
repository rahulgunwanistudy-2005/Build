import { test } from "@playwright/test";
import { finishedRehearsal } from "./helpers";

// Review captures, not assertions. Run with: SCREENS=1 pnpm test:e2e screens --project=desktop
test.skip(!process.env.SCREENS, "set SCREENS=1 to capture review screenshots");

const OUT = "../media/raw/screens";

test("capture pages", async ({ page, request }) => {
  const id = await finishedRehearsal(request);
  const lesson = await (
    await request.post("http://localhost:8010/v1/lessons", {
      data: {
        title: "Photosynthesis",
        subject: "Biology",
        grade: "Grade 7",
        text: "Bài học quang hợp: diệp lục, glucôzơ, khí cacbonic.",
      },
    })
  ).json();
  await page.goto("/");
  await page.evaluate((rid) => localStorage.setItem("classact.mine", JSON.stringify([rid])), id);

  for (const lang of ["en", "vi"] as const) {
    await page.evaluate((l) => localStorage.setItem("classact.lang", l), lang);
    for (const [name, path] of [
      ["landing", "/"],
      ["prepare", "/prepare"],
      ["pack", `/lessons/${lesson.lesson_id}`],
      ["report", `/report/${id}`],
      ["school", "/school"],
      ["login", "/login"],
    ] as const) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      await page.waitForTimeout(400);
      await page.screenshot({ path: `${OUT}/${test.info().project.name}-${lang}-${name}.png`, fullPage: true });
    }
  }
});
