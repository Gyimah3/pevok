/** Keeps one live connection open, and makes sure an answer arrives exactly once. */

import { newId } from "./api";
import { EMPTY, reduce, type ServerMessage, type State } from "./state";

export type Status = "connecting" | "live" | "offline" | "refused" | "signed_out";

export interface Pending {
  id: string;
  turn: number;
  text: string;
}

export interface Snapshot {
  status: Status;
  state: State;
  /** An answer on its way. It stays here until the server says it is saved. */
  pending: Pending | null;
  /** Why the last answer was not accepted, if it was not. */
  problem: string | null;
  /** Who watches now. The page shows a sign, and only then sends words before they are sent. */
  watchers: string[];
}

const WRONG_KEY = 4401;
const SIGN_IN_FIRST = 4403;
const PENDING = "pevok.pending";
const SAVE_WITHIN = 8_000;
const LONGEST_WAIT = 5_000;
const SHOW_TYPING_EVERY = 250;

export class Connection {
  private snapshot: Snapshot;
  private listeners = new Set<() => void>();
  private socket: WebSocket | null = null;
  private ready = false;
  private wantsStart = false;
  private tries = 0;
  private retry: ReturnType<typeof setTimeout> | undefined;
  private late: ReturnType<typeof setTimeout> | undefined;
  private writing: { turn: number; text: string } | null = null;
  private soon: ReturnType<typeof setTimeout> | undefined;
  private stopped = false;
  /** The server will not take this connection again. */
  private over = false;

  constructor(
    private readonly url: string,
    private readonly key: string,
    private readonly store: Pick<Storage, "getItem" | "setItem" | "removeItem">,
  ) {
    const saved = store.getItem(PENDING);
    this.snapshot = {
      status: "connecting",
      state: EMPTY,
      pending: saved ? (JSON.parse(saved) as Pending) : null,
      problem: null,
      watchers: [],
    };
  }

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  read = (): Snapshot => this.snapshot;

  open = (): void => {
    this.stopped = false;
    this.connect();
  };

  close = (): void => {
    this.stopped = true;
    this.drop();
  };

  /** Call when the device says its network is gone. */
  lost = (): void => {
    if (this.stopped || this.over) return;
    this.drop();
    this.change({ status: "offline" });
    this.tryLater();
  };

  /** Call when the network is back, or the candidate asks to try now. */
  tryNow = (): void => {
    if (this.stopped || this.ready || this.over) return;
    this.tries = 0;
    this.connect();
  };

  start(): void {
    this.wantsStart = true;
    this.send({ type: "start" });
  }

  answer(turn: number, text: string): void {
    if (this.snapshot.pending) return;
    // The server refuses null characters and broken emoji halves, so they go before sending.
    const clean = text.replaceAll("\0", "").toWellFormed();
    const pending = { id: newId(), turn, text: clean };
    // Kept before it is sent, so a reload or a dropped line cannot lose it.
    this.store.setItem(PENDING, JSON.stringify(pending));
    this.change({ pending, problem: null });
    this.sendPending();
  }

  /** What stands in the answer box. It leaves this device only while someone watches. */
  typing(turn: number, text: string): void {
    this.writing = { turn, text: text.replaceAll("\0", "").toWellFormed() };
    this.showTyping();
  }

  private showTyping(): void {
    if (this.soon || !this.snapshot.watchers.length) return;
    this.soon = setTimeout(() => {
      this.soon = undefined;
      if (this.writing && this.snapshot.watchers.length)
        this.send({ type: "typing", ...this.writing });
    }, SHOW_TYPING_EVERY);
  }

  pass(turn: number): void {
    this.send({ type: "pass", turn });
  }

  end(): void {
    this.send({ type: "end" });
  }

  private connect(): void {
    this.drop();
    const socket = new WebSocket(this.url);
    this.socket = socket;
    socket.onopen = () => {
      const { after } = this.snapshot.state;
      socket.send(JSON.stringify({ type: "hello", key: this.key, after }));
    };
    socket.onmessage = (event) => this.receive(JSON.parse(String(event.data)) as ServerMessage);
    socket.onclose = (event) => {
      if (event.code === WRONG_KEY || event.code === SIGN_IN_FIRST) {
        this.drop();
        this.over = true;
        this.change({ status: event.code === WRONG_KEY ? "refused" : "signed_out" });
      } else {
        this.lost();
      }
    };
  }

  private drop(): void {
    clearTimeout(this.retry);
    clearTimeout(this.late);
    clearTimeout(this.soon);
    this.soon = undefined;
    this.ready = false;
    if (this.snapshot.watchers.length) this.change({ watchers: [] });
    const socket = this.socket;
    this.socket = null;
    if (!socket) return;
    socket.onopen = socket.onmessage = socket.onclose = null;
    socket.close();
  }

  private tryLater(): void {
    const wait = Math.min(500 * 2 ** this.tries++, LONGEST_WAIT) * (0.5 + Math.random() / 2);
    this.retry = setTimeout(() => this.connect(), wait);
  }

  private receive(message: ServerMessage): void {
    const { pending } = this.snapshot;
    const state = reduce(this.snapshot.state, message, Date.now());
    if (message.type === "ready") {
      this.ready = true;
      this.tries = 0;
      this.change({ status: "live", state });
      if (this.wantsStart && !state.started) this.send({ type: "start" });
      this.sendPending();
    } else if (message.type === "watched") {
      this.change({ watchers: message.by });
      this.showTyping();
    } else if (message.type === "saved" && message.message_id === pending?.id) {
      this.settle(null);
    } else if (
      message.type === "error" &&
      message.message_id &&
      message.message_id === pending?.id
    ) {
      this.settle(message.code);
    } else if (state !== this.snapshot.state) {
      this.change({ state });
    }
  }

  private settle(problem: string | null): void {
    clearTimeout(this.late);
    this.store.removeItem(PENDING);
    this.change({ pending: null, problem });
  }

  private sendPending(): void {
    const { pending } = this.snapshot;
    if (!pending || !this.ready) return;
    this.send({ type: "answer", message_id: pending.id, turn: pending.turn, text: pending.text });
    // A line can look open and be dead. If nothing comes back, start a new one.
    clearTimeout(this.late);
    this.late = setTimeout(this.lost, SAVE_WITHIN);
  }

  private send(message: object): void {
    if (this.ready) this.socket?.send(JSON.stringify(message));
  }

  private change(part: Partial<Snapshot>): void {
    this.snapshot = { ...this.snapshot, ...part };
    for (const listener of this.listeners) listener();
  }
}
