import { execFileSync } from "node:child_process";
import { createHmac, randomUUID } from "node:crypto";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, type Page } from "@playwright/test";
import { SERVER_ENV } from "../playwright.config";

export const PASSWORD = "four quiet green boats";

/** Runs a command the way the person hosting Pevok does. */
export function pevok(...args: string[]): string {
  return execFileSync("uv", ["run", "pevok", ...args], {
    cwd: "..",
    encoding: "utf8",
    env: { ...process.env, ...SERVER_ENV },
  }).trim();
}

export function invite(...seconds: number[]): string {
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
  return "/interview#" + pevok("new-interview", file, "--email", email).split("#")[1];
}

/** What an authenticator app does with the key. */
export function codeFor(key: string, later = 0): string {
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

export async function signUp(page: Page) {
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Continue" }).click();
  const key = await page.locator("pre").innerText();
  await page.getByLabel("6-digit code").fill(codeFor(key));
  await page.getByRole("button", { name: "Confirm" }).click();
  await expect(page.locator(".codes li")).toHaveCount(8);
  const codes = await page.locator(".codes li").allInnerTexts();
  await page.getByText("I saved these codes").click();
  await page.getByRole("button", { name: "Continue" }).click();
  return { key, codes };
}

export async function begin(page: Page, link: string) {
  await page.goto(link);
  await page.getByText("I agree to be interviewed").click();
  await page.getByRole("button", { name: "Continue" }).click();
  const account = await signUp(page);
  await expect(page.getByRole("heading", { name: "Ready when you are" })).toBeVisible();
  await page.getByRole("button", { name: "Start" }).click();
  await expect(page.getByRole("timer")).toBeVisible();
  return account;
}

export async function reply(page: Page, words: string) {
  await page.getByLabel("Your answer").fill(words);
  await page.getByRole("button", { name: "Send Answer" }).click();
}

/** Someone who practises, with an account. */
export async function student(page: Page, path = "/practice"): Promise<string> {
  const email = `${randomUUID()}@example.com`;
  await page.goto(path);
  await page.getByLabel("Your name").fill("Ama Mensah");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Create Account" }).click();
  await expect(page.getByRole("heading", { name: "Hi Ama" })).toBeVisible();
  return email;
}

export async function employer(page: Page, later = true) {
  const email = `${randomUUID()}@example.com`;
  // These tests share one company, so only one of them may stop at the page that names it.
  if (later) await page.addInitScript(() => localStorage.setItem("pevok.company.later", "1"));
  await page.goto("/hire/setup#" + pevok("add-employer", email).split("#")[1]);
  await expect(page.getByLabel("Email")).toHaveValue(email);
  expect(page.url()).not.toContain("#");
  const account = await signUp(page);
  if (later) await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  return { email, ...account };
}

export const noSidewaysScroll = async (page: Page) =>
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false);

/** Words must not lie on other words or on a button, nor stick out of their card. */
export const nothingOverlaps = async (page: Page) =>
  expect(
    await page.evaluate(() => {
      const root = document.querySelector("dialog[open]") ?? document.body;
      const lies = (a: DOMRect, b: DOMRect) =>
        Math.min(a.right, b.right) - Math.max(a.left, b.left) > 3 &&
        Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 5;
      const seen = (at: Element) => {
        if (!at.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return false;
        for (let up: Element | null = at; up && up !== root; up = up.parentElement) {
          const { position, clip, clipPath } = getComputedStyle(up);
          // Bars that float over the page, and words only a screen reader gets
          if (["fixed", "sticky"].includes(position) || clip !== "auto" || clipPath !== "none")
            return false;
        }
        return true;
      };
      /** What is cut off, or scrolled out of a list, takes no room. */
      const visible = (at: Element, box: DOMRect) => {
        for (let up: Element | null = at; up && up !== root; up = up.parentElement) {
          if (getComputedStyle(up).overflow === "visible") continue;
          const edge = up.getBoundingClientRect();
          const [left, top] = [Math.max(box.left, edge.left), Math.max(box.top, edge.top)];
          const right = Math.min(box.right, edge.right);
          box = new DOMRect(
            left,
            top,
            Math.max(0, right - left),
            Math.max(0, Math.min(box.bottom, edge.bottom) - top),
          );
        }
        return box;
      };
      const boxes: { at: Element; box: DOMRect; words: string }[] = [];
      const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      while (walk.nextNode()) {
        const words = walk.currentNode.textContent!.trim();
        const at = walk.currentNode.parentElement!;
        if (!words || !seen(at)) continue;
        const range = document.createRange();
        range.selectNodeContents(walk.currentNode);
        for (let box of range.getClientRects()) {
          box = visible(at, box);
          if (box.width && box.height) boxes.push({ at, box, words });
        }
      }
      const words = boxes.length;
      for (const at of root.querySelectorAll("button, input, select, textarea"))
        if (seen(at))
          boxes.push({ at, box: visible(at, at.getBoundingClientRect()), words: at.tagName });
      const wrong = new Set<string>();
      boxes.slice(0, words).forEach((one, n) => {
        for (const two of boxes.slice(n + 1))
          if (!one.at.contains(two.at) && !two.at.contains(one.at) && lies(one.box, two.box))
            wrong.add(`"${one.words.slice(0, 40)}" lies on "${two.words.slice(0, 40)}"`);
        const card = one.at.closest(".card, dialog")?.getBoundingClientRect();
        if (card && (one.box.left < card.left - 1 || one.box.bottom > card.bottom + 1))
          wrong.add(`"${one.words.slice(0, 40)}" sticks out of its card`);
      });
      return [...wrong].slice(0, 12);
    }),
  ).toEqual([]);
