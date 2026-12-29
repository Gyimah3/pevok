import { randomUUID } from "node:crypto";
import { readFile } from "node:fs/promises";
import { expect, test, type Page, type TestInfo } from "@playwright/test";
import {
  begin,
  codeFor,
  employer,
  invite,
  noSidewaysScroll,
  PASSWORD,
  reply,
  signUp,
} from "./helpers";

const LOGO = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAABgAAAAMCAIAAAD3UuoiAAAAF0lEQVR4nGM4YRNFFcQwatCoQaMG4UMAVSqJ0IZfNu0AAAAASUVORK5CYII=",
  "base64",
);
const unique = (word: string) => `${word} ${randomUUID().slice(0, 8)}`;

async function prepare(page: Page, title: string) {
  await page.getByRole("button", { name: "New Interview" }).first().click();
  await page.getByLabel("Job title").fill(title);
  await page.getByLabel("Company").fill("Acme");
  for (const [text, aim] of [
    ["What did you build?", "Who used it"],
    ["What went wrong?", "How they found the cause"],
  ]) {
    await page.getByRole("button", { name: "Add Question" }).click();
    await page.getByLabel("Question", { exact: true }).fill(text!);
    await page.getByLabel("Point 1", { exact: true }).fill(aim!);
  }
  await expect(page.getByText("Saved automatically")).toBeVisible();
}

async function inviteSomeone(page: Page, name: string): Promise<string> {
  await page.getByRole("button", { name: "Invite Candidate" }).click();
  await page.getByLabel("Name").fill(name);
  await page.getByLabel("Email").fill(`${randomUUID()}@example.com`);
  await page.getByRole("button", { name: "Make Link" }).click();
  const link = await page.getByLabel("Private link").inputValue();
  await page.getByRole("button", { name: "Close", exact: true }).click();
  return "/interview#" + link.split("#")[1];
}

test("the time bar in the editor is one bar, split by question", async ({ page }) => {
  await employer(page);
  await page.getByRole("button", { name: "New Interview" }).first().click();
  for (const text of ["What was slow?", "Who helped you?"]) {
    await page.getByRole("button", { name: "Add Question" }).click();
    await page.getByLabel("Question", { exact: true }).fill(text);
  }
  const bar = await page.evaluate(() => {
    const parts = [...document.querySelectorAll(".time > *")];
    const boxes = parts.map((part) => part.getBoundingClientRect());
    return {
      tops: new Set(boxes.map((b) => b.top)).size,
      heights: new Set(boxes.map((b) => b.height)).size,
      widest: Math.max(...boxes.slice(1).map((b, n) => b.left - boxes[n]!.right)),
    };
  });
  expect(bar.tops).toBe(1);
  expect(bar.heights).toBe(1);
  expect(bar.widest).toBeLessThan(6);
});

