import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { codeFor, PASSWORD, pevok, reply } from "./helpers";

async function join(page: Page, path = "/practice"): Promise<string> {
  const email = `${randomUUID()}@example.com`;
  await page.goto(path);
  await page.getByLabel("Your name").fill("Ama Mensah");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Create Account" }).click();
  await expect(page.getByRole("heading", { name: "Hi Ama" })).toBeVisible();
  return email;
}

const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });

async function quick(page: Page, job = "Nurse") {
  await page.getByLabel("What job do you want to practise for?").fill(job);
  await button(page, "Start Now").click();
  await expect(page.getByRole("timer")).toBeVisible();
}

test("the first page leads to both sides", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("link", { name: "I am hiring" })).toHaveAttribute("href", "/hire");
  await page.getByRole("link", { name: "I want to practise" }).click();
  await expect(page.getByRole("heading", { name: "Create your account" })).toBeVisible();
  await expect(page.getByLabel("Your name")).toBeFocused();
});

test("one question first, kept after making an account", async ({ page }) => {
  await page.goto("/practice");
  await page.getByRole("link", { name: "Try One Question First" }).click();
  await reply(page, "I am a nurse in my last year.");
  await expect(page.getByText("Only on this device so far")).toBeVisible();
  await button(page, "Create Account to Keep This").click();
  await page.getByLabel("Your name").fill("Ama Mensah");
  await page.getByLabel("Email").fill(`${randomUUID()}@example.com`);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await button(page, "Create Account").click();
  await expect(page.getByText("Your answer is saved")).toBeVisible();
  await expect(page.locator("blockquote")).toHaveText("I am a nurse in my last year.");
});

test("a whole practice, from the job to the record", async ({ page }) => {
  await join(page);
  await expect(page.getByRole("heading", { name: "Hi Ama" })).toBeVisible();
  await button(page, "Start Now").click();
  await expect(page.getByText("Write a job first.")).toBeVisible();
  await quick(page);

  await button(page, "Give Me a Hint").click();
  await expect(page.getByText("You could begin with")).toBeVisible();
  await reply(page, "My first try.");
  await expect(page.getByRole("heading", { name: "Does your answer show" })).toBeVisible();
  await button(page, "Try Again").click();
  await expect(page.getByLabel("Your answer")).toHaveValue("My first try.");
  await reply(page, "My second try.");
  await expect(page.locator(".cmp .words")).toHaveText("My second try.");
  await button(page, "Save Answer").click();
  await expect(button(page, "Saved")).toBeDisabled();
  await button(page, "Next Question").click();
  await expect(page.getByText("Question 2 of 3")).toBeVisible();
  await expect(page.getByLabel("Your answer")).toHaveValue("");
  await button(page, "Skip").click();
  await expect(page.getByText("Question 3 of 3")).toBeVisible();
  await reply(page, "The last one.");
  await button(page, "Finish").click();

  await expect(page.getByText("2 of 3 questions answered")).toBeVisible();
  await page.getByText("1 earlier try").click();
  await expect(page.getByText("My first try.")).toBeVisible();
  await button(page, "Answer It Now").click();
  await page.getByLabel("Your new answer").fill("Now I know.");
  await button(page, "Save New Answer").click();
  await expect(page.getByText("3 of 3 questions answered")).toBeVisible();

  await page.getByRole("link", { name: "Saved" }).click();
  await expect(page.getByText("My second try.")).toBeVisible();
  await button(page, "Add Note").click();
  await page.getByLabel("Note to yourself").fill("Shorter");
  await button(page, "Save Note").click();
  await expect(page.locator(".nt")).toHaveText("Shorter");
  await page.getByLabel("Search saved answers").fill("nothing like it");
  await expect(page.getByRole("heading", { name: "No saved answer matches" })).toBeVisible();
  await button(page, "Clear Search and Filters").click();
  await button(page, "Remove").click();
  await button(page, "Remove Answer").click();
  await expect(page.getByRole("heading", { name: "Nothing saved yet" })).toBeVisible();
});

test("stopping and carrying on", async ({ page }) => {
  await join(page);
  await quick(page);
  await page.getByLabel("Your answer").fill("Half a sentence");
  await button(page, "Pause").click();
  await expect(page.getByRole("heading", { name: "Paused" })).toBeVisible();
  await button(page, "Go Home").click();
  await expect(page.locator(".carry")).toContainText("Half a sentence");
  await button(page, "Continue").click();
  await expect(page.getByLabel("Your answer")).toHaveValue("Half a sentence");
  await page.getByLabel("Your answer").fill("Half a sentence, and more");
  await page.reload();
  await expect(page.getByLabel("Your answer")).toHaveValue("Half a sentence, and more");
  await button(page, "End").click();
  await button(page, "End Practice").click();
  await expect(page.getByText("0 of 3 questions answered")).toBeVisible();
  await button(page, "Delete This Practice").click();
  await button(page, "Delete Practice").click();
  await expect(page.getByRole("heading", { name: "No practices yet" })).toBeVisible();
});

