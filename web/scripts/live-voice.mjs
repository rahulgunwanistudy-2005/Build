// Live check, not part of CI: drives the deployed site in Chromium with a recorded teacher as the
// microphone, prints the captions as they arrive, then screenshots the room, engine panel and report.
// Usage: node scripts/live-voice.mjs <teacher.wav> <output-dir>
// Make the WAV with macOS `say -o x.aiff "..."` then `afconvert -f WAVE -d LEI16@48000 -c 1 x.aiff x.wav`,
// leaving about 9 s of silence after each sentence so the class can reply.
import { chromium } from "@playwright/test";
const [, , wav, out] = process.argv;
const SITE = "https://classact-web-5jun.onrender.com";
const browser = await chromium.launch({
  args: [
    "--use-fake-ui-for-media-stream",
    "--use-fake-device-for-media-stream",
    `--use-file-for-fake-audio-capture=${wav}`,
    "--autoplay-policy=no-user-gesture-required",
  ],
});
const ctx = await browser.newContext({ permissions: ["microphone"] });
const page = await ctx.newPage();
const logs = [];
page.on("console", (m) => {
  if (m.type() === "error" || /agent|rtm|error/i.test(m.text())) logs.push(`${m.type()}: ${m.text().slice(0, 200)}`);
});
page.on("response", (r) => {
  if (r.url().includes("onrender.com/v1/") && r.status() >= 400) logs.push(`HTTP ${r.status()} ${r.url()}`);
});
await page.goto(`${SITE}/prepare`);
await page.getByRole("button", { name: "Try the photosynthesis sample" }).click();
await page.getByRole("button", { name: "Build my English pack" }).click();
await page.waitForURL(/\/lessons\//, { timeout: 90000 });
const start = page
  .getByRole("link", { name: "Start the rehearsal" })
  .or(page.getByRole("button", { name: "Start the rehearsal" }));
await start.click();
await page.waitForURL(/\/rehearse\//, { timeout: 30000 });
await page.getByRole("button", { name: "Start the rehearsal" }).click();
const t0 = Date.now();
let last = "";
while (Date.now() - t0 < 125000) {
  await page.waitForTimeout(5000);
  const text = (
    await page
      .getByLabel("Live captions")
      .innerText()
      .catch(() => "")
  ).trim();
  if (text !== last) {
    console.log(`--- ${Math.round((Date.now() - t0) / 1000)}s\n${text}`);
    last = text;
  }
}
await page.screenshot({ path: `${out}/room.png` });
await page
  .getByRole("button", { name: /Show engine panel/ })
  .click()
  .catch(() => {});
await page.waitForTimeout(800);
await page.screenshot({ path: `${out}/room-engine.png`, fullPage: true });
const panel = await page
  .getByRole("complementary")
  .innerText()
  .catch(() =>
    page
      .locator("aside")
      .innerText()
      .catch(() => ""),
  );
console.log("ENGINE PANEL:\n" + panel);
await page.getByRole("button", { name: "End and see my report" }).click();
await page.waitForURL(/\/report\//, { timeout: 90000 });
await page.waitForTimeout(3000);
await page.screenshot({ path: `${out}/report.png`, fullPage: true });
console.log("report url", page.url());
console.log("logs:\n" + logs.join("\n"));
await browser.close();