test("from the first question to the decision", async ({ page, browser }, info) => {
  test.setTimeout(60_000);
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  const shot = (name: string) => page.screenshot({ path: info.outputPath(`${name}.png`) });
  const [title, name] = [unique("Engineer"), unique("Sam")];
  await employer(page);
  await prepare(page, title);
  await shot("h1-builder");
  await noSidewaysScroll(page);
  const link = await inviteSomeone(page, name);

  const sam = await (await browser.newContext()).newPage();
  await sam.goto(link);
  await sam.getByText("I agree to be interviewed").click();
  await sam.getByRole("button", { name: "Continue" }).click();
  await signUp(sam);
  await sam.getByRole("button", { name: "Start" }).click();
  await reply(sam, "A booking tool <b>for clinics</b>");
  await expect(sam.getByRole("heading", { name: "What went wrong?" })).toBeVisible();
  await sam.getByRole("button", { name: "Skip Question" }).click();
  await sam.getByRole("button", { name: "Skip It" }).click();
  await expect(sam.getByRole("heading", { name: "Answers submitted" })).toBeVisible();

  await page.getByRole("link", { name: /^Candidates/ }).click();
  await page.getByRole("button", { name: /To Review/ }).click();
  await expect(page.getByRole("link", { name: new RegExp(name) })).toBeVisible();
  await shot("h2-candidates");
  await noSidewaysScroll(page);
  await page.getByRole("link", { name: new RegExp(name) }).click();
  await expect(page.getByRole("heading", { name: "Pevok could not check" })).toBeVisible();
  await page.getByRole("button", { name: "Open All" }).click();
  await expect(page.getByText("A booking tool <b>for clinics</b>")).toBeVisible();
  await expect(page.getByText("The candidate skipped this question.")).toBeVisible();
  await shot("h3-answers");
  await noSidewaysScroll(page);
  await page.getByRole("button", { name: "Move Forward" }).click();
  await page.getByLabel("Message").fill("Come and meet us on Tuesday.");
  await shot("h4-decide");
  await page.getByRole("button", { name: "Save Decision" }).click();
  await expect(page.getByText("Moved forward", { exact: true })).toBeVisible();
  await expect(page.getByText("Come and meet us on Tuesday.")).toBeVisible();

  await sam.reload();
  await expect(sam.getByRole("heading", { name: "Acme would like to move forward" })).toBeVisible();
  await expect(sam.getByText("Come and meet us on Tuesday.")).toBeVisible();
  await sam.screenshot({ path: info.outputPath("h5-decision.png") });
  await sam.context().clearCookies();
  await sam.reload();
  await expect(sam.getByRole("heading", { name: "Sign in to continue" })).toBeVisible();
  await expect(sam.getByText("Come and meet us")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("the employer chooses what results show first", async ({ page }) => {
  await employer(page);
  await prepare(page, unique("Engineer"));
  const card = page.locator("section.card").filter({
    has: page.getByRole("heading", { name: "Shown first in results" }),
  });
  await expect(card.locator("li")).toHaveText(["Who used it", "How they found the cause"]);
  await card.getByRole("button", { name: "Change" }).click();
  await page.getByRole("checkbox", { name: "Who used it" }).uncheck();
  await expect(page.getByText("1 of 5 chosen")).toBeVisible();
  await page.getByRole("dialog").getByRole("button", { name: "Save", exact: true }).click();
  await expect(card.locator("li")).toHaveText(["How they found the cause"]);
  // It keeps its place while its words change, also after a reload.
  await page.getByLabel("Point 1", { exact: true }).fill("How they found the real cause");
  await expect(card.locator("li")).toHaveText(["How they found the real cause"]);
  await expect(page.getByText("Saved automatically")).toBeVisible();
  await page.reload();
  await expect(card.locator("li")).toHaveText(["How they found the real cause"]);
});

/** Picks something from the three dots of a page or a row. */
async function more(page: Page, of: string, item: string) {
  await page.getByRole("button", { name: `More for ${of}`, exact: true }).click();
  await page.getByRole("menuitem", { name: item, exact: true }).click();
}

/** Goes to a part of Company Settings: a list on a wide screen, one drop-down on a phone. */
async function companyPart(page: Page, name: string) {
  const parts = page.getByRole("combobox", { name: "Company Settings" });
  const list = page.getByRole("navigation", { name: "Company Settings" });
  await expect(parts.or(list)).toBeVisible();
  if (await parts.isVisible()) await parts.selectOption(name);
  else await list.getByRole("link", { name, exact: true }).click();
}

test("a draft survives a reload, a move and a lost connection", async ({ page, context }) => {
  await employer(page);
  const title = unique("Designer");
  await prepare(page, title);
  await more(page, "question 2", "Move Up");
  await context.setOffline(true);
  await page.getByLabel("Job title").fill(`${title} two`);
  await expect(page.getByText("Not saved. Trying again…")).toBeVisible();
  await context.setOffline(false);
  await expect(page.getByText("Saved automatically")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Job title")).toHaveValue(`${title} two`);
  await expect(page.getByRole("region", { name: "Question 1" })).toContainText("What went wrong?");
  await more(page, `${title} two`, "Delete Draft");
  await page.getByRole("dialog").getByRole("button", { name: "Delete Draft" }).click();
  await expect(page.getByRole("heading", { name: "Interviews" })).toBeVisible();
  await expect(page.getByText(`${title} two`)).toHaveCount(0);
});

test("what to press next stays in sight on a long interview", async ({ page }, info) => {
  await employer(page);
  await page.getByRole("button", { name: "New Interview" }).first().click();
  await page.getByLabel("Job title").fill("Backend Engineer");
  const next = [
    page.getByText("Saved automatically"),
    page.getByRole("button", { name: "Save and Close" }),
    page.getByRole("button", { name: "Invite Candidate" }),
  ];
  for (const one of next) await expect(one).toBeInViewport({ ratio: 1 });
  await page.screenshot({ path: info.outputPath("next-top.png") });
  await page.evaluate(() => scrollTo(0, document.body.scrollHeight));
  await expect.poll(() => page.evaluate(() => scrollY)).toBeGreaterThan(200);
  for (const one of next) await expect(one).toBeInViewport({ ratio: 1 });
  // And they must not lie over the last thing on the page.
  const last = (await page.locator(".page").locator("button, p, li").last().boundingBox())!;
  const bar = (await next[2]!.boundingBox())!;
  expect(last.y + last.height <= bar.y || last.y >= bar.y + bar.height).toBe(true);
  await page.screenshot({ path: info.outputPath("next-end.png") });
  await noSidewaysScroll(page);
  await next[2]!.click();
  await expect(page.getByRole("dialog")).toBeVisible();
});

test("two tabs cannot overwrite each other", async ({ page, context }) => {
  await employer(page);
  await prepare(page, unique("Writer"));
  const other = await context.newPage();
  await other.goto(page.url());
  await other.getByLabel("Company").fill("Other");
  await expect(other.getByText("Saved automatically")).toBeVisible();
  await page.getByLabel("Company").fill("Mine");
  await expect(page.getByText("Someone else changed this")).toBeVisible();
});

test("an unfinished interview says what is missing", async ({ page }, info) => {
  await employer(page);
  await page.getByRole("button", { name: "New Interview" }).first().click();
  await page.getByLabel("Company").fill("");
  await page.getByRole("button", { name: "Add Question" }).click();
  await page.getByRole("button", { name: "Invite Candidate" }).click();
  const missing = page.getByRole("dialog");
  await expect(missing.getByText("Write the job title.")).toBeVisible();
  await expect(missing.getByText("Question 1 needs a question")).toBeVisible();
  await page.screenshot({ path: info.outputPath("h6-missing.png") });
});

test("requests for a person and a new link", async ({ page, browser }, info) => {
  await employer(page);
  await prepare(page, unique("Tester"));
  const name = unique("Lee");
  const old = await inviteSomeone(page, name);
  const lee = await (await browser.newContext()).newPage();
  await lee.goto(old);
  await lee.getByRole("button", { name: "Ask for a Person Instead" }).click();
  await expect(lee.getByText("can see your request")).toBeVisible();

  await page.getByRole("button", { name: "Candidates", exact: true }).click();
  await page.getByRole("link", { name: new RegExp(name) }).click();
  await more(page, name, "End Link");
  await expect(page.locator(".toast")).toContainText("Link ended");
  await page.getByRole("button", { name: `More for ${name}` }).click();
  await expect(page.getByRole("menuitem", { name: "Make New Link" })).toBeVisible();
  await expect(page.getByRole("menuitem", { name: "End Link" })).toHaveCount(0);
  await page.keyboard.press("Escape");
  await lee.reload();
  await lee.getByRole("button", { name: "Ask for a New Link" }).click();
  await expect(lee.getByText("They will send you a new one")).toBeVisible();

  await page
    .getByRole("link", { name: /Candidates/ })
    .first()
    .click();
  await expect(page.getByText(`${name} asked for a new link`)).toBeVisible();
  await page.screenshot({ path: info.outputPath("h7-requests.png") });
  await noSidewaysScroll(page);
  const mine = (words: string) => page.locator(".ask", { hasText: `${name} asked for a ${words}` });
  await mine("person").getByRole("button").click();
  await expect(mine("person")).toHaveCount(0);
  await mine("new link").getByRole("button").click();
  await page.getByRole("dialog").getByRole("button", { name: "Make New Link" }).click();
  const link = await page.getByLabel("Private link").inputValue();
  await page.getByRole("button", { name: "Close", exact: true }).click();
  await expect(mine("new link")).toHaveCount(0);
  await lee.goto("/interview#" + link.split("#")[1]);
  await expect(lee.getByRole("heading", { name: /A person decides/ })).toBeVisible();
});

test("signing in again keeps unsaved words", async ({ page, context }, info) => {
  const { email, key } = await employer(page);
  await prepare(page, unique("Cook"));
  await context.clearCookies();
  await page.getByLabel("Job title").fill("Written while signed out");
  await expect(page.getByRole("heading", { name: "Sign in to continue" })).toBeVisible();
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("6-digit code").fill(codeFor(key, 1));
  await page.getByRole("button", { name: "Sign In" }).click();
  await expect(page.getByLabel("Job title")).toHaveValue("Written while signed out");
  // It tries again 3 seconds after a failed save, so the usual 5 leave too little for the request.
  await expect(page.getByText("Saved automatically")).toBeVisible({ timeout: 10_000 });
  await page.getByRole("button", { name: "Your account" }).click();
  await page.getByRole("button", { name: "Sign Out" }).click();
  await expect(page.getByLabel("Email")).toBeEditable();
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("not the password");
  await page.getByRole("button", { name: "Sign In" }).click();
  await expect(page.getByRole("alert")).toContainText("wrong");
  await page.screenshot({ path: info.outputPath("h8-sign-in.png") });
});

test("take a copy, keep the answers, and read the change log", async ({ page, browser }, info) => {
  const { email } = await employer(page);
  const title = unique("Baker");
  await prepare(page, title);
  const [ada, bo] = [unique("Ada"), unique("Bo")];
  const adaLink = await inviteSomeone(page, ada);
  await inviteSomeone(page, bo);

  const other = await (await browser.newContext()).newPage();
  await begin(other, adaLink);
  await reply(other, "My private words");
  await other.getByRole("button", { name: "End", exact: true }).click();
  await other.getByRole("button", { name: "End Interview" }).click();
  const saving = other.waitForEvent("download");
  await other.getByRole("button", { name: "Download My Answers" }).click();
  expect(await readFile(await (await saving).path(), "utf8")).toContain("My private words");
  await expect(other.getByRole("button", { name: /Delete/ })).toHaveCount(0);
  await expect(other.getByText("To have your answers deleted, ask")).toBeVisible();
  await other.screenshot({ path: info.outputPath("p1-submitted.png") });

  await page.getByRole("button", { name: "Candidates", exact: true }).click();
  await expect(page.getByRole("link", { name: new RegExp(ada) })).toBeVisible();
  await page.getByRole("link", { name: new RegExp(bo) }).click();
  const copying = page.waitForEvent("download");
  await more(page, bo, "Download Copy");
  expect((await copying).suggestedFilename()).toBe(`${bo}.json`);
  await page.screenshot({ path: info.outputPath("p2-candidate.png") });
  await noSidewaysScroll(page);
  await page.getByRole("link", { name: "Changes" }).click();
  await expect(page.getByRole("link", { name: bo }).first()).toBeVisible();
  await page.screenshot({ path: info.outputPath("p3-log.png") });
  await noSidewaysScroll(page);
  await page.getByRole("link", { name: bo }).first().click();
  await more(page, bo, "Delete Candidate");
  await page.getByRole("button", { name: "Delete for Good" }).click();
  await expect(page.getByRole("heading", { name: "Candidates" })).toBeVisible();
  await page.getByRole("link", { name: "Changes" }).click();
  await expect(
    page.getByRole("row", { name: new RegExp(`Deleted a candidate.*${email}`) }).first(),
  ).toBeVisible();
  await expect(page.getByText(bo)).toHaveCount(0);
});

test("every action says what came of it", async ({ page }) => {
  await employer(page);
  await prepare(page, unique("Baker"));
  const message = page.locator(".toast");
  await page
    .getByRole("button", { name: /^Add: / })
    .first()
    .click();
  await expect(message).toContainText("Question added");
  await page.getByRole("button", { name: "Invite Candidate" }).click();
  await page.getByLabel("Name").fill("Ama");
  await page.getByLabel("Email").fill(`${randomUUID()}@example.com`);
  await page.getByRole("button", { name: "Make Link" }).click();
  await expect(message).toContainText("Ama is invited");
  await page.getByRole("button", { name: "Close", exact: true }).click();

  // While the server is slow the button says so and cannot be pressed twice.
  await page.goto("/hire/settings/profile");
  await page.route("**/account/name", async (route) => {
    await new Promise((done) => setTimeout(done, 400));
    await route.continue();
  });
  await page.getByLabel("Your name").fill("Esi");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("button", { name: "Saving" })).toBeDisabled();
  await expect(message).toContainText("Your name saved");

  await page.route("**/account/name", (route) => route.abort());
  await page.getByLabel("Your name").fill("Efua");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("alert").filter({ hasText: /connection/i })).toBeVisible();
});

test("finds an interview, and copies it into a new one", async ({ page }, info) => {
  await employer(page);
  const title = unique("Librarian");
  await prepare(page, title);
  await page.getByRole("link", { name: "Interviews", exact: true }).first().click();
  await page.getByLabel("Search interviews").fill(title.toLowerCase());
  await expect(page.getByRole("link", { name: new RegExp(title) })).toHaveCount(1);
  await page.getByRole("button", { name: "List", exact: true }).click();
  await expect(page.getByRole("row", { name: new RegExp(title) })).toBeVisible();
  await page.screenshot({ path: info.outputPath("h7-list.png") });
  await noSidewaysScroll(page);
  await page.getByLabel("Status").selectOption("open");
  await expect(page.getByText("No interviews match")).toBeVisible();
  await page.getByRole("button", { name: "Clear Search and Filters" }).click();

  await page.getByRole("button", { name: "New Interview" }).first().click();
  await page.getByRole("button", { name: "Copy One" }).click();
  await page.getByRole("button", { name: "Copy", exact: true }).first().click();
  await expect(page.getByRole("region", { name: "Question 1" })).toBeVisible();
  await expect(page.getByText("Saved automatically")).toBeVisible();
});

test("settings open from the person's name, and are kept", async ({ page }, info) => {
  await employer(page);
  await page.getByRole("button", { name: "Your account" }).click();
  await page.getByRole("link", { name: "Account Settings" }).click();
  await expect(page.getByRole("heading", { name: "Account Settings" })).toBeVisible();
  await page.getByRole("button", { name: "Dark", exact: true }).click();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.screenshot({ path: info.outputPath("h8-settings-dark.png") });
  await noSidewaysScroll(page);
  await page.getByRole("link", { name: /^Company/ }).click();
  for (const part of ["AI", "New Interviews", "Candidate Data", "Name and Logo"]) {
    await companyPart(page, part);
    await expect(page.getByRole("heading", { name: part, exact: true, level: 1 })).toBeVisible();
    await noSidewaysScroll(page);
  }
});

/** Both looks of a page, light and dark. */
async function pictures(page: Page, info: TestInfo, name: string) {
  for (const colorScheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme });
    // Buttons fade from one look to the other.
    await page.evaluate(() => Promise.allSettled(document.getAnimations().map((a) => a.finished)));
    await page.screenshot({ path: info.outputPath(`${name}-${colorScheme}.png`), fullPage: true });
  }
  await page.emulateMedia({ colorScheme: "light" });
}

