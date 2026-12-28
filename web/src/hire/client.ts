import { useCallback, useEffect, useState } from "react";
import { Api, explain, Refused, type Who } from "../api";

export interface Me extends Who {
  name: string;
  /** Who writes the follow-ups. Empty when no AI does. */
  ai: string | null;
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

export interface Draft {
  title: string;
  company: string;
  minutes: number;
  follow_ups: number;
  /** Years of experience: 0 to 1, 2 to 4, or 5 and more. */
  level: number;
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
  requests: { id: string; name: string; email: string; title: string; wants: "person" | "link" }[];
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
  providers: { id: string; name: string; key: string | null; ready: boolean }[];
}

export interface Security {
  codes_left: number;
  devices: { device: string; since: string; here: boolean }[];
}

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

export interface Page<T> {
  rows: T[];
  next: string | null;
}

const OURS = { "X-Pevok": "1" };
export const api = new Api("/api/employer", OURS);
export const setupApi = (key: string) =>
  new Api("/api/employer", { ...OURS, Authorization: `Bearer ${key}` });

export const SIGNED_OUT = "pevok:signed-out";

/** Tells the page when the sign-in has ended, then passes the error on. */
export function noticeSignOut(error: unknown): never {
  if (error instanceof Refused && error.code === "sign_in_first")
    dispatchEvent(new Event(SIGNED_OUT));
  throw error;
}

const EVERY = 20_000;

/**
 * Reads something now, and again when the person returns to this tab. With `live` also every
 * 20 seconds while they look at it, for what candidates change.
 */
export function useLoad<T>(path: string, live = false) {
  const [found, setFound] = useState<{ path: string; data: T } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const load = useCallback(async () => {
    try {
      const data = await api.get<T>(path).catch(noticeSignOut);
      setFound({ path, data });
      setProblem(null);
    } catch (error) {
      setProblem(
        error instanceof Refused && error.code === "not_found"
          ? "This does not exist any more."
          : explain(error),
      );
    }
  }, [path]);
  useEffect(() => {
    void load();
    const again = () => void load();
    addEventListener("focus", again);
    const timer = live ? setInterval(() => document.hidden || again(), EVERY) : undefined;
    return () => {
      removeEventListener("focus", again);
      clearInterval(timer);
    };
  }, [load, live]);
  // While another path loads, `data` is empty. A list may show `last`, dimmed, meanwhile.
  return {
    data: found?.path === path ? found.data : null,
    last: found?.data ?? null,
    problem,
    load,
  };
}

export const YEARS = ["0 to 1 year", "2 to 4 years", "5 years or more"];

export const dayOf = (time: string) =>
  new Date(time).toLocaleDateString(undefined, { day: "numeric", month: "short" });

/** The year only when it is not this one. */
export function when(time: string): string {
  const at = new Date(time);
  const year = at.getFullYear() === new Date().getFullYear() ? undefined : "numeric";
  const day = { day: "numeric", month: "short", year } as const;
  return at.toLocaleString(undefined, { ...day, hour: "numeric", minute: "2-digit" });
}
