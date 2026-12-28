import { expect, test } from "vitest";
import { clockWords, kindsFor, weeksOf } from "./job";

test("a job decides what to practise", () => {
  expect(kindsFor("Junior Data Analyst")).toEqual(["screen", "past", "tech"]);
  expect(kindsFor("Weekend Shop Assistant")).toEqual(["screen", "past", "customer"]);
  expect(kindsFor("Astronaut")).toEqual(["screen", "past"]);
});

test("each practice is in one week", () => {
  const now = new Date(2026, 11, 28, 9);
  const at = (day: number) => new Date(2026, 11, day, 12).toISOString();
  const weeks = weeksOf(
    [
      { at: at(28), seconds: 600 },
      { at: at(22), seconds: 300 },
      { at: at(21), seconds: 120 },
      { at: at(1), seconds: 60 },
    ],
    now,
  );
  expect(weeks.map((w) => w.minutes)).toEqual([1, 0, 2, 15]);
  expect(weeks[3]!.from.getDate()).toBe(22);
});

test("a few seconds still show as a minute, like in the list", () => {
  const now = new Date(2026, 11, 28, 9);
  expect(weeksOf([{ at: now.toISOString(), seconds: 8 }], now).at(-1)!.minutes).toBe(1);
});

test("the clock counts down, then says how far over", () => {
  expect(clockWords(600, 0)).toBe("10:00");
  expect(clockWords(600, 595.2)).toBe("0:05");
  expect(clockWords(600, 672)).toBe("+1:12");
});