/** Settings belong to the whole company, so saving them for real would change other tests. */
async function pretendSettings(page: Page, now: Record<string, unknown> = {}, ready = ["openai"]) {
  const headers = { "X-Pevok": "1" };
  const real = await (await page.request.get("/api/employer/settings", { headers })).json();
  const providers = real.providers.map((p: { id: string }) => ({
    ...p,
    ready: ready.includes(p.id),
  }));
  const used = { requests: 312, tokens: 284500 };
  await page.route("**/api/employer/settings", (route) => {
    if (route.request().method() === "PUT") Object.assign(now, route.request().postDataJSON());
    return route.fulfill({ json: { ...real, used, ...now, providers } });
  });
  return now;
}

test("chooses an AI, tests it, adds a backup and sets a limit", async ({ page }, info) => {
  await employer(page);
  const now = await pretendSettings(page, {}, ["openai", "ollama"]);
  await page.route("**/settings/ai-test", (route) => {
    const works = route.request().postDataJSON().model !== "openai:typo";
    return route.fulfill({
      json: { ok: works, trouble: works ? null : "model", seconds: 1.2 },
    });
  });
  const button = (name: string) => page.getByRole("button", { name, exact: true });
  const toast = page.locator(".toast");
  await page.goto("/hire/settings/ai");
  await button("Choose Main AI").click();
  await expect(page.getByLabel("Provider")).toBeFocused();
  await button("Cancel").click();
  await expect(button("Choose Main AI")).toBeFocused();
  await button("Choose Main AI").click();
  await page.getByLabel("Provider").selectOption("openai");
  await page.getByLabel("Model name").fill("some model");
  await expect(page.getByText("A model name has no spaces")).toBeVisible();
  await expect(page.getByLabel("Model name")).toHaveAccessibleDescription(/no spaces/);
  const boxOf = async (label: string) => (await page.getByLabel(label).boundingBox())!;
  const [nameBox, words] = [
    await boxOf("Model name"),
    (await page.getByText("A model name has no spaces").boundingBox())!,
  ];
  expect(words.x).toBe(nameBox.x);
  expect(words.y - nameBox.y - nameBox.height).toBeGreaterThanOrEqual(0);
  await pictures(page, info, "ai-space");
  await page.getByLabel("Model name").fill("typo");
  await expect(page.getByText("A model name has no spaces")).toHaveCount(0);
  await button("Test Main AI").click();
  await expect(toast).toContainText("Main AI, typo: The provider does not know this model");
  await expect(button("Test Main AI")).toBeFocused();
  await page.getByLabel("Model name").fill("some-model");
  await button("Test Main AI").click();
  await expect(toast).toContainText(
    "Main AI, some-model: It works. It wrote a follow-up in 1.2 seconds",
  );
  await pictures(page, info, "ai-choose");
  await button("Save").click();
  await expect(page.getByText("OpenAI: some-model")).toBeVisible();
  await expect(button("Change Main AI")).toBeFocused();

  await button("Choose Backup").click();
  await page.getByLabel("Provider").selectOption("ollama");
  await page.getByLabel("Model name").fill("local-model");
  await button("Save").click();
  await expect(page.getByText("local-model")).toBeVisible();
  await expect(button("Change Backup")).toBeFocused();
  await button("Change Backup").click();
  await button("Remove").click();
  await expect(button("Choose Backup")).toBeFocused();
  await button("Choose Backup").click();
  await page.getByLabel("Provider").selectOption("ollama");
  await page.getByLabel("Model name").fill("local-model");
  await button("Save").click();

  await button("Set Limit").click();
  await expect(page.getByLabel("Most tokens a month")).toBeFocused();
  await page.getByLabel("Most tokens a month").fill("200000");
  await pictures(page, info, "ai-limit");
  await button("Save").click();
  await expect(page.getByText("Over your limit of 200,000")).toBeVisible();
  await expect(button("Change Limit")).toBeFocused();
  await noSidewaysScroll(page);
  await pictures(page, info, "ai-chosen");
  expect(now).toEqual({
    model: "openai:some-model",
    backup: "ollama:local-model",
    month_tokens: 200000,
  });
  await page.getByText("Connect another provider").click();
  await expect(page.getByText("uv run pevok connect", { exact: true })).toBeVisible();
  await noSidewaysScroll(page);
  await pictures(page, info, "ai-more");
  await button("Change Main AI").click();
  await pictures(page, info, "ai-change");
  await button("Turn Off").click();
  await button("Turn Off Both").click();
  await expect(page.getByText("None. Candidates get only your questions")).toBeVisible();
  await expect(page.getByText("local-model")).toHaveCount(0);
  await expect(button("Choose Main AI")).toBeFocused();
  // Or the backup would come back, unasked, with the next main AI.
  expect(now).toMatchObject({ model: null, backup: null });
});

