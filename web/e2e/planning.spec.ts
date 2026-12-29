import { expect, test } from "@playwright/test";
import { employer, nothingOverlaps, noSidewaysScroll } from "./helpers";

test("a plan stays private until reviewed, survives a reload and allows a single rewrite", async ({
  page,
}) => {
  await employer(page);
  await page.route("**/api/employer/settings", (route) =>
    route.fulfill({ json: { model: "ollama:fake" } }),
  );
  const areas = ["Billing", "Privacy", "Communication"].map((area) => ({
    area,
    why: "Part of this job",
    question: "What would you check for " + area + "?",
    evidence:
      "What they check first\nWhat they say next\nhow they made sure that the fix worked for every other customer too",
  }));
  let calls = 0;
  const press = (name: string) => page.getByRole("button", { name, exact: true }).first().click();
  await press("New Interview");
  await press("Let AI run it");
  await press("Build Plan");
  await expect(page.getByText("What job are you hiring for?")).toBeVisible();
  expect(calls).toBe(0);
  await page.route("**/templates/*/plan", (route) => {
    const body = route.request().postDataJSON();
    calls++;
    if (calls > 1) {
      expect(body.rewrite).toBe(0);
      expect(body.guidance).toContain("first step");
    }
    if (calls === 2) return route.fulfill({ status: 409, json: { detail: "ai_busy" } });
    expect(body.model).toBe("ollama:fake");
    return route.fulfill({
      json: {
        areas:
          body.rewrite == null ? areas : [{ ...areas[0], question: "What would you check first?" }],
      },
    });
  });
  await page.getByLabel("Job title").fill("Support specialist");
  await page.getByLabel("Company", { exact: true }).fill("Acme");
  await page.getByLabel("Field", { exact: true }).fill("Support");
  await page.getByLabel("Job description").fill("Handle billing issues and customer questions.");
  await page.getByLabel("What must the person demonstrate?").fill("Protect account details.");
  await press("Build Plan");
  await expect(page.getByText(areas[0]!.question)).toBeVisible();
  await nothingOverlaps(page);
  await expect(page.getByText("Saved automatically")).toBeVisible();
  await page.reload();
  await press("Rewrite area 1");
  const modal = page.getByRole("dialog");
  await expect(modal).toContainText(areas[0]!.question);
  expect(calls).toBe(1);
  await press("Make it shorter");
  const guidance = modal.getByLabel("What should change?");
  await expect(guidance).not.toHaveValue("");
  await guidance.fill("Ask about the first step.");
  await press("Suggest Rewrite");
  await expect(modal).toContainText(/provider is busy/);
  await expect(guidance).toHaveValue("Ask about the first step.");
  await press("Suggest Rewrite");
  await expect(modal).toContainText("What would you check first?");
  await modal.getByText("What a good answer shows").click();
  await nothingOverlaps(page);
  await noSidewaysScroll(page);
  await press("Keep Original");
  await expect(page.getByText(areas[0]!.question)).toBeVisible();
  await press("Rewrite area 1");
  await guidance.fill("Focus on the first step.");
  await press("Suggest Rewrite");
  await press("Use This Question");
  await expect(page.getByText("Saved automatically")).toBeVisible();
  await page.reload();
  await expect(page.getByText("What would you check first?")).toBeVisible();
  await expect(page.getByText(areas[1]!.question)).toBeVisible();
  await press("Edit area 1");
  await expect(page.getByLabel("Point 2", { exact: true })).toHaveValue("What they say next");
  await page.getByLabel("Opening question").fill("Are you married?");
  await press("Approve Plan");
  await expect(page.getByText(/personal circumstances/)).toBeVisible();
  await page.getByLabel("Opening question").fill("Which records would you check?");
  await press("Preview Interview");
  await expect(page.getByRole("dialog")).toContainText("Which records would you check?");
  await expect(page.getByRole("dialog")).toContainText("What they check firstWhat they say next");
  await nothingOverlaps(page);
  await press("Close");
  await noSidewaysScroll(page);
  const ready = "What made you sure of that?";
  await page.route("**/templates/*/deeper", async (route) => {
    const made = route.request().url().replace("/deeper", "");
    const reply = await page.request.get(made, { headers: { "X-Pevok": "1" } });
    const { draft } = await reply.json();
    const id = draft.questions[0].id;
    return route.fulfill({ json: { questions: { [id]: { "What they check first": ready } } } });
  });
  await press("Approve Plan");
  await expect(page.getByText("Ready to invite")).toBeVisible();
  // One was written. The employer writes the next one, and both stay.
  await press("Follow-Ups");
  await expect(modal.getByLabel("What they check first").first()).toHaveValue(ready);
  await expect(modal.getByRole("button", { name: "Write with AI" })).toBeVisible();
  await modal.getByLabel("What they check first").nth(1).fill("Why did you start there?");
  await nothingOverlaps(page);
  await modal.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Saved automatically")).toBeVisible();
  await page.reload();
  await press("Follow-Ups");
  const kept = modal.getByLabel("What they check first");
  await expect(kept.first()).toHaveValue(ready);
  await expect(kept.nth(1)).toHaveValue("Why did you start there?");
  await press("Close");
  await expect(page.locator("dialog")).toHaveCount(0);
  await expect(page.getByText("Which records would you check?")).toBeVisible();
  expect(calls).toBe(4);
});

