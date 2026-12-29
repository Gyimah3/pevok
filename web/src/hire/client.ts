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
  /** A follow-up kept ready for a point, by the point's exact words. */
  deeper?: Record<string, string>;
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
  /** What results show first. Null until someone changes what we suggest. */
  important?: Important[] | null;
}

export interface Template {
  id: string;
  version: number;
  draft: Draft;
  missing: string[];
  /** Their choice, or what we suggest. */
  important: Important[];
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

/** One point of one question, by its exact words. */
export interface Important {
  question: string;
  point: string;
}

export interface QuestionReport {
  id: string;
  text: string;
  looking_for: string;
  state: "answered" | "passed" | "time_up" | "skipped" | "not_asked" | "open" | "waiting";
  said: { asked: string; answer: string | null; follow_up: boolean }[];
}

/** What the answers show about one thing the employer asked for. */
export interface Finding extends Important {
  state: "evidence" | "not_enough" | "not_asked" | "checking" | "not_checked";
  important: boolean;
  words: string;
  /** What they said when Pevok went deeper, if anything. */
  then: string;
  /** They did not know, so these words answer an easier question. */
  related: boolean;
  /** Which of `said` has these words, and where. */
  part: number | null;
  start: number;
  end: number;
}

export interface Report extends Candidate {
  minutes: number;
  extra_time: boolean;
  ended_early: boolean;
  questions: QuestionReport[];
  findings: Finding[];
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
