import { execFileSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";

function invite(...seconds: number[]): string {
  const plan = {
    title: "Backend engineer",
    company: "Acme",
    seconds: 600,
    questions: seconds.map((s, i) => ({
      id: `q${i + 1}`,
      text: `Question number ${i + 1}?`,
      looking_for: `Aim ${i + 1}`,
      seconds: s,
    })),
  };
  const file = join(mkdtempSync(join(tmpdir(), "pevok-")), "plan.json");
  writeFileSync(file, JSON.stringify(plan));
  const out = execFileSync("uv", ["run", "pevok", "new-interview", file], {
    cwd: "..",
    encoding: "utf8",
    env: { ...process.env, PEVOK_DATABASE_URL: process.env.PEVOK_TEST_DATABASE_URL },
  });
  return "/interview#" + out.trim().split("#")[1];
}

async function begin(page: Page, link: string) {
  await page.goto(link);
  await page.getByText("I agree to be interviewed").click();
  await page.getByRole("button", { name: "Start" }).click();
}

async function reply(page: Page, words: string) {
  await page.getByLabel("Your answer").fill(words);
  await page.getByRole("button", { name: "Send Answer" }).click();
}

test("a candidate takes a whole interview", async ({ page }, info) => {
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await page.goto(invite(60, 60));
  const start = page.getByRole("button", { name: "Start" });
  await expect(start).toBeDisabled();
  expect(page.url()).not.toContain("#");
  await page.screenshot({ path: info.outputPath("1-welcome.png") });
  await page.getByText("I agree to be interviewed").click();
  await start.click();

  await expect(page.getByRole("heading", { name: "Question number 1?" })).toBeVisible();
  await expect(page.getByLabel("Your answer")).toBeFocused();
  await page.screenshot({ path: info.outputPath("2-question.png") });
  await reply(page, "First <b>answer</b>");
  await expect(page.getByRole("heading", { name: "Question number 2?" })).toBeVisible();
  await page.getByRole("button", { name: "Transcript", exact: true }).click();
  await expect(page.getByText("First <b>answer</b>")).toBeVisible();
  await page.screenshot({ path: info.outputPath("3-transcript.png") });
  await page.getByRole("button", { name: "Close transcript" }).click();
  await reply(page, "Second answer");
  await expect(page.getByRole("heading", { name: "Answers submitted" })).toBeVisible();
  await page.screenshot({ path: info.outputPath("4-done.png") });
  await page.reload();
  await expect(page.getByRole("heading", { name: "Answers submitted" })).toBeVisible();
  const sideways = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
  expect(sideways).toBe(false);
  expect(errors).toEqual([]);
});

test("a reload keeps the question, the draft and the clock", async ({ page }) => {
  await begin(page, invite(60));
  await page.getByLabel("Your answer").fill("Half an ans");
  await page.waitForTimeout(3000);
  await page.reload();
  await expect(page.getByLabel("Your answer")).toHaveValue("Half an ans");
  await expect(page.getByRole("timer")).toHaveText(/0:5\d/);
});

test("going offline and back loses nothing", async ({ page, context }, info) => {
  await begin(page, invite(60, 60));
  await page.getByLabel("Your answer").fill("Written before the drop");
  await context.setOffline(true);
  await expect(page.getByRole("heading", { name: "You are offline" })).toBeVisible();
  await page.screenshot({ path: info.outputPath("5-offline.png") });
  await context.setOffline(false);
  await expect(page.getByLabel("Your answer")).toHaveValue("Written before the drop");
  await page.getByRole("button", { name: "Send Answer" }).click();
  await expect(page.getByRole("heading", { name: "Question number 2?" })).toBeVisible();
});

test("when time runs out, what is typed is sent", async ({ page }) => {
  test.setTimeout(50_000);
  await begin(page, invite(30, 60));
  await page.getByLabel("Your answer").fill("Almost done");
  await expect(page.getByRole("heading", { name: "Question number 2?" })).toBeVisible({
    timeout: 40_000,
  });
  await page.getByRole("button", { name: "Transcript", exact: true }).click();
  await expect(page.getByText("Almost done")).toBeVisible();
});

test("skip, then end early", async ({ page }, info) => {
  await begin(page, invite(60, 60, 60));
  await page.getByRole("button", { name: "Skip Question" }).click();
  await expect(page.getByRole("heading", { name: "Question number 2?" })).toBeVisible();
  await page.getByRole("button", { name: "End", exact: true }).click();
  await page.screenshot({ path: info.outputPath("6-end.png") });
  await page.getByRole("button", { name: "Keep Going" }).click();
  await expect(page.getByRole("heading", { name: "Question number 2?" })).toBeVisible();
  await page.getByRole("button", { name: "End", exact: true }).click();
  await page.getByRole("button", { name: "End Interview" }).click();
  await expect(page.getByRole("heading", { name: "Answers submitted" })).toBeVisible();
});

test("ask for a person, and a broken link", async ({ page }) => {
  await page.goto(invite(60));
  await page.getByRole("button", { name: "Ask for a Person Instead" }).click();
  await expect(page.getByText("Acme can see your request")).toBeVisible();
  await page.goto("/interview#not-a-real-key");
  await expect(page.getByRole("heading", { name: /does not work any more/ })).toBeVisible();
});

test("time lost offline is given back, even after a reload", async ({ page, context }) => {
  await begin(page, invite(60));
  await expect(page.getByRole("timer")).toBeVisible();
  await context.setOffline(true);
  await page.waitForTimeout(12_000);
  await context.setOffline(false);
  await expect(page.getByRole("timer")).toHaveText(/0:5[3-9]|1:00/);
  await page.reload();
  await expect(page.getByRole("timer")).toHaveText(/0:5\d|1:00/);
});
