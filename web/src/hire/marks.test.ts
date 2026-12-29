import { expect, test } from "vitest";
import { pieces, sentence, shorten } from "./marks";

test("the evidence is marked where it is", () => {
  expect(pieces("An index was missing.", [[3, 20]])).toEqual([
    ["An ", false],
    ["index was missing", true],
    [".", false],
  ]);
  expect(pieces("Nothing here.", [])).toEqual([["Nothing here.", false]]);
});

test("places are counted as the server counts, also after an emoji", () => {
  expect(pieces("😀 I timed it", [[2, 12]])).toEqual([
    ["😀 ", false],
    ["I timed it", true],
  ]);
});

test("evidence that overlaps is one mark, and no words are lost", () => {
  const found = pieces("one two three four", [
    [4, 13],
    [0, 7],
    [14, 99],
  ]);
  expect(found).toEqual([
    ["one two three", true],
    [" ", false],
    ["four", true],
  ]);
});

test("a long answer is cut at a word", () => {
  expect(shorten("short", 10)).toBe("short");
  expect(shorten("I looked at the logs first", 14)).toBe("I looked at…");
  expect(shorten("x".repeat(40), 10)).toBe("x".repeat(10) + "…");
});

test("evidence is shown in its whole sentence, so weak proof is easy to see", () => {
  const text = "😀 It was slow. I profiled the queries first. It felt better.";
  expect(sentence(text, 17, 25)).toBe("I profiled the queries first.");
  expect(sentence(text, 45, 59)).toBe("It felt better.");
  expect(sentence(text, 2, 25)).toBe("😀 It was slow. I profiled the queries first.");
  expect(sentence("no full stop here", 3, 7)).toBe("no full stop here");
});
