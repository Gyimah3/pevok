import { expect, test } from "vitest";
import { follow } from "./Important";

const q = (looking_for: string) => ({
  id: "a",
  text: "",
  looking_for,
  follow_up_about: "",
  seconds: 60,
  required: true,
});
const pick = (point: string, question = "a") => ({ question, point });

test("a chosen point keeps its place while someone rewrites it", () => {
  const next = follow([pick("the cause")], q("the cause\nthe fix"), q("the real cause\nthe fix"));
  expect(next).toEqual([pick("the real cause")]);
});

test("other questions and other points stay as they are", () => {
  const chosen = [pick("the fix"), pick("the cause", "b")];
  expect(follow(chosen, q("the cause\nthe fix"), q("why\nthe fix"))).toEqual(chosen);
});

test("moving points changes nothing", () => {
  expect(follow([pick("one")], q("one\ntwo"), q("two\none"))).toEqual([pick("one")]);
});
