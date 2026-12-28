import { useLayoutEffect, useSyncExternalStore } from "react";

/* What someone typed in the settings and has not saved. It outlives the page it was typed on, so
   looking at another page loses nothing. It never outlives the tab, or the person's sign-in. */

const kept = new Map<string, unknown>();
const listeners = new Set<() => void>();

/** Remembers it, or with `undefined` forgets it. */
function keep(name: string | null, words?: unknown) {
  if (name === null) kept.clear();
  else if (words === undefined) kept.delete(name);
  else kept.set(name, words);
  for (const listener of listeners) listener();
}

/** A save may finish after the field was unmounted and edited on a later visit. */
export function forgetIfUnchanged(name: string, submitted: unknown) {
  if (kept.get(name) === submitted) keep(name);
}

export const isKept = (name: string) => kept.has(name);

export function useKept<T>(name: string): [T | undefined, (next: T | undefined) => void] {
  const now = useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => void listeners.delete(listener);
    },
    () => kept.get(name) as T | undefined,
  );
  return [now, (next) => keep(name, next)];
}

/** Once around all pages: nobody sees another person's words, and closing the tab asks first. */
export function useDraftsOf(email: string | null | undefined) {
  useLayoutEffect(() => {
    const leaving = (event: BeforeUnloadEvent) => {
      if (kept.size) event.preventDefault();
    };
    addEventListener("beforeunload", leaving);
    return () => {
      removeEventListener("beforeunload", leaving);
      keep(null);
    };
  }, [email]);
}
