import { expect, test } from "vitest";
import { follow, keep, withReady } from "./Important";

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

test("a follow-up stays with its point while someone rewrites it", () => {
  const before = { ...q("the cause\nthe fix"), deeper: { "the cause": "Why?", "the fix": "How?" } };
  const after = keep(before, { ...before, looking_for: "the real cause\nthe fix" });
  expect(after.deeper).toEqual({ "the real cause": "Why?", "the fix": "How?" });
});

test("moving points keeps every follow-up", () => {
  const before = { ...q("one\ntwo"), deeper: { one: "Why?" } };
  expect(keep(before, { ...before, looking_for: "two\none" }).deeper).toEqual({ one: "Why?" });
});

test("saving follow-ups takes away the empty ones and leaves other questions alone", () => {
  const [a, b] = [
    { ...q("one\ntwo"), deeper: { one: "Why?" } },
    { ...q("one"), id: "b" },
  ];
  const saved = withReady([a, b], { a: { one: " ", two: "How?" } });
  expect(saved[0]!.deeper).toEqual({ two: "How?" });
  expect(saved[1]).toBe(b);
});
