import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Refused } from "../api";
import { Saver, type Save } from "./saver";

beforeEach(() => void vi.useFakeTimers());
afterEach(() => void vi.useRealTimers());

function setup(save?: Save<string>) {
  const sent: [number, string][] = [];
  const good: Save<string> = (version, draft) => {
    sent.push([version, draft]);
    return Promise.resolve(version + 1);
  };
  return { sent, saver: new Saver<string>(save ?? good, 1) };
}

test("typing fast saves once, with the latest words", async () => {
  const { sent, saver } = setup();
  for (const words of ["a", "ab", "abc"]) saver.change(words);
  expect(saver.read()).toBe("saving");
  await vi.advanceTimersByTimeAsync(1000);
  expect(sent).toEqual([[1, "abc"]]);
  expect(saver.read()).toBe("saved");
});

test("a change during a save waits for it and uses the new version", async () => {
  const sent: [number, string][] = [];
  let finish = (_: number) => {};
  const saver = new Saver<string>((version, draft) => {
    sent.push([version, draft]);
    return new Promise((done) => (finish = done));
  }, 1);
  saver.change("a");
  await vi.advanceTimersByTimeAsync(1000);
  saver.change("b");
  await vi.advanceTimersByTimeAsync(1000);
  expect(sent).toEqual([[1, "a"]]);
  finish(2);
  await vi.advanceTimersByTimeAsync(0);
  expect(sent).toEqual([
    [1, "a"],
    [2, "b"],
  ]);
  expect(saver.read()).toBe("saving");
  finish(3);
  await vi.advanceTimersByTimeAsync(0);
  expect(saver.read()).toBe("saved");
});

test("a lost connection is tried again until it works", async () => {
  let online = false;
  const { saver } = setup((version) =>
    online ? Promise.resolve(version + 1) : Promise.reject(new TypeError("offline")),
  );
  saver.change("a");
  await vi.advanceTimersByTimeAsync(1000);
  expect(saver.read()).toBe("failed");
  online = true;
  await vi.advanceTimersByTimeAsync(4000);
  expect(saver.read()).toBe("saved");
});

test("someone else's change is never overwritten", async () => {
  let tries = 0;
  const { saver } = setup(() => {
    tries++;
    return Promise.reject(new Refused("changed_elsewhere", 0));
  });
  saver.change("a");
  await vi.advanceTimersByTimeAsync(1000);
  saver.change("b");
  await vi.advanceTimersByTimeAsync(60_000);
  expect(saver.read()).toBe("conflict");
  expect(tries).toBe(1);
});

test("flush saves at once and says whether it worked", async () => {
  const { sent, saver } = setup();
  saver.change("a");
  expect(await saver.flush()).toBe(true);
  expect(sent).toEqual([[1, "a"]]);
  expect(await saver.flush()).toBe(true);
  expect(sent).toHaveLength(1);
});
