import { useCallback, useEffect, useState } from "react";
import { explain, Refused, type Api } from "../api";

export interface Page<T> {
  rows: T[];
  next: string | null;
}

export const SIGNED_OUT = "pevok:signed-out";

/** Tells the page when the sign-in has ended, then passes the error on. */
export function noticeSignOut(error: unknown): never {
  if (error instanceof Refused && error.code === "sign_in_first")
    dispatchEvent(new Event(SIGNED_OUT));
  throw error;
}

const EVERY = 20_000;

/**
 * Makes the hook that reads from one side of Pevok.
 *
 * It reads now, and again when the person returns to this tab. With `live` also every
 * 20 seconds while they look at it, for what candidates change. A number is another pace.
 */
export const loader = (api: Api) =>
  function useLoad<T>(path: string, live: boolean | number = false) {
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
      const timer = live
        ? setInterval(() => document.hidden || again(), live === true ? EVERY : live)
        : undefined;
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
  };

export const dayOf = (time: string) =>
  new Date(time).toLocaleDateString(undefined, { day: "numeric", month: "short" });

/** The year only when it is not this one. */
export function when(time: string): string {
  const at = new Date(time);
  const year = at.getFullYear() === new Date().getFullYear() ? undefined : "numeric";
  const day = { day: "numeric", month: "short", year } as const;
  return at.toLocaleString(undefined, { ...day, hour: "numeric", minute: "2-digit" });
}