test("a new interview knows at once that an AI was chosen or turned off", async ({ page }) => {
  await employer(page);
  await pretendSettings(page, {}, ["ollama"]);
  const button = (name: string) => page.getByRole("button", { name, exact: true });
  const settings = async () => {
    await page.getByRole("link", { name: /^Company/ }).click();
    await companyPart(page, "AI");
  };
  // No page load in between: that would hide an old answer.
  await settings();
  await button("Choose Main AI").click();
  await page.getByLabel("Model name").fill("local-model");
  await button("Save").click();
  await expect(button("Change Main AI")).toBeVisible();
  await button("New Interview").first().click();
  await expect(page.getByLabel("Follow-ups")).toBeVisible();
  await expect(page.getByText("No AI is set up")).toHaveCount(0);

  await settings();
  await button("Change Main AI").click();
  await button("Turn Off").click();
  await expect(button("Choose Main AI")).toBeVisible();
  await button("New Interview").first().click();
  await expect(page.getByText("No AI is set up")).toBeVisible();
});

test("says what a new AI means for people who already agreed", async ({ page }) => {
  await employer(page);
  await pretendSettings(page, { model: "ollama:small", backup: "openai:spare" }, [
    "openai",
    "ollama",
  ]);
  const note = page.getByText(
    "People who already agreed get follow-ups only from companies they agreed to.",
  );
  await page.goto("/hire/settings/ai");
  await page.getByRole("button", { name: "Change Main AI" }).click();
  await expect(note).toHaveCount(0);
  await page.getByLabel("Model name").fill("large");
  await expect(note).toHaveCount(0);
  // Ollama passes these on to its own company.
  await page.getByLabel("Model name").fill("large:120b-cloud");
  await expect(note).toBeVisible();
  await page.getByLabel("Model name").fill("small");
  await expect(note).toHaveCount(0);
  await page.getByLabel("Provider").selectOption("openai");
  await expect(note).toBeVisible();
});

