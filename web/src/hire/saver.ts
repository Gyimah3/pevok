import { Refused } from "../api";

/** Sends a draft with the version it changes, and returns the new version. */
export type Save<D> = (version: number, draft: D) => Promise<number>;
export type SaveStatus = "saved" | "saving" | "failed" | "conflict";

const PAUSE = 600;
const RETRY = 3000;

/** Saves while someone types: one request at a time, always ending with the latest words. */
export class Saver<D> {
  private waiting: { draft: D } | null = null;
  private running: Promise<void> | null = null;
  private timer: ReturnType<typeof setTimeout> | undefined;
  private status: SaveStatus = "saved";
  private listeners = new Set<() => void>();

  constructor(
    private save: Save<D>,
    private version: number,
  ) {}

  read = () => this.status;
  revision = () => this.version;

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => void this.listeners.delete(listener);
  };

  change(draft: D) {
    this.waiting = { draft };
    if (this.status === "conflict") return;
    this.set("saving");
    this.later(PAUSE);
  }

  /** Saves now. True when nothing is left to save. */
  async flush(): Promise<boolean> {
    clearTimeout(this.timer);
    if (this.status !== "conflict") {
      this.running ??= this.send().finally(() => (this.running = null));
      await this.running;
    }
    return this.status === "saved";
  }

  private later(delay: number) {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => void this.flush(), delay);
  }

  private async send() {
    while (this.waiting) {
      const { draft } = this.waiting;
      this.waiting = null;
      try {
        this.version = await this.save(this.version, draft);
      } catch (error) {
        this.waiting ??= { draft };
        if (error instanceof Refused && error.code === "changed_elsewhere")
          return this.set("conflict");
        this.set("failed");
        return this.later(RETRY);
      }
    }
    this.set("saved");
  }

  private set(status: SaveStatus) {
    this.status = status;
    for (const listener of this.listeners) listener();
  }
}
