import type { Kind } from "./client";

const JOBS: [words: RegExp, kinds: Kind[]][] = [
  [/data|analy|statist|research|engineer|develop|software|program|design|qa\b|test/i, ["tech"]],
  [/consult|manage|strateg|product|finance|market/i, ["case"]],
  [
    /shop|sale|store|nurse|care|support|service|reception|hotel|waiter|teach|barista/i,
    ["customer"],
  ],
];

/** What to practise for a job, when the person did not choose. */
export function kindsFor(title: string): Kind[] {
  const found = JOBS.filter(([words]) => words.test(title)).flatMap(([, kinds]) => kinds);
  return ["screen", "past", ...found];
}

/** Four weeks ending today, oldest first, in minutes. */
export function weeksOf(times: { at: string; seconds: number }[], now: Date) {
  const weeks = [3, 2, 1, 0].map((ago) => {
    const from = new Date(now.getFullYear(), now.getMonth(), now.getDate() - ago * 7 - 6);
    const to = new Date(now.getFullYear(), now.getMonth(), now.getDate() - ago * 7 + 1);
    const seconds = times
      .filter(({ at }) => new Date(at) >= from && new Date(at) < to)
      .reduce((sum, t) => sum + t.seconds, 0);
    return { from, minutes: seconds ? Math.max(1, Math.round(seconds / 60)) : 0 };
  });
  return weeks;
}

/** What the clock shows: the time left, or how far over a practice without a limit is. */
export function clockWords(seconds: number, used: number): string {
  const left = Math.round(seconds - used);
  const all = Math.abs(left);
  const words = `${Math.floor(all / 60)}:${String(all % 60).padStart(2, "0")}`;
  return left < 0 ? `+${words}` : words;
}
