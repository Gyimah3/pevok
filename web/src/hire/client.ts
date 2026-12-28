import { useCallback, useEffect, useState } from "react";
import { Api, explain, Refused, type Who } from "../api";

export interface Me extends Who {
  /** Who writes the follow-ups. Empty when no AI does. */
  ai: string | null;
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

/** Reads something now, and again when the person returns to this tab. */
export function useLoad<T>(path: string) {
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
    return () => removeEventListener("focus", again);
  }, [load]);
  // While another path loads, do not show what belongs to the last one.
  return { data: found?.path === path ? found.data : null, problem, load };
}

/** The year only when it is not this one. */
export function when(time: string): string {
  const at = new Date(time);
  const year = at.getFullYear() === new Date().getFullYear() ? undefined : "numeric";
  const day = { day: "numeric", month: "short", year } as const;
  return at.toLocaleString(undefined, { ...day, hour: "numeric", minute: "2-digit" });
}