test("candidates are told about both AIs before they agree", async ({ page }) => {
  await page.route("**/api/candidate", async (route) => {
    const response = await route.fetch();
    const ai = ["openai", "google_genai"];
    await route.fulfill({ response, json: { ...(await response.json()), ai } });
  });
  await page.goto(invite(60));
  await expect(
    page.getByText(
      "I agree to be interviewed by an AI. My answers may be sent to OpenAI and Google.",
    ),
  ).toBeVisible();
});

test("a slow test of an AI never speaks for another one", async ({ page }) => {
  await employer(page);
  await pretendSettings(page, { model: "openai:saved", backup: "openai:spare" });
  const waiting = new Map<string, () => Promise<void>>();
  await page.route("**/settings/ai-test", (route) => {
    const json = { ok: false, trouble: "busy", seconds: 1 };
    waiting.set(route.request().postDataJSON().model, () => route.fulfill({ json }));
  });
  const answer = async (model: string) => {
    await expect.poll(() => waiting.has(model)).toBe(true);
    const done = page.waitForResponse("**/settings/ai-test");
    await waiting.get(model)!();
    await (await done).finished();
    waiting.delete(model);
  };
  const button = (name: string) => page.getByRole("button", { name, exact: true });
  const toast = page.locator(".toast");
  await page.goto("/hire/settings/ai");
  await button("Test Main AI").click();
  await expect(button("Testing Main AI")).toBeFocused();
  await expect(page.getByRole("status").filter({ hasText: "Testing Main AI" })).toBeAttached();
  // It is still going on inside the form, and after closing it.
  await button("Change Main AI").click();
  await expect(button("Testing Main AI")).toBeVisible();
  await page.getByLabel("Model name").fill("other");
  await button("Test Main AI").click();
  await answer("openai:saved");
  await expect(button("Testing Main AI")).toBeVisible();
  await expect(toast).toBeHidden();
  await button("Cancel").click();
  await expect(button("Test Main AI")).toBeVisible();
  await answer("openai:other");
  // Opening the other form closes this one, so its unsaved test is dropped too.
  await button("Change Main AI").click();
  await page.getByLabel("Model name").fill("dropped");
  await button("Test Main AI").click();
  await button("Change Backup").click();
  await expect(page.getByLabel("Provider")).toBeFocused();
  await expect(button("Test Main AI")).toBeVisible();
  await answer("openai:dropped");
  await expect(button("Test Main AI")).toBeVisible();
  await expect(toast).toBeHidden();
  await button("Cancel").click();
  // Both tests may run at once, and each says which one it is.
  await button("Test Main AI").click();
  await button("Test Backup").click();
  await answer("openai:spare");
  await expect(toast).toContainText("Backup, spare: The provider is busy");
  await expect(button("Testing Main AI")).toBeVisible();
  await answer("openai:saved");
  await expect(toast).toContainText("Main AI, saved: The provider is busy");
  // One that was running when its model was saved goes on.
  await button("Change Main AI").click();
  await page.getByLabel("Model name").fill("next");
  await button("Test Main AI").click();
  await button("Save").click();
  await expect(button("Change Main AI")).toBeVisible();
  await expect(button("Testing Main AI")).toBeVisible();
  await answer("openai:next");
  await expect(toast).toContainText("Main AI, next: The provider is busy");
});

test("a colleague's newer AI limit is not overwritten unseen", async ({ page }) => {
  await employer(page);
  const now = await pretendSettings(page, { month_tokens: 500000 });
  const button = (name: string) => page.getByRole("button", { name, exact: true });
  const reload = async (month_tokens: number) => {
    now.month_tokens = month_tokens;
    await page.evaluate(() => dispatchEvent(new Event("focus")));
    await expect(page.getByText(`at ${month_tokens.toLocaleString("en")}`)).toBeVisible();
  };
  const field = page.getByLabel("Most tokens a month");
  await page.goto("/hire/settings/ai");
  await button("Change Limit").click();
  // Nothing typed yet, so the field simply follows.
  await reload(600000);
  await expect(field).toHaveValue("600000");
  await field.fill("700000");
  await reload(900000);
  await button("Save").click();
  await expect(page.getByText("Someone changed the limit to 900,000 meanwhile")).toBeVisible();
  expect(now.month_tokens).toBe(900000);
  await button("Save").click();
  await expect(page.getByText("Stops at 700,000")).toBeVisible();
});

