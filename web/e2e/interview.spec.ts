import { execFileSync } from "node:child_process";
import { createHmac, randomUUID } from "node:crypto";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { SERVER_ENV } from "../playwright.config";

const PASSWORD = "four quiet green boats";

function invite(...seconds: number[]): string {
  const email = `${randomUUID()}@example.com`;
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
  const out = execFileSync("uv", ["run", "pevok", "new-interview", file, "--email", email], {
    cwd: "..",
    encoding: "utf8",
    env: { ...process.env, ...SERVER_ENV },
  });
  return "/interview#" + out.trim().split("#")[1];
}

/** What an authenticator app does with the key. */
function codeFor(key: string, later = 0): string {
  const letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  const bits = [...key.replace(/\s/g, "")]
    .map((c) => letters.indexOf(c).toString(2).padStart(5, "0"))
    .join("");
  const secret = Buffer.from(bits.match(/.{8}/g)!.map((b) => parseInt(b, 2)));
  const step = Buffer.alloc(8);
  step.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000) + later));
  const made = createHmac("sha1", secret).update(step).digest();
  const number = made.readUInt32BE(made[19]! & 15) & 0x7fffffff;
  return String(number % 1_000_000).padStart(6, "0");
}

async function signUp(page: Page) {
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Continue" }).click();
  const key = await page.locator("pre").innerText();
  await page.getByLabel("6-digit code").fill(codeFor(key));
  await page.getByRole("button", { name: "Confirm" }).click();
  await expect(page.locator(".codes li")).toHaveCount(8);
  const codes = await page.locator(".codes li").allInnerTexts();
  await page.getByText("I saved these codes").click();
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByRole("heading", { name: "Ready when you are" })).toBeVisible();
  return { key, codes };
}

async function begin(page: Page, link: string) {
  await page.goto(link);
  await page.getByText("I agree to be interviewed").click();
  await page.getByRole("button", { name: "Continue" }).click();
  const account = await signUp(page);
  await page.getByRole("button", { name: "Start" }).click();
  await expect(page.getByRole("timer")).toBeVisible();
  return account;
}

async function reply(page: Page, words: string) {
  await page.getByLabel("Your answer").fill(words);
  await page.getByRole("button", { name: "Send Answer" }).click();
}

test("a candidate takes a whole interview", async ({ page }, info) => {
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await page.goto(invite(60, 60));
  const go = page.getByRole("button", { name: "Continue" });
  await expect(go).toBeDisabled();
  expect(page.url()).not.toContain("#");
  await page.screenshot({ path: info.outputPath("1-welcome.png") });
  await page.getByText("I agree to be interviewed").click();
  await go.click();
  await signUp(page);
  await page.getByRole("button", { name: "Start" }).click();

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

test("the account steps, one by one", async ({ page }, info) => {
  await page.goto(invite(60));
  await page.getByText("I agree to be interviewed").click();
  await page.getByText("I need extra time").click();
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByRole("heading", { name: "Create your account" })).toBeVisible();
  await page.getByLabel("Password", { exact: true }).fill("aaaaaaaaaaaaaa");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByRole("alert")).toContainText("5 different");
  await page.screenshot({ path: info.outputPath("a1-password.png") });
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Continue" }).click();

  await page.getByLabel("6-digit code").fill("000000");
  await page.getByRole("button", { name: "Confirm" }).click();
  await expect(page.getByRole("alert")).toContainText("wrong or too old");
  await page.screenshot({ path: info.outputPath("a2-app.png") });
  await page.getByLabel("6-digit code").fill(codeFor(await page.locator("pre").innerText()));
  await page.getByRole("button", { name: "Confirm" }).click();
  await expect(page.locator(".codes li")).toHaveCount(8);
  await page.screenshot({ path: info.outputPath("a3-codes.png") });

  // Closing the page before saving the codes must not lock anyone out.
  await page.reload();
  await page.getByRole("button", { name: "Show New Codes" }).click();
  await expect(page.locator(".codes li")).toHaveCount(8);
  await page.getByText("I saved these codes").click();
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByText("up to 15 minutes")).toBeVisible();
  await page.screenshot({ path: info.outputPath("a4-ready.png") });
  const sideways = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
  expect(sideways).toBe(false);
});

test("the link alone does not open a started interview", async ({ page, browser }, info) => {
  const link = invite(120);
  const { key, codes } = await begin(page, link);
  for (const way of ["app", "backup"]) {
    const other = await (await browser.newContext()).newPage();
    await other.goto(link);
    await expect(other.getByRole("heading", { name: "Sign in to continue" })).toBeVisible();
    await other.getByLabel("Password", { exact: true }).fill(PASSWORD);
    if (way === "app") {
      await other.screenshot({ path: info.outputPath("a5-sign-in.png") });
      await other.getByLabel("6-digit code").fill(codeFor(key, 1));
    } else {
      await other.getByRole("button", { name: "Use a Backup Code" }).click();
      await other.getByLabel("Backup code").fill(codes[0]!);
    }
    await other.getByRole("button", { name: "Sign In" }).click();
    await expect(other.getByRole("heading", { name: "Question number 1?" })).toBeVisible();
  }
});

test("a session that ends in the middle asks to sign in, then goes on", async ({
  page,
  context,
}) => {
  const { codes } = await begin(page, invite(120));
  await page.getByLabel("Your answer").fill("Half an ans");
  await context.clearCookies();
  await context.setOffline(true);
  await context.setOffline(false);
  await expect(page.getByRole("heading", { name: "Sign in to continue" })).toBeVisible();
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Use a Backup Code" }).click();
  await page.getByLabel("Backup code").fill(codes[1]!);
  await page.getByRole("button", { name: "Sign In" }).click();
  await expect(page.getByLabel("Your answer")).toHaveValue("Half an ans");
});
