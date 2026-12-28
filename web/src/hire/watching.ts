/** The live line of someone who watches one interview. */

export interface View {
  name: string;
  title: string;
  company: string;
  number: number;
  questions: number;
  question: { turn: number; text: string; follow_up: boolean; left: number } | null;
  /** Seconds left of the whole interview. */
  left: number;
  online: boolean;
  finished: boolean;
  asked_for_person: boolean;
  said: { asked: string; answer: string | null; follow_up: boolean }[];
  shown: {
    id: string;
    text: string;
    points: { text: string; state: "shown" | "asked" | "not_yet"; words: string }[];
    hints: { text: string; state: "waiting" | "asked" | "answered" | "not_used" }[];
  }[];
  steps: { at: string; kind: string; number: number | null }[];
  no_hint: string | null;
}

export type Status = "connecting" | "live" | "lost" | "over" | "not_told" | "signed_out";

export interface Snapshot {
  status: Status;
  view: View | null;
  /** When the view came, so the clocks can go on from there. */
  at: number;
  /** Words that are not sent yet. They are only ever here, on this screen. */
  typing: { turn: number; text: string } | null;
}

type Message = ({ type: "view" } & View) | { type: "typing"; turn: number; text: string };

const ENDS: Record<number, Status> = { 4403: "signed_out", 4404: "over", 4409: "not_told" };

export class WatchLine {
  private snapshot: Snapshot = { status: "connecting", view: null, at: 0, typing: null };
  private listeners = new Set<() => void>();
  private socket: WebSocket | null = null;
  private retry: ReturnType<typeof setTimeout> | undefined;
  private tries = 0;

  constructor(
    private readonly url: string,
    private readonly interview: string,
  ) {}

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };
  read = (): Snapshot => this.snapshot;

  open = (): void => {
    this.close();
    const socket = new WebSocket(this.url);
    this.socket = socket;
    socket.onopen = () => socket.send(JSON.stringify({ type: "watch", interview: this.interview }));
    socket.onmessage = (event) => {
      this.tries = 0;
      const message = JSON.parse(String(event.data)) as Message;
      if (message.type === "typing") {
        this.change({ typing: { turn: message.turn, text: message.text } });
      } else {
        this.change({ status: "live", view: message, at: Date.now() });
      }
    };
    socket.onclose = (event) => {
      this.socket = null;
      const end = this.snapshot.view?.finished ? "over" : ENDS[event.code];
      this.change({ status: end ?? "lost", typing: null });
      if (end) return;
      const wait = Math.min(500 * 2 ** this.tries++, 5_000) * (0.5 + Math.random() / 2);
      this.retry = setTimeout(this.open, wait);
    };
  };

  close = (): void => {
    clearTimeout(this.retry);
    const socket = this.socket;
    this.socket = null;
    if (!socket) return;
    socket.onopen = socket.onmessage = socket.onclose = null;
    socket.close();
  };

  private change(part: Partial<Snapshot>): void {
    this.snapshot = { ...this.snapshot, ...part };
    for (const listener of this.listeners) listener();
  }
}
