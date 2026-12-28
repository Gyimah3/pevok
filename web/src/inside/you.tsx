import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { Api } from "../api";
import { say } from "../feedback";
import { Icon } from "../parts";
import { Do, Link } from "./parts";
import { ThemeChoice } from "./settings";

/** The person signed in, and what is only theirs. */
export function You<M extends { name: string; email: string | null }>({
  api,
  me,
  path,
  settings,
  onSignOut,
}: {
  api: Api;
  me: M;
  path: string;
  /** Where this side has its settings. */
  settings: string;
  onSignOut: (me: M) => void;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  // Before the next page is seen, so the menu never covers it.
  useLayoutEffect(() => setOpen(false), [path]);
  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!box.current?.contains(event.target as Node)) setOpen(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      button.current?.focus();
    };
    addEventListener("pointerdown", outside);
    addEventListener("keydown", escape);
    return () => {
      removeEventListener("pointerdown", outside);
      removeEventListener("keydown", escape);
    };
  }, [open]);
  return (
    <div className="me" ref={box}>
      <button
        ref={button}
        className="you"
        aria-label="Your account"
        aria-current={path.startsWith(settings) ? "true" : undefined}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        <Icon name="user" />
        <span>
          <b>{me.name || "Your account"}</b>
          <small>{me.email}</small>
        </span>
        <Icon name="chevron" />
      </button>
      {open && (
        <div className="menu">
          <Link href={settings}>
            <Icon name="settings" />
            Settings
          </Link>
          <ThemeChoice />
          <Do
            className="b g"
            doing="Signing out"
            work={async () => {
              const now = await api.post<M>("/account/sign-out");
              say("You are signed out");
              onSignOut(now);
            }}
          >
            <Icon name="out" />
            Sign Out
          </Do>
        </div>
      )}
    </div>
  );
}
