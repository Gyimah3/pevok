import { randomUUID } from "node:crypto";
import { expect, test, type Page } from "@playwright/test";
import {
  begin,
  codeFor,
  employer,
  invite,
  nothingOverlaps,
  noSidewaysScroll,
  PASSWORD,
  student,
} from "./helpers";

/* The employer's pages with made-up lists: every kind of row at once, and no other test's rows. */

const DAY = "2026-12-";
const template = (id: string, title: string, more: object) => ({
  id,
  title,
  questions: 6,
  minutes: 30,
  level: 1,
  made_at: `${DAY}21T09:10:00Z`,
  invited: 0,
  review: 0,
  done: 0,
  ...more,
});
const TEMPLATES = [
  template("t1", "Backend engineer", { invited: 1, review: 2, done: 2 }),
  template("t2", "Customer support lead", { invited: 1 }),
  template("t3", "", {}),
  template("t4", "Superlongtitle".repeat(12), { done: 1 }),
];
const candidate = (id: string, name: string, more: object) => ({
  id,
  name,
  email: `${name.toLowerCase().replaceAll(" ", ".")}@example.com`,
  title: "Backend engineer",
  state: "invited",
  forward: null,
  link_ended: false,
  invited_at: `${DAY}20T09:00:00Z`,
  finished_at: null,
  ...more,
});
const finished_at = `${DAY}27T15:12:00Z`;
const PEOPLE = [
  candidate("c1", "Hana Sato", {}),
  candidate("c2", "Luis Ortega", { state: "started" }),
  candidate("c3", "Ama Mensah", { state: "review", finished_at }),
  candidate("c4", "Eva Lindqvist", { state: "decided", forward: false, finished_at }),
  candidate("c5", "Kwame Boateng", { state: "decided", forward: true, finished_at }),
  candidate("c6", "Tom Baker", { link_ended: true, title: "Superlongtitle".repeat(12) }),
];
const finding = (question: string, point: string, more: object) => ({
  question,
  point,
  state: "not_checked",
  important: false,
  words: "",
  part: null,
  start: 0,
  end: 0,
  ...more,
});
const REPORT = {
  ...PEOPLE[2],
  minutes: 18,
  extra_time: true,
  ended_early: false,
  questions: Array.from({ length: 8 }, (_, i) => ({
    id: `q${i}`,
    text: `What did you build, number ${i + 1}?`,
    looking_for: "Real choices, and what each one cost",
    state: "answered",
    said: [
      { asked: "", answer: "A booking tool for a small clinic. ".repeat(8), follow_up: false },
      { asked: "Why?", answer: "To save time.", follow_up: true },
    ],
  })),
  findings: Array.from({ length: 8 }, (_, i) => [
    finding(`q${i}`, "Real choices", {
      state: "evidence",
      important: i < 3,
      words: "A booking tool",
      part: 0,
      end: 14,
    }),
    finding(`q${i}`, "What each one cost", {
      state: "not_enough",
      important: i === 1,
      words: "To save time.",
      part: 1,
    }),
    finding(`q${i}`, "Who disagreed", { state: "not_asked", important: i === 7 }),
  ]).flat(),
  decision: null,
  delete_at: null,
};
const change = (action: string, more: object = {}) => ({
  at: finished_at,
  by: "maya@northwind.example",
  action,
  about: "Backend engineer",
  name: null,
  interview_id: null,
  ...more,
});
const CHANGES = [
  change("invited", { name: "Hana Sato", interview_id: "c1" }),
  change("settings_changed", { about: "" }),
  change("candidate_deleted", { by: "candidate", about: "" }),
  change("employer_invited", { by: "command line", about: "x".repeat(120) + "@example.com" }),
];
const live = (id: string, name: string, more: object) => ({
  id,
  name,
  title: "Backend engineer",
  company: "Northwind",
  number: 3,
  questions: 6,
  question: "You said the page became 80% faster. How did you measure that?",
  left: 1112,
  running: true,
  away: null,
  asked_for_person: false,
  ...more,
});
const LIVE = [
  live("l1", "Ama Mensah", {}),
  live("l2", "Luis Ortega", { asked_for_person: true, title: "Customer support lead" }),
  live("l3", "Noah Klein", { away: 20, running: false, questions: 50, number: 12 }),
  live("l4", "Superlongname".repeat(9), { question: "Superlong".repeat(40) }),
];
const REQUESTS = [
  { ...PEOPLE[5], wants: "link" },
  { ...PEOPLE[0], wants: "person" },
];

