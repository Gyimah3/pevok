import type { ReactNode } from "react";

const PATHS = {
  clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2",
  type: "M6 3h8l4 4v14H6zM9 12h6M9 16h6",
  eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
  close: "M6 6l12 12M18 6L6 18",
  plus: "M12 5v14M5 12h14",
  up: "M12 19V5M6 11l6-6 6 6",
  down: "M12 5v14M6 13l6 6 6-6",
  check: "M5 12.5l4.5 4.5L19 7.5",
  lock: "M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3",
  hidden:
    "M3 3l18 18M10 5.2A10 10 0 0 1 12 5c6 0 10 7 10 7a18 18 0 0 1-3 3.7M6.5 6.6A17 17 0 0 0 2 12s4 7 10 7a10 10 0 0 0 5-1.4M9.9 9.9a3 3 0 0 0 4.2 4.2",
  back: "M19 12H5M11 6l-6 6 6 6",
  people:
    "M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21c0-4 3-7 7-7s7 3 7 7M17 4a4 4 0 0 1 0 7M22 21c0-3-1-5-3-6",
};

export function Icon({ name }: { name: keyof typeof PATHS }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}

/** Two lines of someone's words, one of them highlighted. */
export function Mark() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <rect width="24" height="24" rx="7" fill="#12452f" stroke="none" />
      <path d="M7 9h10" stroke="#e4f1e8" />
      <path d="M7 15h6" stroke="#ffd84d" strokeWidth="4" />
    </svg>
  );
}

export const Logo = () => (
  <span className="logo">
    <Mark />
    Pevok
  </span>
);

export function Top({ about }: { about?: string }) {
  return (
    <header>
      <Logo />
      {about && <span>{about}</span>}
    </header>
  );
}

export interface Path {
  title: ReactNode;
  steps: [title: string, words: string][];
}

/** What happens, in order. Only shown beside a page when there is room. */
export function Panel({ path, hasAccount = false }: { path: Path; hasAccount?: boolean }) {
  // The first step is the account, so someone signing in is past it.
  const steps = hasAccount ? path.steps.slice(1) : path.steps;
  return (
    <aside className="panel" aria-label="What happens">
      <h2>{path.title}</h2>
      <ol>
        {steps.map(([title, words], i) => (
          <li key={title} aria-current={i === 0 && !hasAccount ? "step" : undefined}>
            <b>{title}</b>
            {words}
          </li>
        ))}
      </ol>
    </aside>
  );
}

/** One calm message in the middle of the page. */
export function Notice({
  title,
  above,
  done = false,
  children,
}: {
  title: string;
  above?: string;
  /** Shows a tick: something worked. */
  done?: boolean;
  children?: ReactNode;
}) {
  return (
    <main className="solo">
      <Top about={above} />
      <div>
        <div>
          {done && (
            <div className="seal">
              <Icon name="check" />
            </div>
          )}
          <h1>{title}</h1>
        </div>
        {children}
      </div>
    </main>
  );
}

export const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

export function clockText(ms: number): string {
  const seconds = Math.max(0, Math.ceil(ms / 1000));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}