test("an untouched AI form follows a colleague's newer choice", async ({ page }) => {
  await employer(page);
  const now = await pretendSettings(page, { model: "openai:first" });
  await page.goto("/hire/settings/ai");
  await page.getByRole("button", { name: "Change Main AI" }).click();
  const field = page.getByLabel("Model name");
  const reload = async (model: string) => {
    now.model = `openai:${model}`;
    await page.evaluate(() => dispatchEvent(new Event("focus")));
    await expect(page.getByText(`OpenAI: ${model}`)).toBeVisible();
  };
  await reload("second");
  await expect(field).toHaveValue("second");
  await field.fill("mine");
  await reload("third");
  await expect(field).toHaveValue("mine");
});

test("without a ready AI provider, the page says what to do", async ({ page }, info) => {
  await employer(page);
  const now = await pretendSettings(page, {}, []);
  const button = (name: string) => page.getByRole("button", { name, exact: true });
  await page.goto("/hire/settings/ai");
  await expect(page.getByText("No provider is ready", { exact: true })).toBeVisible();
  await expect(button("Choose Main AI")).toHaveCount(0);
  await expect(page.getByText("Connect a provider", { exact: true })).toBeVisible();
  await expect(page.getByText("uv run pevok connect", { exact: true })).toBeVisible();
  await expect(page.getByText("./install/connect.sh", { exact: true })).toBeVisible();
  await noSidewaysScroll(page);
  await pictures(page, info, "ai-none-ready");
  Object.assign(now, { model: "openai:gone", backup: "openai:spare" });
  await page.reload();
  await expect(page.getByText("OpenAI: gone. No provider is ready")).toBeVisible();
  await expect(button("Remove")).toBeVisible();
  await pictures(page, info, "ai-none-ready-chosen");
  await button("Turn Off").click();
  await button("Turn Off Both").click();
  await expect(page.locator(".toast")).toContainText("No AI now");
  await expect(button("Turn Off")).toHaveCount(0);
  expect(now).toMatchObject({ model: null, backup: null });
});

test("long AI names stay inside a phone", async ({ page, context }, info) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await employer(page);
  const long = "x".repeat(150);
  await pretendSettings(page, { model: `openai:${long}`, backup: `openai:b${long.slice(1)}` });
  await page.route("**/settings/ai-test", (route) =>
    route.fulfill({ json: { ok: true, trouble: null, seconds: 1 } }),
  );
  await page.goto("/hire/settings/ai");
  await page.getByRole("button", { name: "Test Main AI" }).click();
  const toast = page.locator(".toast");
  await expect(toast).toContainText(/in 1 second$/);
  expect(await toast.evaluate((box) => box.scrollWidth <= box.clientWidth)).toBe(true);
  await noSidewaysScroll(page);
  await pictures(page, info, "ai-long");
  await page.getByRole("button", { name: "Change Main AI" }).click();
  await noSidewaysScroll(page);

  const candidate = await context.newPage();
  await candidate.setViewportSize({ width: 360, height: 740 });
  await candidate.route("**/api/candidate", async (route) => {
    const response = await route.fetch();
    const ai = [`own:${"long".repeat(15)}.${"name".repeat(15)}.example.com`];
    await route.fulfill({ response, json: { ...(await response.json()), ai } });
  });
  await candidate.goto(invite(60));
  await expect(candidate.getByText("an AI server at long")).toBeVisible();
  await noSidewaysScroll(candidate);
  await candidate.screenshot({ path: info.outputPath("ai-consent-long.png"), fullPage: true });
});

test("changes the password and signs in with the new one", async ({ page }) => {
  const { email, key } = await employer(page);
  await page.goto("/hire/settings/security");
  await page.getByRole("button", { name: "Change Password" }).click();
  const next = "another long test phrase 7";
  await page.getByLabel("Current password").fill(PASSWORD);
  await page.getByLabel("New password").fill(next);
  await page.getByLabel("6-digit code").fill(codeFor(key, 1));
  await page.getByRole("dialog").getByRole("button", { name: "Change Password" }).click();
  await expect(page.locator(".toast")).toContainText("Password changed");
  await page.getByRole("button", { name: "Your account" }).click();
  await page.getByRole("button", { name: "Sign Out" }).click();
  await expect(page.getByLabel("Email")).toBeVisible();
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("6-digit code").fill("000000");
  await page.getByRole("button", { name: "Sign In" }).click();
  await expect(page.getByRole("alert").filter({ hasText: /./ })).toBeVisible();
});