async function lists(page: Page) {
  const give = (path: string, json: object) =>
    page.route(
      (url) => url.pathname === `/api/employer${path}`,
      (route) => (route.request().method() === "GET" ? route.fulfill({ json }) : route.fallback()),
    );
  await give("/templates", { rows: TEMPLATES, next: null });
  await give("/interviews", { rows: PEOPLE, next: null });
  await give("/interviews/c3", REPORT);
  await give("/changes", { rows: CHANGES, next: null });
  await give("/overview", {
    counts: { all: 6, invited: 3, review: 1, decided: 2 },
    requests: REQUESTS,
    live: LIVE.length,
  });
  await give("/live", { rows: LIVE });
}

async function settled(page: Page) {
  // Not the page that shows while Pevok itself is still opening.
  await expect(page.locator(".inside h1:visible")).toHaveCount(1);
  await expect(page.locator(".wait")).toHaveCount(0);
  await page.evaluate(() => {
    // The caret on the Live page blinks for ever, so there is no end to wait for.
    const ending = document
      .getAnimations()
      .filter((a) => a.effect?.getTiming().iterations !== Infinity);
    return Promise.allSettled(ending.map((a) => a.finished));
  });
}

const PAGES = [
  "/hire/dashboard",
  "/hire/live",
  "/hire/interviews",
  "/hire/candidates",
  "/hire/candidates/c3",
  "/hire/changes",
  "/hire/account",
  "/hire/company/name",
  "/hire/company/ai",
  "/hire/company/new-interviews",
  "/hire/company/data",
];