test("one more question from the AI, with more time only if the employer wants it", async ({
  page,
}) => {
  await employer(page);
  await page.route("**/api/employer/settings", (route) =>
    route.fulfill({ json: { model: "ollama:fake" } }),
  );
  const area = (n: number) => ({
    area: "Skill " + n,
    why: "Part of this job",
    question: `What would you do in case ${n}?`,
    evidence: "What they check first\nHow they know that it worked",
  });
  const press = (name: string) => page.getByRole("button", { name, exact: true }).first().click();
  const asked: object[] = [];
  await page.route("**/templates/*/plan", (route) => {
    const body = route.request().postDataJSON();
    if (body.add) asked.push(body);
    const areas = body.add ? [area(3 + asked.length)] : [1, 2, 3].map(area);
    return route.fulfill({ json: { areas } });
  });
  await press("New Interview");
  await press("AI helps me write");
  await page.getByLabel("Job title").fill("Support specialist");
  await page.getByLabel("Company", { exact: true }).fill("Acme");
  await page.getByLabel("Field", { exact: true }).fill("Support");
  await page.getByLabel("Job description").fill("Handle billing issues and customer questions.");
  await page.getByLabel("What must the person demonstrate?").fill("Protect account details.");
  await press("Draft Questions");
  await expect(page.getByText("What would you do in case 3?")).toBeVisible();
  const dialog = page.getByRole("dialog");
  const length = page.getByLabel("Length", { exact: true });

  // Thirty minutes are enough for four questions
  await press("Add Question");
  await dialog.getByLabel(/What should it be about/).fill("Angry customers");
  await press("Suggest Question");
  await expect(dialog).toContainText("This fits in your 30 minutes.");
  await nothingOverlaps(page);
  await expect(page.getByLabel("Area 4")).toHaveCount(0);
  await press("Add This Question");
  await expect(page.getByLabel("Area 4", { exact: true })).toContainText("in case 4?");
  expect(asked).toMatchObject([{ add: true, guidance: "Angry customers" }]);

  // Fifteen are not, but a quick interview may be what they want
  await length.selectOption("15");
  await press("Add Question");
  await press("Suggest Question");
  await expect(dialog).toContainText("we suggest 30 minutes");
  await nothingOverlaps(page);
  await noSidewaysScroll(page);
  await press("Add at 15 Min");
  await expect(length).toHaveValue("15");
  await expect(page.getByLabel("Area 5", { exact: true })).toBeVisible();

  await press("Add Question");
  await press("Suggest Question");
  await press("Add at 40 Min");
  await expect(length).toHaveValue("40");
  await expect(page.getByRole("button", { name: "Add Question" })).toHaveCount(0);
  await nothingOverlaps(page);
  await expect(page.getByText("Saved automatically")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Area 6", { exact: true })).toBeVisible();
  await expect(length).toHaveValue("40");
});
