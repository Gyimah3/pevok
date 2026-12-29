import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";
import { employer, noSidewaysScroll, reply, signUp } from "./helpers";

test("watching an interview while it goes on", async ({ page, browser }, info) => {
  test.setTimeout(90_000);
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  const shot = (on: typeof page, name: string) =>
    on.screenshot({ path: info.outputPath(`${name}.png`) });
  const name = `Ama ${randomUUID().slice(0, 8)}`;

  await employer(page);
  await page.getByRole("button", { name: "New Interview" }).first().click();
  await page.getByLabel("Job title").fill("Backend engineer");
  await page.getByLabel("Company").fill("Northwind");
  await expect(page.getByRole("switch", { name: /Your team may watch live/ })).toBeChecked();
  for (const [text, aim] of [
    ["Tell me about a time you made something faster.", "What was slow"],
    ["Who helped you?", "Their own part"],
  ]) {
    await page.getByRole("button", { name: "Add Question" }).click();
    await page.getByLabel("Question", { exact: true }).fill(text!);
    await page.getByLabel("Point 1", { exact: true }).fill(aim!);
  }
  await expect(page.getByText("Saved automatically")).toBeVisible();
  await page.getByRole("button", { name: "Invite Candidate" }).click();
  await page.getByLabel("Name").fill(name);
  await page.getByLabel("Email").fill(`${randomUUID()}@example.com`);
  await page.getByRole("button", { name: "Make Link" }).click();
  const link = await page.getByLabel("Private link").inputValue();
  await page.getByRole("button", { name: "Close", exact: true }).click();

  // The candidate is told before agreeing, and again before the start.
  const ama = await (await browser.newContext({ viewport: page.viewportSize()! })).newPage();
  await ama.goto("/interview#" + link.split("#")[1]);
  await expect(ama.getByText("Someone at Northwind may watch while I answer")).toBeVisible();
  await ama.getByText("I agree to be interviewed").click();
  await ama.getByRole("button", { name: "Continue" }).click();
  await signUp(ama);
  await expect(ama.getByText("A person may watch")).toBeVisible();
  await shot(ama, "l1-told");
  await ama.getByRole("button", { name: "Start" }).click();
  await ama.getByLabel("Your answer").fill("Our search page took nine");
  await expect(ama.getByText("is watching")).toHaveCount(0);

  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /^Live/ }).click();
  const card = page.getByRole("article").filter({ hasText: name });
  await expect(card).toContainText("Tell me about a time you made something faster.");
  await expect(card).toContainText("Question 1 of 2");
  // Only cards on the screen are watched, and other interviews may come before this one.
  await card.scrollIntoViewIfNeeded();
  // The card shows their words as they type, and they can see that someone watches.
  await expect(card).toContainText("Our search page took nine");
  await expect(ama.getByText("Someone from Northwind is watching")).toBeVisible();
  await ama.getByLabel("Your answer").press("End");
  await ama.getByLabel("Your answer").pressSequentially(" long");
  await expect(card).toContainText("Our search page took nine long");
  await expect(page.getByText("is invited. Now send them the link").first()).toBeHidden();
  await shot(page, "l2-live");
  await noSidewaysScroll(page);

  await card.getByRole("link", { name }).click();
  await expect(page.getByText("Ama can see that you are watching")).toBeVisible();
  await expect(ama.getByText("Someone from Northwind is watching")).toBeVisible();
  const theirs = page.getByRole("region", { name: "Their page" });
  await expect(theirs).toContainText("Our search page took nine long");
  await ama.getByLabel("Your answer").pressSequentially(" seconds to open.");
  await expect(theirs).toContainText("Our search page took nine long seconds to open.");
  await shot(page, "l3-watch");
  await shot(ama, "l4-sign");
  await noSidewaysScroll(page);
  await noSidewaysScroll(ama);

  await page.getByRole("button", { name: "Hint" }).click();
  await expect(page.getByText("No AI takes part in this interview")).toBeVisible();
  await reply(ama, "Our search page took nine seconds. I found the cause.");
  await expect(theirs).toContainText("Who helped you?");
  await expect(theirs).not.toContainText("nine seconds");
  await page.getByRole("button", { name: "Answers" }).click();
  await expect(page.getByText("I found the cause.")).toBeVisible();
  await shot(page, "l5-answers");
  await page.getByRole("button", { name: "Activity" }).click();
  await expect(page.getByText("Answer sent")).toBeVisible();
  await shot(page, "l6-activity");

  // Watching again after a reload, and the sign goes when the watcher leaves.
  await page.reload();
  await expect(theirs).toContainText("Who helped you?");
  await page.getByRole("link", { name: "All Interviews" }).click();
  await card.scrollIntoViewIfNeeded();
  await expect(card).toContainText("Nothing written yet");
  await page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: "Changes" })
    .click();
  await expect(ama.getByText("is watching")).toHaveCount(0);
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /^Live/ }).click();
  await card.getByRole("link", { name }).click();
  await expect(ama.getByText("Someone from Northwind is watching")).toBeVisible();
  await reply(ama, "A colleague checked my numbers.");
  await expect(page.getByRole("heading", { name: `${name} has finished` })).toBeVisible();
  await page.getByRole("link", { name: "Read Answers" }).click();
  await page.getByRole("button", { name: "Open All" }).click();
  await expect(page.getByText("A colleague checked my numbers.")).toBeVisible();
  await page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: "Changes" })
    .click();
  await expect(page.getByRole("row").filter({ hasText: name }).first()).toContainText(
    "Watched an interview",
  );
  expect(errors).toEqual([]);
});
