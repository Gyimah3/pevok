import { useLayoutEffect } from "react";
import type { Api } from "../api";
import { say } from "../feedback";
import { Icon } from "../parts";
import { Pop, useOpener } from "./menu";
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
  /** Where this side has the account settings. */
  settings: string;
  onSignOut: (me: M) => void;
}) {
  const { button, open, setOpen, press } = useOpener();
  // Before the next page is seen, so the menu never covers it.
  useLayoutEffect(() => setOpen(false), [path, setOpen]);
  return (
    <div className="me">
      <button
        {...press}
        className="you"
        aria-label="Your account"
        aria-current={path.startsWith(settings) ? "true" : undefined}
      >
        <Icon name="user" />
        <span>
          <b>{me.name || "Your account"}</b>
          <small>{me.email}</small>
        </span>
        <Icon name="chevron" />
      </button>
      {open && (
        <Pop button={button} onClose={() => setOpen(false)}>
          <small>Appearance</small>
          <ThemeChoice />
          <hr />
          {/* Also closes when this is the page already open. */}
          <Link
            href={settings}
            onClickCapture={() => {
              button.current?.focus();
              setOpen(false);
            }}
          >
            <Icon name="user" />
            Account Settings
          </Link>
          <Do
            className=""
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
        </Pop>
      )}
    </div>
  );
}
