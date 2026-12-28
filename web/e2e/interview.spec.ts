import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";
import { begin, codeFor, invite, PASSWORD, reply, signUp } from "./helpers";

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
  // The question stays, and so does the box: thinking and typing go on.
  await expect(page.getByRole("heading", { name: "Question number 1?" })).toBeVisible();
  await page.getByLabel("Your answer").fill("Written during the drop");
  await expect(page.getByRole("button", { name: "Send Answer" })).toBeDisabled();
  await page.screenshot({ path: info.outputPath("5-offline.png") });
  await context.setOffline(false);
  await expect(page.getByLabel("Your answer")).toHaveValue("Written during the drop");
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
  await page.getByRole("button", { name: "Keep Answering" }).click();
  await expect(page.getByRole("heading", { name: "Question number 1?" })).toBeVisible();
  await page.getByRole("button", { name: "Skip Question" }).click();
  await page.getByRole("button", { name: "Skip It" }).click();
  await expect(page.locator(".toast")).toContainText("Question skipped");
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
  await page.getByLabel("Password", { exact: true }).fill("four quiet");
  await expect(page.getByText("2 more to go")).toBeVisible();
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.locator("#rule")).toHaveClass("bad");
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await expect(page.getByText("Long enough")).toBeVisible();
  await page.getByRole("button", { name: "Show password" }).click();
  await expect(page.getByLabel("Password", { exact: true })).toHaveAttribute("type", "text");
  await page.getByRole("button", { name: "Continue" }).click();

  // Apps show the code with a space, so people paste it with one.
  await page.getByLabel("6-digit code").fill("000 000");
  await expect(page.getByLabel("6-digit code")).toHaveValue("000000");
  // The boxes must not slide sideways, or the first digit is cut off.
  expect(await page.locator(".digits").evaluate((box) => box.scrollLeft)).toBe(0);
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
  const saving = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download" }).click();
  const file = await readFile(await (await saving).path(), "utf8");
  expect(file.trim().split("\n")).toEqual(await page.locator(".codes li").allInnerTexts());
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