test("like the real one, the clock ends it and keeps the words", async ({ page }) => {
  await page.clock.install();
  await join(page);
  await page.getByRole("link", { name: "New Practice" }).click();
  await page.getByLabel("Job title").fill("Nurse");
  await button(page, "5 min").click();
  await button(page, "Like the real one").click();
  await button(page, "Start Practice").click();
  await expect(page.getByRole("timer")).toBeVisible();
  await expect(button(page, "Pause")).toHaveCount(0);
  await expect(button(page, "Give Me a Hint")).toHaveCount(0);
  await page.getByLabel("Your answer").fill("As far as I got");
  await page.clock.runFor(4000);
  // The server's own clock has barely moved, so only the page thinks the time is up.
  await page.route("**/draft", (route) => route.abort());
  await page.clock.fastForward(300_000);
  await expect(page.locator("blockquote")).toHaveText("As far as I got");
});

test("the clock ends while the connection is gone", async ({ page, context }) => {
  await page.clock.install();
  await join(page);
  await page.goto("/practice/new?job=Nurse");
  await button(page, "Like the real one").click();
  await button(page, "Start Practice").click();
  await page.getByLabel("Your answer").fill("Written on a train");
  await context.setOffline(true);
  await page.clock.fastForward(601_000);
  await expect(page.getByText("Check your connection")).toBeVisible();
  await context.setOffline(false);
  await page.clock.runFor(4000);
  await expect(page.locator("blockquote")).toHaveText("Written on a train");
});

test("an answer survives a lost connection", async ({ page, context }) => {
  await join(page);
  await quick(page);
  await page.getByLabel("Your answer").fill("Do not lose me");
  await context.setOffline(true);
  await button(page, "Send Answer").click();
  await expect(page.getByText("Check your connection")).toBeVisible();
  await expect(page.getByLabel("Your answer")).toHaveValue("Do not lose me");
  await context.setOffline(false);
  await button(page, "Send Answer").click();
  await expect(page.locator(".cmp .words")).toHaveText("Do not lose me");
});

test("choosing questions by hand", async ({ page }) => {
  await join(page);
  await page.getByRole("link", { name: "Questions" }).first().click();
  await expect(page.getByText("25 questions")).toBeVisible();
  await page.getByLabel("Kind").selectOption("Case study");
  await expect(page.getByText("5 questions")).toBeVisible();
  await button(page, "5 years or more").click();
  await page
    .getByRole("button", { name: /^Add: / })
    .first()
    .click();
  await page
    .getByRole("button", { name: /^Add: / })
    .first()
    .click();
  await button(page, "Practise Them").click();
  await expect(page.getByText("Question 1 of 2")).toBeVisible();
  await reply(page, "First I would ask.");
  await expect(page.locator(".cmp")).toBeVisible();
  await page.goto("/practice/questions");
  await page.getByLabel("Status").selectOption("Tried");
  await expect(page.getByText("1 question", { exact: true })).toBeVisible();
});

test("signing in, a phone app, and leaving for good", async ({ page }) => {
  const email = await join(page);
  await page.goto("/practice/settings/security");
  await button(page, "Add Phone App").click();
  await page.getByLabel("Current password").fill(PASSWORD);
  await button(page, "Continue").click();
  const key = await page.locator("pre").innerText();
  await page.getByLabel("6-digit code it shows").fill(codeFor(key));
  await button(page, "Confirm").click();
  await expect(page.locator(".codes li")).toHaveCount(8);
  const [code] = await page.locator(".codes li").allInnerTexts();
  await button(page, "I Saved Them").click();
  await expect(page.getByText("8 left")).toBeVisible();

  await button(page, "Your account").click();
  await button(page, "Sign Out").click();
  await expect(page.getByRole("heading", { name: "Sign in to continue" })).toBeVisible();
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("6-digit code").fill(codeFor(key, 1));
  await button(page, "Sign In").click();
  await expect(page.getByRole("heading", { name: "Hi Ama" })).toBeVisible();

  await page.goto("/practice/settings/data");
  const saving = page.waitForEvent("download");
  await button(page, "Download").click();
  expect(JSON.parse(readFileSync(await (await saving).path(), "utf8")).email).toBe(email);
  await button(page, "Delete Account").click();
  const box = page.getByRole("dialog");
  await box.getByLabel("Current password").fill(PASSWORD);
  await button(page, "Use a Backup Code").click();
  await box.getByLabel("Backup code").fill(code!);
  await box.getByRole("button", { name: "Delete Account" }).click();
  await expect(page.getByRole("heading", { name: "Sign in to continue" })).toBeVisible();
});

test("a lost password", async ({ page }) => {
  const email = await join(page);
  await expect(page.getByRole("heading", { name: "Hi Ama" })).toBeVisible();
  const password = pevok("reset-sign-in", "--practice", email).split("\n").at(-1)!;
  await page.goto("/practice/sign-in");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await button(page, "Sign In").click();
  await expect(page.getByRole("heading", { name: "Hi Ama" })).toBeVisible();
});

test("no page is wider than the screen", async ({ page }) => {
  await join(page);
  await quick(page, "A job title that is long enough to need two lines on a small phone screen");
  const fits = async () =>
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth - innerWidth),
      page.url(),
    ).toBeLessThanOrEqual(0);
  await fits();
  await reply(page, "word ".repeat(60) + "x".repeat(200));
  await expect(page.locator(".cmp")).toBeVisible();
  await fits();
  await button(page, "Save Answer").click();
  await button(page, "End").click();
  await button(page, "End Practice").click();
  await expect(page.locator("blockquote")).toBeVisible();
  await fits();
  for (const path of ["", "/new", "/questions", "/saved", "/progress", "/settings/data"]) {
    await page.goto("/practice" + path);
    await expect(page.locator("h1")).toBeVisible();
    await expect(page.locator(".wait")).toHaveCount(0);
    await fits();
  }
});
