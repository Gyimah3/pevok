import type { ReactNode } from "react";

const PATHS = {
  clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2",
  type: "M6 3h8l4 4v14H6zM9 12h6M9 16h6",
  eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
  close: "M6 6l12 12M18 6L6 18",
};

export function Icon({ name }: { name: keyof typeof PATHS }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}

/** One calm message in the middle of the page. */
export function Notice({
  title,
  above,
  children,
}: {
  title: string;
  above?: string;
  children?: ReactNode;
}) {
  return (
    <main className="solo">
      <div>
        <div>
          {above && <p className="m">{above}</p>}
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