test("a more menu works by mouse and keyboard, and is never cut off", async ({ page }) => {
  await employer(page);
  await lists(page);
  await page.goto("/hire/candidates");
  const more = (name: string) =>
    page.getByRole("button", { name: `More for ${name}`, exact: true });
  const menu = page.getByRole("menu");
  const item = (name: string) => menu.getByRole("menuitem", { name, exact: true });
  await more("Hana Sato").focus();
  await page.keyboard.press("Enter");
  await expect(item("Open")).toBeFocused();
  await expect(more("Hana Sato")).toHaveAttribute("aria-expanded", "true");
  await page.keyboard.press("ArrowDown");
  await expect(item("Make New Link")).toBeFocused();
  await page.keyboard.press("ArrowUp");
  await page.keyboard.press("ArrowUp");
  await expect(item("Delete Candidate")).toBeFocused();
  await page.keyboard.press("Home");
  await expect(item("Open")).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(menu).toHaveCount(0);
  await expect(more("Hana Sato")).toBeFocused();
  await expect(more("Hana Sato")).toHaveAttribute("aria-expanded", "false");

  await more("Hana Sato").click();
  await expect(menu).toBeVisible();
  await more("Hana Sato").click();
  await expect(menu).toHaveCount(0);
  await more("Hana Sato").click();
  await page.mouse.click(8, 300);
  await expect(menu).toHaveCount(0);

  // The last row sits at the bottom of the screen, so its menu opens upwards.
  await page.setViewportSize({ width: page.viewportSize()!.width, height: 560 });
  await more("Tom Baker").evaluate((button) => button.scrollIntoView({ block: "end" }));
  await more("Tom Baker").click();
  await expect(menu).toBeVisible();
  for (const one of await menu.getByRole("menuitem").all())
    await expect(one).toBeInViewport({ ratio: 1 });
  await item("Delete Candidate").click();
  await expect(menu).toHaveCount(0);
  await expect(page.getByRole("dialog", { name: "Delete Tom Baker?" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(more("Tom Baker")).toBeFocused();
});

test("letting go beside the dots of an open menu does not cost a key press", async ({ page }) => {
  await employer(page);
  await lists(page);
  await page.goto("/hire/candidates");
  const more = page.getByRole("button", { name: "More for Hana Sato" });
  const menu = page.getByRole("menu");
  await more.click();
  await expect(menu).toBeVisible();
  const at = (await more.boundingBox())!;
  await page.mouse.move(at.x + 10, at.y + 10);
  await page.mouse.down();
  await page.mouse.move(8, 300);
  await page.mouse.up();
  // The browser closes it on letting go. No click follows.
  await expect(more).toHaveAttribute("aria-expanded", "false");
  await expect(more).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(menu).toBeVisible();
});

test("a moved question keeps the keyboard", async ({ page }) => {
  await employer(page);
  await page.getByRole("button", { name: "New Interview" }).first().click();
  const add = page.getByRole("button", { name: /^Add: / });
  const words: string[] = [];
  for (let i = 0; i < 3; i++) {
    words.push((await add.first().getAttribute("aria-label"))!.slice(5));
    await add.first().click();
    await expect(page.getByRole("region", { name: `Question ${i + 1}` })).toBeVisible();
  }
  const dots = (n: number) => page.getByRole("button", { name: `More for question ${n}` });
  const move = async (from: number, item: string, to: number) => {
    await dots(from).focus();
    await page.keyboard.press("Enter");
    await page.getByRole("menuitem", { name: item }).focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("region", { name: `Question ${to}` })).toContainText(words[0]!);
    await expect(dots(to), item).toBeFocused();
  };
  await move(1, "Move Down", 2);
  await move(2, "Move Down", 3);
  await move(3, "Move Up", 2);
  await move(2, "Move Up", 1);
});

test("a new link is offered only while it is of use", async ({ page }) => {
  await employer(page);
  await lists(page);
  await page.goto("/hire/candidates");
  const link = page.getByRole("menuitem", { name: "Make New Link" });
  for (const [name, offered] of [
    ["Hana Sato", 1],
    ["Luis Ortega", 1],
    ["Ama Mensah", 0],
    ["Eva Lindqvist", 1],
    ["Tom Baker", 1],
  ] as const) {
    await page.getByRole("button", { name: `More for ${name}` }).click();
    await expect(page.getByRole("menuitem", { name: "Delete Candidate" })).toBeVisible();
    await expect(link, name).toHaveCount(offered);
    await page.keyboard.press("Escape");
  }
});

test("words not saved in settings are still there after looking elsewhere", async ({ page }) => {
  const who = await employer(page);
  const real = await (
    await page.request.get("/api/employer/settings", { headers: { "X-Pevok": "1" } })
  ).json();
  let company = "Northwind";
  await page.route(
    (url) => url.pathname === "/api/employer/settings",
    async (route) => {
      if (route.request().method() === "PUT")
        company = route.request().postDataJSON().company ?? company;
      const providers = [{ id: "ollama", name: "Ollama", ready: true, setting: null }];
      await route.fulfill({
        json: {
          ...real,
          company,
          providers,
          model: "ollama:small",
          backup: null,
          month_tokens: null,
        },
      });
    },
  );
  const press = (name: string) => page.getByRole("button", { name, exact: true }).click();
  /** Another part, without a page load. */
  const part = async (key: string) => {
    await page.evaluate((to) => {
      history.pushState(null, "", to);
      dispatchEvent(new PopStateEvent("popstate"));
    }, `/hire/${key}`);
    await settled(page);
  };
  await part("company/name");
  await page.getByLabel("Company name").fill("Northwind Labs");
  await part("company/ai");
  await press("Change Main AI");
  await page.getByLabel("Model name").fill("larger");
  await press("Set Limit");
  await page.getByLabel("Most tokens a month").fill("5000");
  await part("account");
  await page.getByLabel("Your name").fill("Esi");

  await part("company/name");
  await expect(page.getByLabel("Company name")).toHaveValue("Northwind Labs");
  await expect(page.getByText("Not saved yet")).toBeVisible();
  await part("company/ai");
  await expect(page.getByLabel("Model name")).toHaveValue("larger");
  await expect(page.getByLabel("Most tokens a month")).toHaveValue("5000");
  // Cancel is how to throw them away.
  await page.getByRole("button", { name: "Cancel" }).last().click();
  await page.getByRole("button", { name: "Cancel" }).click();
  await part("company/name");
  await press("Save");
  await expect(page.locator(".toast")).toContainText("Company name saved");
  await expect(page.getByText("Not saved yet")).toHaveCount(0);
  await part("company/ai");
  await expect(page.locator("form")).toHaveCount(0);
  await part("account");
  await expect(page.getByLabel("Your name")).toHaveValue("Esi");

  // They are nobody else's.
  await press("Your account");
  await press("Sign Out");
  await page.getByLabel("Email").fill(who.email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("6-digit code").fill(codeFor(who.key, 1));
  await press("Sign In");
  await settled(page);
  await part("account");
  await expect(page.getByLabel("Your name")).toHaveValue("");
});

test("closing the tab asks first when settings hold words that are not saved", async ({ page }) => {
  await employer(page);
  await page.goto("/hire/account");
  const asks = () =>
    page.evaluate(() => {
      const leaving = new Event("beforeunload", { cancelable: true });
      dispatchEvent(leaving);
      return leaving.defaultPrevented;
    });
  await page.getByLabel("Your name").fill("Esi");
  expect(await asks()).toBe(true);
  await page.getByLabel("Your name").fill("");
  expect(await asks()).toBe(false);
});

test("a menu item shows that it works, and says what came of it", async ({ page }) => {
  await employer(page);
  await lists(page);
  let ended = 0;
  await page.route("**/interviews/c1/end-link", async (route) => {
    ended++;
    await new Promise((done) => setTimeout(done, 400));
    await route.fulfill({ json: null });
  });
  await page.route("**/interviews/c3/export", (route) => route.abort());
  await page.goto("/hire/candidates");
  const more = page.getByRole("button", { name: "More for Hana Sato" });
  await more.click();
  await page.getByRole("menuitem", { name: "End Link" }).click();
  await expect(more).toHaveAttribute("aria-busy", "true");
  await more.click();
  await expect(page.getByRole("menu")).toHaveCount(0);
  await expect(page.locator(".toast")).toContainText("Link ended");
  await expect(more).not.toHaveAttribute("aria-busy", "true");
  await expect(more).toBeFocused();
  expect(ended).toBe(1);
  await page.getByRole("button", { name: "More for Ama Mensah" }).click();
  await expect(page.getByRole("menuitem", { name: "End Link" })).toHaveCount(0);
  await page.getByRole("menuitem", { name: "Download Copy" }).click();
  await expect(page.locator(".toast")).toContainText(/connection/i);
});

test("the interviews list opens, invites and deletes", async ({ page }) => {
  await employer(page);
  await page.getByRole("button", { name: "New Interview" }).first().click();
  const title = `Gardener ${randomUUID().slice(0, 8)}`;
  await page.getByLabel("Job title").fill(title);
  await expect(page.getByText("Saved automatically")).toBeVisible();
  await page.getByRole("button", { name: "Save and Close" }).click();
  await page.getByLabel("Search interviews").fill(title);
  const more = page.getByRole("button", { name: `More for ${title}` });
  await more.click();
  await page.getByRole("menuitem", { name: "Invite Candidate" }).click();
  await expect(page.getByRole("dialog").getByText("Add at least one question.")).toBeVisible();
  await page.getByRole("button", { name: "Close", exact: true }).click();
  await more.click();
  await page.getByRole("menuitem", { name: "Open" }).click();
  await expect(page.getByLabel("Job title")).toHaveValue(title);
  await page.goBack();
  await page.getByLabel("Search interviews").fill(title);
  // The whole card opens the interview, not only its name.
  const card = (await page.locator(".tile").filter({ hasText: title }).boundingBox())!;
  await page.mouse.click(card.x + card.width - 30, card.y + card.height - 14);
  await expect(page.getByLabel("Job title")).toHaveValue(title);
  await page.goBack();
  await page.getByLabel("Search interviews").fill(title);
  await more.click();
  await page.getByRole("menuitem", { name: "Delete Draft" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete Draft" }).click();
  await expect(page.locator(".toast")).toContainText("Draft deleted");
  await expect(page.getByText("No interviews match")).toBeVisible();
});

test("requests show on Candidates and Dashboard, and the number counts them", async ({ page }) => {
  await employer(page);
  await lists(page);
  const ask = page.getByText("Tom Baker asked for a new link");
  for (const path of ["/hire/candidates", "/hire/dashboard"]) {
    await page.goto(path);
    await expect(ask).toBeVisible();
    await expect(page.getByText("Hana Sato asked for a person")).toBeVisible();
    await expect(page.getByTitle("Waiting for you")).toHaveText("3");
  }
  await page.goto("/hire/interviews");
  await expect(page.getByTitle("Waiting for you")).toHaveText("3");
  await expect(ask).toHaveCount(0);
});

test("a decision stays in sight however long the answers are", async ({ page }) => {
  await employer(page);
  await lists(page);
  await page.goto("/hire/candidates/c3");
  await page.getByRole("button", { name: "Open All" }).click();
  const buttons = ["Turn Down", "Move Forward"].map((name) => page.getByRole("button", { name }));
  for (const one of buttons) await expect(one).toBeInViewport({ ratio: 1 });
  await page.evaluate(() => scrollTo(0, document.body.scrollHeight));
  await expect.poll(() => page.evaluate(() => scrollY)).toBeGreaterThan(200);
  for (const one of buttons) await expect(one).toBeInViewport({ ratio: 1 });
  const last = (await page.locator(".page dd").last().boundingBox())!;
  const bar = (await buttons[0]!.boundingBox())!;
  expect(last.y + last.height <= bar.y || last.y >= bar.y + bar.height).toBe(true);
  await buttons[0]!.click();
  await expect(page.getByRole("dialog", { name: "Tell Ama Mensah" })).toBeVisible();
  await expect(page.getByLabel("Message")).toHaveValue(/not move forward/);
});

test("the evidence comes first, and leads to the words and back", async ({ page }) => {
  await employer(page);
  await lists(page);
  await page.goto("/hire/candidates/c3");
  const evidence = page.locator("section").filter({
    has: page.getByRole("heading", { name: "Evidence in Ama’s answers" }),
  });
  await expect(evidence.locator("li")).toHaveCount(5);
  await expect(evidence.getByText("Do not count it against them")).toBeVisible();
  const row = evidence.getByRole("button", { name: /What each one cost/ });
  await row.focus();
  await page.keyboard.press("Enter");
  const question = page.locator("[data-question=q1]");
  await expect(question.getByRole("button", { expanded: true })).toBeFocused();
  await expect(question.locator(".here")).toHaveText("What each one cost: not enough evidence");
  await expect(question.locator(".here")).toBeInViewport();
  await expect(question.locator("mark")).toHaveText("A booking tool");
  await question.getByRole("button", { name: "Back to the summary" }).click();
  await expect(row).toBeFocused();
  await expect(row).toBeInViewport();
});

test("each decision keeps its own message while someone chooses", async ({ page }) => {
  await employer(page);
  await lists(page);
  let sent: unknown;
  await page.route("**/interviews/c3/decision", (route) => {
    sent = route.request().postDataJSON();
    return route.fulfill({ json: null });
  });
  await page.goto("/hire/candidates/c3");
  await page.getByRole("button", { name: "Move Forward", exact: true }).click();
  const dialog = page.getByRole("dialog");
  const message = page.getByLabel("Message");
  await message.fill("See you on Tuesday.");
  await dialog.getByRole("button", { name: "Turn down" }).click();
  await expect(message).toHaveValue(/not move forward/);
  await dialog.getByRole("button", { name: "Move forward" }).click();
  await expect(message).toHaveValue("See you on Tuesday.");
  await dialog.getByRole("button", { name: "Save Decision" }).click();
  await expect(page.locator(".toast")).toContainText("Decision saved");
  expect(sent).toEqual({ forward: true, message: "See you on Tuesday." });
});

test("results stay readable with fifty questions and with nothing read", async ({ page }) => {
  await employer(page);
  await lists(page);
  const words = "Superlongword".repeat(20);
  const many = Array.from({ length: 50 }, (_, i) => ({
    ...REPORT.questions[0]!,
    id: `q${i}`,
    text: i ? `${"Why did you choose that? ".repeat(6)}` : words,
  }));
  const show = async (state: string) => {
    const findings = many.map((q, i) =>
      finding(q.id, i ? "Why" : words, { state, important: i < 5 }),
    );
    await page.route(
      (url) => url.pathname === "/api/employer/interviews/c3",
      (route) => route.fulfill({ json: { ...REPORT, questions: many, findings } }),
    );
    await page.goto("/hire/candidates/c3");
  };
  await show("not_enough");
  await expect(page.locator(".pt")).toHaveCount(5);
  await noSidewaysScroll(page);
  await page.getByRole("button", { name: "Open All" }).click();
  await noSidewaysScroll(page);
  await show("checking");
  await expect(page.getByRole("heading", { name: "Pevok is still reading" })).toBeVisible();
  await page.getByRole("button", { name: "Turn Down" }).click();
  await expect(page.getByText("has not finished reading")).toBeVisible();
  await show("not_checked");
  await expect(page.getByRole("heading", { name: "could not check" })).toBeVisible();
});

test("old settings addresses lead to the two new pages", async ({ page }) => {
  await employer(page);
  for (const [old, now, title] of [
    ["", "account", "Account Settings"],
    ["/profile", "account", "Account Settings"],
    ["/security", "account", "Account Settings"],
    ["/company", "company/name", "Name and Logo"],
    ["/ai", "company/ai", "AI"],
    ["/new-interviews", "company/new-interviews", "New Interviews"],
    ["/data", "company/data", "Candidate Data"],
  ]) {
    await page.goto(`/hire/settings${old}`);
    await expect(page).toHaveURL(`/hire/${now}`);
    await expect(page.getByRole("heading", { name: title, exact: true, level: 1 })).toBeVisible();
  }
});

/** What breaks the one look: other corners, shadows at rest, or the light in another place. */
const oddities = () => {
  const odd: string[] = [];
  for (const at of document.querySelectorAll<HTMLElement>("body *")) {
    const box = at.getBoundingClientRect();
    if (!box.width || at.closest("svg, mark, .toast, .hide, .plot, .key, .track")) continue;
    const look = getComputedStyle(at);
    const name = `${at.tagName.toLowerCase()}.${at.className}`;
    const inFront = at.matches("dialog, [popover]");
    const corner = look.borderTopLeftRadius;
    if (!["0px", "6px", "8px", "10px"].includes(corner)) odd.push(`${name} corner ${corner}`);
    if (look.boxShadow !== "none" && !inFront) odd.push(`${name} shadow`);
    if (look.backgroundImage.includes("128deg") && !at.matches(".tag.wait-for, .ask"))
      odd.push(`${name} light`);
  }
  const size = (what: string, at: Element, wanted: number) => {
    const { height } = at.getBoundingClientRect();
    if (height && Math.abs(height - wanted) > 0.5) odd.push(`${what} ${height} high`);
  };
  const touch = matchMedia("(pointer: coarse)").matches;
  for (const at of document.querySelectorAll<HTMLElement>(".b, .chip, select, input:not(.hide)")) {
    if (!at.checkVisibility() || at.matches("[type=checkbox], [type=file]")) continue;
    const what = `${at.tagName.toLowerCase()} ${at.getAttribute("aria-label") ?? at.innerText}`;
    if (at.closest(".sec > .top")) size(`${what} in a heading`, at, touch ? 40 : 34);
    else size(what, at, touch ? 44 : 40);
  }
  const type = (at: Element, wanted: number) => {
    const { fontSize, fontWeight } = getComputedStyle(at);
    if (fontSize !== `${wanted}px` || fontWeight !== "600")
      odd.push(`${at.textContent} is ${fontSize} ${fontWeight}`);
  };
  for (const at of document.querySelectorAll(".page h1")) type(at, innerWidth > 640 ? 30 : 26);
  for (const at of document.querySelectorAll(".sec > .top h2")) type(at, 16);
  return [...new Set(odd)];
};

test("one look: corners, sizes, no shadows, and the light only where someone waits", async ({
  page,
}) => {
  await employer(page);
  await lists(page);
  for (const path of PAGES) {
    await page.goto(path);
    await settled(page);
    expect(await page.evaluate(oddities), path).toEqual([]);
  }
});

/** Words that are too faint for what is behind them, at least 4.5 to 1. */
const faint = () => {
  const paint = document.createElement("canvas").getContext("2d", { willReadFrequently: true })!;
  type Colour = [number, number, number, number];
  const read = (colour: string): Colour => {
    paint.clearRect(0, 0, 1, 1);
    paint.fillStyle = colour;
    paint.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = paint.getImageData(0, 0, 1, 1).data;
    return [r!, g!, b!, a! / 255];
  };
  const over = (top: Colour, below: Colour): Colour => {
    const mix = (i: 0 | 1 | 2) => top[i] * top[3] + below[i] * (1 - top[3]);
    return [mix(0), mix(1), mix(2), 1];
  };
  const light = (colour: Colour) => {
    const [r, g, b] = colour.slice(0, 3).map((v) => {
      const part = v / 255;
      return part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
  };
  const ratio = (a: Colour, b: Colour) => {
    const [high, low] = [light(a), light(b)].sort((x, y) => y - x);
    return (high! + 0.05) / (low! + 0.05);
  };
  /** Every colour that may lie behind this, since a gradient has several. */
  const behind = (at: Element | null): Colour[] => {
    if (!at) return [read("Canvas")];
    const look = getComputedStyle(at);
    const own = read(look.backgroundColor);
    if (look.backgroundImage.includes("128deg"))
      return look.backgroundImage.match(/(?:rgba?|color|oklab)\([^)]*\)/g)!.map(read);
    if (own[3] === 1) return [own];
    const isTop = at.matches("dialog, :popover-open");
    return behind(isTop ? null : at.parentElement).map((below) => over(own, below));
  };
  const found: string[] = [];
  const check = (at: Element, words: string, look: CSSStyleDeclaration) => {
    const ink = read(look.color);
    ink[3] *= Number(look.opacity);
    const worst = Math.min(...behind(at).map((back) => ratio(over(ink, back), back)));
    if (worst < 4.5) found.push(`${words.slice(0, 30)}: ${worst.toFixed(2)}`);
  };
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const at = walk.currentNode.parentElement!;
    const words = walk.currentNode.textContent!.trim();
    if (!words || at.closest("option, .hide, s, .crumbs s, :disabled, script")) continue;
    if (!at.checkVisibility({ visibilityProperty: true, opacityProperty: true })) continue;
    check(at, words, getComputedStyle(at));
  }
  for (const at of document.querySelectorAll<HTMLInputElement>("[placeholder]"))
    if (!at.value && at.checkVisibility())
      check(at, at.placeholder, getComputedStyle(at, "::placeholder"));
  return [...new Set(found)];
};

for (const colorScheme of ["light", "dark"] as const) {
  test(`words are easy to read, in ${colorScheme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme });
    await employer(page);
    await lists(page);
    const readable = async (what: string) => {
      await settled(page);
      expect(await page.evaluate(faint), what).toEqual([]);
    };
    for (const path of PAGES) {
      await page.goto(path);
      await readable(path);
    }
    await page.goto("/hire/candidates");
    await page.getByRole("button", { name: "More for Hana Sato" }).click();
    await readable("a menu");
    await page.getByRole("menuitem", { name: "Delete Candidate" }).click();
    await readable("a dialog");
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "Your account" }).click();
    await readable("the account menu");
  });

  test(`words to practise and to answer with are easy to read, in ${colorScheme}`, async ({
    page,
    browser,
  }) => {
    await page.emulateMedia({ colorScheme });
    await student(page);
    const answer = page.getByPlaceholder("Type your answer");
    const readable = async (what: string, at: Page = page) =>
      expect(await at.evaluate(faint), what).toEqual([]);
    for (const path of ["/practice", "/practice/new"]) {
      await page.goto(path);
      await settled(page);
      await expect(page.getByPlaceholder("Junior Data Analyst")).toBeVisible();
      await readable(path);
    }
    await page.getByLabel("Job title").fill("Nurse");
    await page.getByRole("button", { name: "Start Practice" }).click();
    await expect(answer).toBeVisible();
    await readable("a practice answer");

    const candidate = await (await browser.newContext({ colorScheme })).newPage();
    await begin(candidate, invite(60));
    await expect(candidate.getByPlaceholder("Type your answer")).toBeVisible();
    await readable("a candidate's answer", candidate);
  });
}

test("no employer page scrolls sideways or piles up words, from the smallest phone to a wide screen", async ({
  page,
}, info) => {
  test.skip(info.project.name === "phone", "Every width is checked in the desktop run");
  test.setTimeout(60_000);
  await employer(page);
  await lists(page);
  for (const path of PAGES) {
    await page.goto(path);
    await settled(page);
    for (const width of [320, 360, 361, 390, 768, 860, 1100, 1280, 1920]) {
      await page.setViewportSize({ width, height: 800 });
      await test.step(`${path} at ${width}`, async () => {
        await noSidewaysScroll(page);
        await nothingOverlaps(page);
      });
    }
  }
});
