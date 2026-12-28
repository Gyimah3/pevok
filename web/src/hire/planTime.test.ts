import { expect, test } from "vitest";
import { better, each } from "./planTime";

test("the time for one answer leaves a minute for every follow-up", () => {
  expect(each(30, 3, 1)).toBe(9);
  expect(each(30, 4, 1)).toBe(6.5);
  expect(each(240, 1, 0)).toBe(60);
});

test("more time is suggested only when answers would get less than five minutes", () => {
  expect(better(30, 4, 1)).toBeNull();
  expect(better(30, 5, 1)).toBeNull();
  expect(better(30, 6, 1)).toBe(40);
  expect(better(15, 4, 1)).toBe(25);
  expect(better(10, 4, 3)).toBe(35);
});
