import { useCallback, useEffect, useState } from "react";
import { Account } from "../Account";
import { Notice } from "../brand";
import { Loading, say } from "../feedback";
import "../inside/inside.css";
import { SIGNED_OUT } from "../inside/load";
import { go, Link, Moved, usePath } from "../inside/parts";
import { useDraftsOf } from "../inside/drafts";
import { You } from "../inside/you";
import { Icon, Logo, type IconName } from "../parts";
import { api, pageOf, type Me } from "./client";
import { Guest, hasGuestAnswer, takeGuestAnswer } from "./Guest";
import { Home } from "./Home";
import { Join } from "./Join";
import { One } from "./One";
import { Progress } from "./Progress";
import { Questions } from "./Questions";
import { SavedAnswers } from "./Saved";
import { Settings } from "./Settings";
import { Setup } from "./Setup";
import "./practice.css";

const LOST = "Ask whoever runs this Pevok for a new password. Your answers stay.";

export default function Practice() {
  const path = usePath();
  const [me, setMe] = useState<Me | null>(null);
  const [failed, setFailed] = useState(false);
  const [opened, setOpened] = useState(false);
  const load = useCallback(async () => {
    setFailed(false);
    try {
      const now = await api.get<Me>("");
      // An answer from before signing in may still be waiting.
      if (now.signed_in && hasGuestAnswer()) await enter(now);
      else setMe(now);
    } catch {
      setFailed(true);
    }
  }, []);
  useEffect(() => {
    document.title = "Practise with Pevok";
    void load();
    const out = () => setMe((now) => now && { ...now, signed_in: false });
    addEventListener(SIGNED_OUT, out);
    return () => removeEventListener(SIGNED_OUT, out);
  }, [load]);
  const inside = me?.signed_in === true;
  useDraftsOf(me?.email);
  useEffect(() => {
    if (inside) setOpened(true);
  }, [inside]);

  /** Opens the pages after signing in, with the answer given before that. */
  async function enter(now: Me) {
    try {
      const kept = await takeGuestAnswer();
      if (kept) say("Your answer is saved");
      go(kept ? pageOf(kept) : opened ? location.pathname : "/practice", true);
    } catch {
      say(
        "You are in, but we could not save your first answer. Reload the page to try again.",
        true,
      );
      go("/practice", true);
    }
    setMe(now);
  }

  if (failed)
    return (
      <Notice title="We cannot reach Pevok">
        <p>Check your connection, then try again.</p>
        <div>
          <button className="b p" onClick={() => void load()}>
            Try Again
          </button>
        </div>
      </Notice>
    );
  if (!me)
    return (
      <Notice title="Opening Pevok">
        <Loading rows={2} />
      </Notice>
    );
  let outside = null;
  if (!inside && path === "/practice/try" && !opened) outside = <Guest />;
  else if (!inside && path !== "/practice/sign-in" && !opened)
    outside = <Join onDone={(now) => void enter(now)} />;
  else if (!inside)
    outside = (
      <Account
        api={api}
        who={me}
        above="Practice"
        why=""
        lost={LOST}
        other={
          !opened && (
            <p className="alt">
              New here? <Link href="/practice/join">Create Account</Link>
            </p>
          )
        }
        onChange={(now) => void enter(now)}
      />
    );
  return (
    <>
      {outside}
      {/* Stays in place when a sign-in ends, so unsaved words are not lost. */}
      {(inside || opened) && (
        <div hidden={!inside}>
          <Pages
            me={me}
            path={path}
            onMe={setMe}
            onSignOut={(now) => {
              setOpened(false);
              setMe(now);
              go("/practice/sign-in", true);
            }}
          />
        </div>
      )}
    </>
  );
}

const NAV: [section: string, name: string, icon: IconName][] = [
  ["", "Home", "home"],
  ["questions", "Questions", "list"],
  ["saved", "Saved", "mark"],
  ["progress", "Progress", "rise"],
];

export interface PagesProps {
  me: Me;
  path: string;
  onMe: (me: Me) => void;
  /** Also after the account is deleted. */
  onSignOut: (me: Me) => void;
}

function Pages({ me, path, onMe, onSignOut }: PagesProps) {
  const [, section = "", id] = path.split("/").slice(1);
  if (section === "p" && id)
    return (
      <One key={id} id={id}>
        {(page) => (
          <Frame me={me} path={path} here="progress" onSignOut={onSignOut}>
            {page}
          </Frame>
        )}
      </One>
    );
  let page;
  if (section === "new") page = <Setup />;
  else if (section === "questions") page = <Questions />;
  else if (section === "saved") page = <SavedAnswers />;
  else if (section === "progress") page = <Progress />;
  else if (section === "account") page = <Settings me={me} onMe={onMe} onGone={onSignOut} />;
  else if (section === "settings") page = <Moved to="/practice/account" />;
  else page = <Home me={me} />;
  const here = NAV.some(([key]) => key === section) || section === "account" ? section : "";
  return (
    <Frame me={me} path={path} here={here} onSignOut={onSignOut}>
      {page}
    </Frame>
  );
}

function Frame({
  me,
  path,
  here,
  onSignOut,
  children,
}: {
  me: Me;
  path: string;
  here: string;
  onSignOut: (me: Me) => void;
  children: React.ReactNode;
}) {
  return (
    <div className="inside">
      <aside className="side">
        <Logo />
        <Link className="b" href="/practice/new">
          <Icon name="plus" />
          <span>New Practice</span>
        </Link>
        <nav aria-label="Main">
          {NAV.map(([key, name, icon]) => (
            <Link
              key={key}
              className="nav"
              href={key ? `/practice/${key}` : "/practice"}
              aria-current={here === key ? "page" : undefined}
            >
              <Icon name={icon} />
              {name}
            </Link>
          ))}
        </nav>
        <You api={api} me={me} path={path} settings="/practice/account" onSignOut={onSignOut} />
      </aside>
      <main className="work">{children}</main>
    </div>
  );
}