test("the first employer names the company, and candidates see its logo", async ({
  page,
  browser,
}, info) => {
  // There is one company, so two copies of this test would overwrite each other's.
  test.skip(info.project.name === "phone", "Both sizes are checked in the desktop run");
  test.setTimeout(60_000);
  const company = unique("Northwind");
  await employer(page, false);
  // An earlier run may have named it already.
  const forget = { headers: { "X-Pevok": "1" }, data: { company: "" } };
  await expect(page.getByRole("heading", { name: /Make it yours|Dashboard/ })).toBeVisible();
  expect((await page.request.put("/api/employer/settings", forget)).ok()).toBe(true);
  await page.goto("/hire");
  await expect(page.getByRole("heading", { name: "Make it yours" })).toBeVisible();
  await page.getByLabel("Your name").fill("Maya Okoro");
  await page.getByLabel("Company name").fill(company);
  const file = page.getByLabel("Logo file");
  await file.setInputFiles({ name: "a.png", mimeType: "image/png", buffer: Buffer.from("no") });
  await expect(page.getByText("We cannot use that file")).toBeVisible();
  await file.setInputFiles({ name: "a.png", mimeType: "image/png", buffer: LOGO });
  await expect(page.locator(".toast")).toContainText("Logo saved");
  for (const width of [390, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    await noSidewaysScroll(page);
    await page.screenshot({ path: info.outputPath(`h9-company-${width}.png`), fullPage: true });
  }
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await expect(page.getByText("Maya Okoro")).toBeAttached();

  await page.getByRole("button", { name: "New Interview" }).first().click();
  await expect(page.getByLabel("Company")).toHaveValue(company);
  await page.getByLabel("Job title").fill("Engineer");
  await page
    .getByRole("button", { name: /^Add: / })
    .first()
    .click();
  await expect(
    page.getByText("Everything a candidate needs is here. Press Invite Candidate."),
  ).toBeVisible();
  const link = await inviteSomeone(page, "Sam");
  await page.getByRole("button", { name: "Save and Close" }).click();
  await expect(page.getByRole("heading", { name: "Interviews", exact: true })).toBeVisible();
  await expect(page.locator(".toast")).toContainText("Saved");

  const sam = await (await browser.newContext()).newPage();
  const seen = async () => {
    const logo = sam.locator("img.badge").first();
    await expect(logo).toBeVisible();
    // It takes its room before the picture arrives.
    await expect.poll(() => logo.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(24);
  };
  await sam.goto(link);
  await seen();
  await expect(sam.locator("header")).toContainText(company);
  await sam.screenshot({ path: info.outputPath("h9-candidate.png") });
  await begin(sam, link);
  await expect(sam.locator("header")).toContainText("Engineer");
  await sam.screenshot({ path: info.outputPath("h9-room.png") });
});

test("Add Model tests a local choice before saving and asks about Backup", async ({
  page,
}, info) => {
  await employer(page);
  const now = await pretendSettings(page, { model: null, backup: null }, ["ollama"]);
  await page.route("**/settings/models/ollama", (route) =>
    route.fulfill({ json: { models: ["small", "large"], state: "ready" } }),
  );
  await page.route("**/settings/ai-test", (route) =>
    route.fulfill({ json: { ok: true, seconds: 5.5, warm_seconds: 1.2, speed: "fast" } }),
  );
  await page.goto("/hire/company/ai");
  const button = (name: string) => page.getByRole("button", { name, exact: true });
  for (const model of ["small", "large"]) {
    await button("Add Model").click();
    await expect(page.getByText("Which AI should Pevok use?")).toBeVisible();
    await pictures(page, info, "add-providers");
    await page.getByRole("button", { name: /^Ollama/ }).click();
    await page.getByRole("combobox", { name: "Choose a model" }).selectOption(model);
    await button("Test Model").click();
    await expect(page.getByText(/Fast enough/)).toBeVisible();
    await pictures(page, info, "add-save");
    await button("Save").click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
  }
  expect(now).toMatchObject({ model: "ollama:small", backup: "ollama:large" });
  await button("Change Main AI").click();
  await button("Turn Off").click();
  await button("Make Backup Main").click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(now).toMatchObject({ model: "ollama:large", backup: null });
});

test("Add Model keeps keys out of the next screen and stops on a failed test", async ({ page }) => {
  await employer(page);
  await pretendSettings(page, { model: null, backup: null }, []);
  await page.route("**/settings/ai-key", (route) => {
    expect(route.request().postDataJSON()).toEqual({
      provider: "openai",
      key: "fake-test-key",
      code: "123456",
    });
    return route.fulfill({ json: {} });
  });
  await page.route("**/settings/models/openai", (route) =>
    route.fulfill({ json: { models: [], error: "unreachable" } }),
  );
  await page.route("**/settings/ai-test", (route) =>
    route.fulfill({ json: { ok: false, trouble: "model" } }),
  );
  await page.goto("/hire/company/ai");
  await page.getByRole("button", { name: "Add Model" }).click();
  await page.getByRole("button", { name: /^OpenAI/ }).click();
  await page.getByLabel("API key").fill("fake-test-key");
  await page.getByLabel("Authenticator code").fill("123456");
  await page.getByRole("button", { name: "Check and Save Key" }).click();
  await page.getByLabel("Model name").fill("typo");
  await expect(page.locator("input[type=password]")).toHaveCount(0);
  await page.getByRole("button", { name: "Test Model" }).click();
  await expect(page.getByText(/does not know this model/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Save", exact: true })).toHaveCount(0);
});

test("removing Main clears the hidden Backup draft", async ({ page }) => {
  await employer(page);
  await pretendSettings(page, { model: "openai:main", backup: "openai:other" });
  await page.goto("/hire/company/ai");
  const press = (name: string) => page.getByRole("button", { name, exact: true }).click();
  await press("Change Backup");
  await page.getByLabel("Model name").fill("different");
  await press("Change Main AI");
  await press("Turn Off");
  await press("Turn Off Both");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(
    await page.evaluate(() => dispatchEvent(new Event("beforeunload", { cancelable: true }))),
  ).toBe(true);
});

test("an old save cannot erase newer words after leaving and returning", async ({ page }) => {
  await employer(page);
  await pretendSettings(page, { company: "Original" });
  const part = async (name: string) =>
    page.evaluate((name) => {
      history.pushState(null, "", "/hire/company/" + name);
      dispatchEvent(new PopStateEvent("popstate"));
    }, name);
  let finish!: () => void;
  const waiting = new Promise<void>((resolve) => (finish = resolve));
  await page.route("**/api/employer/settings", async (route) => {
    if (route.request().method() === "PUT") await waiting;
    await route.fallback();
  });
  await page.goto("/hire/company/name");
  const input = page.getByLabel("Company name");
  await input.fill("First");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await part("ai");
  await expect(page.getByRole("button", { name: "Add Model" })).toBeVisible();
  await part("name");
  await input.fill("Newer");
  finish();
  await expect(page.locator(".toast")).toContainText("Company name saved");
  await expect(input).toHaveValue("Newer");
});

test("the model cannot change while its test is running", async ({ page }) => {
  await employer(page);
  await pretendSettings(page, { model: null, backup: null }, ["ollama"]);
  await page.route("**/settings/models/ollama", (route) =>
    route.fulfill({ json: { models: ["one", "two"], state: "ready" } }),
  );
  let finish!: () => void;
  const waiting = new Promise<void>((resolve) => (finish = resolve));
  await page.route("**/settings/ai-test", async (route) => {
    await waiting;
    await route.fulfill({ json: { ok: true, seconds: 1 } });
  });
  await page.goto("/hire/company/ai");
  await page.getByRole("button", { name: "Add Model" }).click();
  await page.getByRole("button", { name: /^Ollama/ }).click();
  await page.getByRole("button", { name: "Test Model" }).click();
  try {
    await expect(page.getByRole("combobox", { name: "Choose a model" })).toBeDisabled();
  } finally {
    finish();
  }
  await expect(page.getByText("This will be your Main AI.")).toBeVisible();
});

test("Ollama downloads only on request and explains a required upgrade", async ({ page }) => {
  await employer(page);
  await pretendSettings(page, { model: null, backup: null }, ["ollama"]);
  let downloads = 0;
  await page.route("**/settings/models/ollama", (route) =>
    route.fulfill({ json: { models: [], state: "empty", suggested: "qwen3.5:4b" } }),
  );
  await page.route("**/settings/ollama/download", (route) => {
    downloads++;
    return route.fulfill({
      body: '{"completed":50,"total":100}\n{"error":"upgrade"}\n',
      contentType: "application/x-ndjson",
    });
  });
  await page.goto("/hire/company/ai");
  await page.getByRole("button", { name: "Add Model" }).click();
  await page.getByRole("button", { name: /^Ollama/ }).click();
  await expect(page.getByText("qwen3.5:4b")).toBeVisible();
  expect(downloads).toBe(0);
  await page.getByRole("button", { name: "Download", exact: true }).click();
  await expect(page.getByText(/Update Ollama/)).toBeVisible();
  expect(downloads).toBe(1);
});

test("HR checks AI before inviting and keeps form details on billing failure", async ({ page }) => {
  await employer(page);
  await prepare(page, unique("Support"));
  let calls = 0;
  const model = "openai:example";
  await page.route("**/templates/*/connections", (route) =>
    route.fulfill({ json: { models: [model], pending: calls < 2 ? [model] : [], problem: null } }),
  );
  await page.route("**/settings/ai-test", (route) => {
    expect(route.request().postDataJSON()).toEqual({ model });
    calls++;
    return route.fulfill({
      json: { ok: calls === 2, trouble: calls === 1 ? "money" : null, seconds: 1 },
    });
  });
  await page.getByRole("button", { name: "Invite Candidate" }).click();
  const link = page.getByRole("button", { name: "Make Link" });
  const check = page.getByRole("button", { name: "Test Connection" });
  await expect(check).toBeVisible();
  await expect(link).toBeDisabled();
  expect(calls).toBe(0);
  await page.getByLabel("Name", { exact: true }).fill("Sam");
  await page.getByLabel("Email", { exact: true }).fill(randomUUID() + "@example.com");
  await check.click();
  await expect(page.getByText(/credit|billing/i).first()).toBeVisible();
  await expect(link).toBeDisabled();
  await expect(page.getByLabel("Name", { exact: true })).toHaveValue("Sam");
  await noSidewaysScroll(page);
  await check.click();
  await expect(page.getByText("Connection verified")).toBeVisible();
  await link.click();
  await expect(page.getByLabel("Private link")).toBeVisible();
  expect(calls).toBe(2);
});

test("what a good answer shows is a list of points", async ({ page }, info) => {
  await employer(page);
  await page.getByRole("button", { name: "New Interview" }).first().click();
  await page.getByLabel("Job title").fill(unique("Nurse"));
  await page.getByRole("button", { name: "Add Question" }).click();
  await page
    .getByLabel("Question", { exact: true })
    .fill("Tell me about a time a patient's condition changed.");
  await page.getByLabel("Point 1", { exact: true }).fill("What they noticed");
  await page.getByLabel("Point 1", { exact: true }).press("Enter");
  await expect(page.getByLabel("Point 2", { exact: true })).toBeFocused();
  await page
    .getByLabel("Point 2", { exact: true })
    .fill("What they did about it\n- How they knew it helped");
  await expect(page.getByLabel("Point 3", { exact: true })).toHaveValue("How they knew it helped");
  await expect(page.getByLabel("Point 3", { exact: true })).toBeFocused();
  for (const mode of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: mode });
    await page.screenshot({ path: info.outputPath(`points-${mode}.png`), fullPage: true });
  }
  await noSidewaysScroll(page);

  await page.getByRole("button", { name: "Add Point" }).click();
  await page.getByLabel("Point 4", { exact: true }).press("Backspace");
  await expect(page.getByLabel("Point 4", { exact: true })).toHaveCount(0);
  await expect(page.getByLabel("Point 3", { exact: true })).toBeFocused();
  await page.getByRole("button", { name: "Remove point 2" }).click();
  await expect(page.getByLabel("Point 2", { exact: true })).toHaveValue("How they knew it helped");
  for (let n = 3; n <= 6; n++) await page.getByRole("button", { name: "Add Point" }).click();
  await expect(page.getByRole("button", { name: "Add Point" })).toHaveCount(0);

  await expect(page.getByText("Saved automatically")).toBeVisible({ timeout: 10_000 });
  await page.reload();
  await page.getByRole("button", { name: /Tell me about a time/ }).click();
  await expect(page.getByLabel("Point 1", { exact: true })).toHaveValue("What they noticed");
  await expect(page.getByLabel("Point 2", { exact: true })).toHaveValue("How they knew it helped");
});

test("a follow-up kept ready is asked even without an AI", async ({ page, browser }) => {
  test.setTimeout(60_000);
  await employer(page);
  await prepare(page, unique("Engineer"));
  await page.getByRole("button", { name: "Follow-Ups" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Who used it").fill("What made you sure of that?");
  await noSidewaysScroll(page);
  await dialog.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Saved automatically")).toBeVisible();
  const name = unique("Sam");
  const link = await inviteSomeone(page, name);
  const sam = await (await browser.newContext()).newPage();
  await begin(sam, link);
  await reply(sam, "Two clinics used it every day.");
  await expect(sam.getByRole("heading", { name: "What made you sure of that?" })).toBeVisible();
  await reply(sam, "I watched them use it.");
  // Nothing was kept ready for this one, so it has no follow-up.
  await expect(sam.getByRole("heading", { name: "What went wrong?" })).toBeVisible();
  await reply(sam, "The import was slow.");
  await expect(sam.getByRole("heading", { name: "Answers submitted" })).toBeVisible();
  await page.goto("/hire/candidates");
  await page.getByRole("link", { name: new RegExp(name) }).click();
  await page.getByRole("button", { name: "Open All" }).click();
  await expect(page.getByText("Follow-up: What made you sure of that?")).toBeVisible();
});
