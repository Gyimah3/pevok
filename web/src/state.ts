/** What the page knows about the interview, worked out from the server's messages alone. */

export interface Question {
  turn: number;
  number: number;
  question_id: string;
  text: string;
  follow_up: boolean;
  /** They did not know, so this is a related question, and leaving it is fine. */
  easier?: boolean;
  seconds: number;
}

export type ServerMessage =
  | { type: "ready"; after: number; now: string; turn: number | null; left: number | null }
  | { type: "event"; seq: number; at: string; kind: "question"; data: Question }
  | { type: "event"; seq: number; at: string; kind: "answer"; data: { turn: number; text: string } }
  | { type: "event"; seq: number; at: string; kind: "time_up" | "passed"; data: object }
  | { type: "event"; seq: number; at: string; kind: "finished"; data: { early: boolean } }
  /** First names of who watches now. A name may be empty. */
  | { type: "watched"; by: string[] }
  | { type: "saved"; message_id: string; seq: number }
  | { type: "error"; code: string; message_id?: string };

export interface Line {
  who: "ai" | "you";
  text: string;
}

export interface State {
  /** The last event number we have. Sent when reconnecting, so only missed events come back. */
  after: number;
  started: boolean;
  finished: boolean;
  /** The open question, or null while waiting for the next one. */
  question: Question | null;
  /** When the open question ends, in this device's time. */
  endsAt: number | null;
  /** The open question's end as the server gave it on connecting. It includes time given back. */
  serverEnd: { turn: number; endsAt: number } | null;
  /** This device's clock minus the server's. */
  clockGap: number;
  /** The question number shown before this one, to notice a skipped question. */
  lastNumber: number;
  skipped: boolean;
  timeWasUp: boolean;
  lines: Line[];
}

export const EMPTY: State = {
  after: 0,
  started: false,
  finished: false,
  question: null,
  endsAt: null,
  serverEnd: null,
  clockGap: 0,
  lastNumber: 0,
  skipped: false,
  timeWasUp: false,
  lines: [],
};

export function reduce(state: State, message: ServerMessage, now: number): State {
  if (message.type === "ready") {
    const clockGap = now - Date.parse(message.now);
    const { turn, left } = message;
    const serverEnd = turn === null || left === null ? null : { turn, endsAt: now + left * 1000 };
    return {
      ...state,
      clockGap,
      serverEnd,
      endsAt: serverEnd && state.question?.turn === turn ? serverEnd.endsAt : state.endsAt,
    };
  }
  if (message.type !== "event" || message.seq <= state.after) return state;

  const next = { ...state, after: message.seq };
  switch (message.kind) {
    case "question": {
      const { data } = message;
      return {
        ...next,
        started: true,
        question: data,
        endsAt:
          state.serverEnd?.turn === data.turn
            ? state.serverEnd.endsAt
            : Date.parse(message.at) + state.clockGap + data.seconds * 1000,
        skipped: data.number > state.lastNumber + 1,
        lastNumber: data.number,
        lines: [...state.lines, { who: "ai", text: data.text }],
      };
    }
    case "answer":
      return {
        ...next,
        question: null,
        endsAt: null,
        timeWasUp: false,
        lines: [...state.lines, { who: "you", text: message.data.text }],
      };
    case "time_up":
      return { ...next, question: null, endsAt: null, timeWasUp: true };
    case "passed":
      return { ...next, question: null, endsAt: null, timeWasUp: false };
    case "finished":
      return { ...next, question: null, endsAt: null, finished: true };
    default:
      return next;
  }
}
