import { expect, test } from "vitest";
import { EMPTY, reduce, type Question, type ServerMessage, type State } from "./state";

const NOW = 1_000_000_000_000;
const at = (ms: number) => new Date(ms).toISOString();

function question(seq: number, turn: number, number = turn): ServerMessage {
  const data: Question = {
    turn,
    number,
    question_id: `q${number}`,
    text: `Question ${number}?`,
    follow_up: false,
    seconds: 60,
  };
  return { type: "event", seq, at: at(NOW), kind: "question", data };
}

const all = (messages: ServerMessage[], from: State = EMPTY) =>
  messages.reduce((state, message) => reduce(state, message, NOW), from);

const answer: ServerMessage = {
  type: "event",
  seq: 2,
  at: at(NOW),
  kind: "answer",
  data: { turn: 1, text: "Mine" },
};

test("a device with a wrong clock still shows the right time", () => {
  const serverNow = NOW - 3_600_000;
  const ready: ServerMessage = {
    type: "ready",
    after: 0,
    now: at(serverNow),
    turn: null,
    left: null,
  };
  const asked = { ...question(1, 1), at: at(serverNow) } as ServerMessage;
  expect(all([ready, asked]).endsAt).toBe(NOW + 60_000);
});

test("after a reconnect the server's time left wins", () => {
  const ready: ServerMessage = { type: "ready", after: 1, now: at(NOW), turn: 1, left: 42 };
  expect(all([question(1, 1), ready]).endsAt).toBe(NOW + 42_000);
});

test("time given back is not forgotten when the page is reloaded", () => {
  const ready: ServerMessage = { type: "ready", after: 0, now: at(NOW), turn: 1, left: 100 };
  expect(all([ready, question(1, 1)]).endsAt).toBe(NOW + 100_000);
  expect(all([ready, question(1, 1), answer, question(3, 2)]).endsAt).toBe(NOW + 60_000);
});

test("an event that comes twice counts once", () => {
  expect(all([question(1, 1), answer, answer]).lines).toHaveLength(2);
});

test("an answer closes the question until the next one", () => {
  expect(all([question(1, 1), answer]).question).toBeNull();
  expect(all([question(1, 1), answer, question(3, 2)]).question?.turn).toBe(2);
});

test("a skipped question is noticed, a follow-up is not", () => {
  expect(all([question(1, 1), question(3, 2, 3)]).skipped).toBe(true);
  expect(all([question(1, 1), question(3, 2, 1)]).skipped).toBe(false);
});
