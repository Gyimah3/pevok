import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Connection } from "./connection";

class FakeSocket {
  static all: FakeSocket[] = [];
  sent: Record<string, unknown>[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: ((event: { code: number }) => void) | null = null;
  constructor(readonly url: string) {
    FakeSocket.all.push(this);
  }
  send(text: string) {
    this.sent.push(JSON.parse(text) as Record<string, unknown>);
  }
  close() {}
  say(message: object) {
    this.onmessage?.({ data: JSON.stringify(message) });
  }
  ready() {
    this.onopen?.();
    this.say({ type: "ready", after: 0, now: new Date().toISOString(), turn: null, left: null });
  }
}

function memory() {
  const kept = new Map<string, string>();
  return {
    getItem: (k: string) => kept.get(k) ?? null,
    setItem: (k: string, v: string) => void kept.set(k, v),
    removeItem: (k: string) => void kept.delete(k),
  };
}

const latest = () => FakeSocket.all.at(-1)!;
const answers = (socket: FakeSocket) => socket.sent.filter((m) => m.type === "answer");

beforeEach(() => {
  vi.useFakeTimers();
  FakeSocket.all = [];
  vi.stubGlobal("WebSocket", FakeSocket);
});
afterEach(() => vi.useRealTimers());

function opened(store = memory()) {
  const connection = new Connection("ws://x/live", "secret", store);
  connection.open();
  latest().ready();
  return connection;
}

test("the key goes in the first message, never in the address", () => {
  opened();
  expect(latest().url).not.toContain("secret");
  expect(latest().sent[0]).toEqual({ type: "hello", key: "secret", after: 0 });
});

test("an answer is sent again with the same id after a dropped line", () => {
  const connection = opened();
  connection.answer(1, "Mine");
  const first = answers(latest())[0];
  latest().onclose?.({ code: 1006 });
  expect(connection.read().status).toBe("offline");
  vi.advanceTimersByTime(1000);
  latest().ready();
  expect(FakeSocket.all).toHaveLength(2);
  expect(answers(latest())).toEqual([first]);
});

test("an answer survives closing the page", () => {
  const store = memory();
  opened(store).answer(1, "Mine");
  opened(store);
  expect(answers(latest())).toHaveLength(1);
});

test("a saved answer is not sent again", () => {
  const connection = opened();
  connection.answer(1, "Mine");
  latest().say({ type: "saved", message_id: connection.read().pending!.id, seq: 2 });
  expect(connection.read().pending).toBeNull();
  connection.lost();
  vi.advanceTimersByTime(1000);
  latest().ready();
  expect(answers(latest())).toHaveLength(0);
});

test("a line that looks open but is dead is replaced", () => {
  opened().answer(1, "Mine");
  vi.advanceTimersByTime(8000 + 1000);
  expect(FakeSocket.all).toHaveLength(2);
});

test("a wrong key stops for good", () => {
  const connection = opened();
  latest().onclose?.({ code: 4401 });
  vi.advanceTimersByTime(60_000);
  expect(connection.read().status).toBe("refused");
  expect(FakeSocket.all).toHaveLength(1);
});

test("a missing sign-in stops too, so the page can ask for it", () => {
  const connection = opened();
  latest().onclose?.({ code: 4403 });
  connection.tryNow();
  expect(connection.read().status).toBe("signed_out");
  expect(FakeSocket.all).toHaveLength(1);
});

test("a refused answer is dropped and the reason is kept", () => {
  const connection = opened();
  connection.answer(1, "Mine");
  latest().say({
    type: "error",
    code: "time_up",
    message_id: connection.read().pending!.id,
  });
  expect(connection.read()).toMatchObject({ pending: null, problem: "time_up" });
});

test("characters the server cannot store are cleaned before sending", () => {
  opened().answer(1, "a\0b\ud800c");
  expect(answers(latest())[0]?.text).toBe("ab\ufffdc");
});

test("start is asked again if the line dropped before the first question", () => {
  const connection = opened();
  connection.start();
  connection.lost();
  vi.advanceTimersByTime(1000);
  latest().ready();
  expect(latest().sent.map((m) => m.type)).toEqual(["hello", "start"]);
});

const typed = (socket: FakeSocket) => socket.sent.filter((m) => m.type === "typing");

test("unsent words stay on this device until someone watches, and stop when they leave", () => {
  const connection = opened();
  connection.typing(1, "Private so far");
  vi.advanceTimersByTime(1000);
  expect(typed(latest())).toEqual([]);

  latest().say({ type: "watched", by: ["Maya"] });
  expect(connection.read().watchers).toEqual(["Maya"]);
  vi.advanceTimersByTime(1000);
  expect(typed(latest())).toEqual([{ type: "typing", turn: 1, text: "Private so far" }]);

  latest().say({ type: "watched", by: [] });
  connection.typing(1, "Private again");
  vi.advanceTimersByTime(1000);
  expect(typed(latest())).toHaveLength(1);
});

test("fast typing is sent as a few messages, and the last words always arrive", () => {
  const connection = opened();
  latest().say({ type: "watched", by: [""] });
  for (let n = 1; n <= 50; n++) connection.typing(1, "x".repeat(n));
  vi.advanceTimersByTime(1000);
  expect(typed(latest()).length).toBeLessThan(5);
  expect(typed(latest()).at(-1)?.text).toHaveLength(50);
});

test("after a dropped line nothing is sent until the sign is back", () => {
  const connection = opened();
  latest().say({ type: "watched", by: ["Maya"] });
  latest().onclose?.({ code: 1006 });
  expect(connection.read().watchers).toEqual([]);
  vi.advanceTimersByTime(1000);
  latest().ready();
  connection.typing(1, "Not yet");
  vi.advanceTimersByTime(1000);
  expect(typed(latest())).toEqual([]);
});
