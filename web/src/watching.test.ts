import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { WatchLine } from "./hire/watching";

class FakeSocket {
  static all: FakeSocket[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: ((event: { code: number }) => void) | null = null;
  constructor() {
    FakeSocket.all.push(this);
  }
  send() {}
  close() {}
  say(message: object) {
    this.onmessage?.({ data: JSON.stringify(message) });
  }
}
const latest = () => FakeSocket.all.at(-1)!;

beforeEach(() => {
  vi.useFakeTimers();
  FakeSocket.all = [];
  vi.stubGlobal("WebSocket", FakeSocket);
});
afterEach(() => vi.useRealTimers());

function opened() {
  const line = new WatchLine("ws://x/watch", "i1");
  line.open();
  latest().onopen?.();
  latest().say({ type: "view", name: "Ama", finished: false });
  latest().say({ type: "typing", turn: 1, text: "Half" });
  return line;
}

test("a line that went silent is not called live, and its words go away", () => {
  const line = opened();
  for (let n = 0; n < 5; n++) {
    vi.advanceTimersByTime(4_000);
    latest().say({ type: "here" });
  }
  expect(line.read()).toMatchObject({ status: "live", typing: { text: "Half" } });
  vi.advanceTimersByTime(11_000);
  expect(line.read()).toMatchObject({ status: "lost", typing: null });
  expect(FakeSocket.all.length).toBeGreaterThan(1);
});

test("it stops trying once the page is left", () => {
  const line = opened();
  line.close();
  vi.advanceTimersByTime(60_000);
  expect(FakeSocket.all).toHaveLength(1);
});
