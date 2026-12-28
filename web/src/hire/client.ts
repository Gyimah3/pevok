import { Api, Refused, type Who } from "../api";
import { loader } from "../inside/load";

export interface Me extends Who {
  name: string;
  /** Whether an AI writes follow-ups. */
  ai: boolean;
  company: string;
  logo: string | null;
}

export interface DraftQuestion {
  id: string;
  text: string;
  looking_for: string;
  follow_up_about: string;
  seconds: number;
  required: boolean;
}

export interface Area {
  area: string;
  why: string;
  question: string;
  evidence: string;
}
export interface Preparation {
  mode: "run" | "help";
  field: string;
  description: string;
  priorities: string;
  seniority: "junior" | "intermediate" | "senior";
  tone: "friendly" | "direct" | "formal";
  areas: Area[];
}

export interface Draft {
  preparation?: Preparation | null;
  title: string;
  company: string;
  minutes: number;
  follow_ups: number;
  /** Years of experience: 0 to 1, 2 to 4, or 5 and more. */
  level: number;
  /** Whether colleagues may watch while it goes on. */
  watch: boolean;
  questions: DraftQuestion[];
}

export interface Template {
  id: string;
  version: number;
  draft: Draft;
  missing: string[];
  used: boolean;
}

export interface TemplateRow {
  id: string;
  title: string;
  questions: number;
  minutes: number;
  level: number;
  made_at: string;
  invited: number;
  review: number;
  done: number;
}

export type Stage = "invited" | "started" | "review" | "decided";
export type Show = "all" | "invited" | "review" | "decided";

export interface Candidate {
  id: string;
  title: string;
  name: string;
  email: string;
  state: Stage;
  forward: boolean | null;
  link_ended: boolean;
  invited_at: string;
  finished_at: string | null;
}

export interface Report extends Candidate {
  minutes: number;
  extra_time: boolean;
  ended_early: boolean;
  questions: {
    id: string;
    text: string;
    looking_for: string;
    state: "answered" | "passed" | "time_up" | "skipped" | "not_asked" | "open" | "waiting";
    said: { asked: string; answer: string | null; follow_up: boolean }[];
  }[];
  decision: { forward: boolean; message: string; by: string; at: string } | null;
  delete_at: string | null;
}

export interface Overview {
  counts: Record<Show, number>;
  /** How many interviews are going on now. */
  live: number;
  requests: { id: string; name: string; email: string; title: string; wants: "person" | "link" }[];
}

export interface LiveCard {
  id: string;
  name: string;
  title: string;
  company: string;
  number: number;
  questions: number;
  question: string | null;
  /** Seconds left of the whole interview. */
  left: number;
  running: boolean;
  /** Seconds since the connection was lost, if it is. */
  away: number | null;
  asked_for_person: boolean;
  /** Only when the candidate was told before they agreed. */
  may_watch: boolean;
}

export interface Settings {
  company: string;
  logo: string | null;
  minutes: number;
  follow_ups: number;
  level: number;
  keep_days: number | null;
  /** provider:model, or empty when no AI is used. */
  model: string | null;
  /** Takes over when that one fails. */
  backup: string | null;
  /** The AI stops for the month after this many. Empty for no limit. */
  month_tokens: number | null;
  used: { requests: number; tokens: number };
  providers: {
    id: string;
    name: string;
    setting: string | null;
    source: "server" | "saved" | "none";
    ready: boolean;
  }[];
}

export type Save = (changes: Partial<Settings>) => Promise<void>;

export interface Dashboard {
  days: { day: string; invited: number; finished: number }[];
  people: { finished: number; answering: number; waiting: number };
  decisions: { forward: number; not_now: number; review: number };
  usual_minutes: number | null;
  open_interviews: number;
  interviews: { id: string; title: string; finished: number; invited: number }[];
}

export interface Change {
  at: string;
  by: string;
  action: string;
  about: string;
  name: string | null;
  interview_id: string | null;
}

export type { Page } from "../inside/load";

const OURS = { "X-Pevok": "1" };
export const api = new Api("/api/employer", OURS);
export const setupApi = (key: string) =>
  new Api("/api/employer", { ...OURS, Authorization: `Bearer ${key}` });

export const useLoad = loader(api);

export const YEARS = ["0 to 1 year", "2 to 4 years", "5 years or more"];

export { dayOf, noticeSignOut, SIGNED_OUT, when } from "../inside/load";

interface AiTestResult {
  ok: boolean;
  trouble: string | null;
  seconds: number;
}

/** Asks for one real follow-up about a made-up answer. */
export async function checkConnection(model: string): Promise<number> {
  const found = await api.post<AiTestResult>("/settings/ai-test", { model });
  if (!found.ok) throw new Refused(`ai_${found.trouble}`, 0);
  return found.seconds;
}
