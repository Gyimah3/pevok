import { Api, type Who } from "../api";
import { loader } from "../inside/load";
import type { IconName } from "../parts";

export interface Me extends Who {
  name: string;
}

export type Kind = "screen" | "past" | "tech" | "case" | "customer";

export interface Check {
  name: string;
  advice: string;
}

export interface BankQuestion {
  id: string;
  kind: Kind;
  skill: string;
  /** One wording for each level. */
  texts: [string, string, string];
  checks: string[];
  opening: string;
  example: string;
}

export interface Bank {
  checks: Record<string, Check>;
  questions: BankQuestion[];
}

export interface Try {
  message_id: string;
  text: string;
  at: string;
  saved: boolean;
}

export interface Question {
  id: string;
  kind: Kind;
  skill: string;
  text: string;
  checks: Check[];
  /** How an answer might begin. */
  opening: string;
  /** A good answer from a student. Empty for people with more years. */
  example: string | null;
  answers: Try[];
}

export interface Practice {
  id: string;
  title: string;
  level: number;
  /** One try, no pauses, and the clock ends it. */
  real: boolean;
  state: "open" | "finished";
  running: boolean;
  /** The open question, counted from 0. */
  at: number;
  draft: string;
  seconds: number;
  used: number;
  made_at: string;
  questions: Question[];
}

export interface Row {
  id: string;
  title: string;
  state: "open" | "finished";
  questions: number;
  answered: number;
  used: number;
  made_at: string;
}

export interface Overview {
  open: Practice | null;
  /** Questions answered before, by id. */
  tried: string[];
  times: { at: string; seconds: number }[];
}

export interface Saved {
  id: string;
  question_id: string;
  question: string;
  kind: Kind;
  skill: string;
  text: string;
  note: string;
  saved_at: string;
}

export const api = new Api("/api/practice", { "X-Pevok": "1" });
export const useLoad = loader(api);

export const KINDS: Record<Kind, [name: string, icon: IconName]> = {
  past: ["Past behaviour", "people"],
  screen: ["First screening", "clock"],
  tech: ["Technical", "aim"],
  case: ["Case study", "list"],
  customer: ["Customer facing", "chat"],
};
export const ANY_KIND = [
  ["", "Any kind"],
  ...Object.entries(KINDS).map(([key, [name]]) => [key, name] as const),
] as const;

export const LEVELS = [
  [0, "Student, or 0 to 1 year"],
  [1, "2 to 4 years"],
  [2, "5 years or more"],
] as const;

export const EXAMPLE_JOB = "Junior Data Analyst";

export interface NewPractice {
  title: string;
  level?: number;
  kinds?: Kind[];
  minutes?: number;
  question_ids?: string[];
  real?: boolean;
}

export const start = (given: NewPractice) => api.post<Practice>("/practices", given);
export const pageOf = (practice: { id: string }) => `/practice/p/${practice.id}`;

export const minutesOf = (seconds: number) => `${Math.max(1, Math.round(seconds / 60))} min`;
