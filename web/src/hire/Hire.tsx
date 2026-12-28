import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Account } from "../Account";
import { LinkEnded } from "../api";
import { Notice } from "../brand";
import { Loading, say } from "../feedback";
import { Icon, Logo, type IconName } from "../parts";
import { readTheme, setTheme, type Theme } from "../theme";
import { Builder } from "./Builder";
import { Candidates, ReportPage } from "./Candidates";
import { Changes } from "./Changes";
import { api, setupApi, SIGNED_OUT, useLoad, type Me, type Overview } from "./client";
import { wantsCompany, YourCompany } from "./Company";
import { Dashboard } from "./Dashboard";
import { Interviews, NewInterview } from "./Interviews";
import { Choices, Do, go, Link, usePath } from "./parts";
import { Settings } from "./Settings";
import "./hire.css";

const LOST = "Ask whoever runs Pevok to reset your sign-in.";
const WHY = "You need this to invite candidates and read their answers.";

export default function Hire({ setupKey }: { setupKey: string | null }) {
  const setup = useMemo(() => (setupKey ? setupApi(setupKey) : null), [setupKey]);
  const [me, setMe] = useState<Me | null>(null);
  const [problem, setProblem] = useState<"link" | "server" | null>(null);
  const [opened, setOpened] = useState(false);

  const load = useCallback(async () => {
    try {
      const now = await api.get<Me>("");
      if (now.signed_in || !setup) return setMe(now);
      const invited = await setup.get<Me>("");
      setMe(invited);
      if (!invited.email) setProblem("link");
    } catch (error) {
      setProblem(error instanceof LinkEnded ? "link" : "server");
    }
  }, [setup]);
  useEffect(() => {
    document.title = "Pevok";
    void load();
    const out = () => setMe((now) => now && { ...now, signed_in: false });
    addEventListener(SIGNED_OUT, out);
    return () => removeEventListener(SIGNED_OUT, out);
  }, [load]);

  const inside = me?.signed_in === true && me.account === "ready";
  useEffect(() => {
    if (!inside) return;
    setOpened(true);
    if (location.pathname === "/hire/setup" || location.pathname === "/hire") {
      sessionStorage.removeItem("pevok.setup");
      go("/hire/dashboard", true);
    }
  }, [inside]);

  if (problem === "link")
    return (
      <Notice title="This setup link does not work any more">
        <p>It works once, for 24 hours. Ask whoever runs Pevok for a new one.</p>
        <div>
          <a className="b p" href="/hire">
            Sign In Instead
          </a>
        </div>
      </Notice>
    );
  if (problem === "server")
    return (
      <Notice title="We cannot reach Pevok">
        <p>Check that it is running, then try again.</p>
        <div>
          <button className="b p" onClick={() => location.reload()}>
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
  if (inside && wantsCompany(me)) return <YourCompany me={me} onMe={setMe} />;
  return (
    <>
      {!inside && (
        <Account
          api={me.account === "none" && me.email && setup ? setup : api}
          who={me}
          above="For employers"
          why={WHY}
          lost={LOST}
          onChange={setMe}
        />
      )}
      {/* Stays in place when a sign-in ends, so unsaved words are not lost. */}
      {(inside || opened) && (
        <div className="hire" hidden={!inside}>
          <Workspace
            me={me}
            onMe={setMe}
            onSignOut={(now) => {
              setOpened(false);
              setMe(now);
            }}
          />
        </div>
      )}
    </>
  );
}

const NAV: [section: string, name: string, icon: IconName][] = [
  ["dashboard", "Dashboard", "home"],
  ["interviews", "Interviews", "chat"],
  ["candidates", "Candidates", "people"],
  ["changes", "Changes", "clock"],
];

function Workspace({
  me,
  onMe,
  onSignOut,
}: {
  me: Me;
  onMe: (me: Me) => void;
  onSignOut: (me: Me) => void;
}) {
  const path = usePath();
  const overview = useLoad<Overview>("/overview", true);
  const [, section, id] = path.split("/").slice(1);
  const reload = overview.load;
  useEffect(() => void reload(), [path, reload]);

  const lists = { overview: overview.data, onChange: () => void reload() };
  let page;
  if (section === "candidates" && id)
    page = <ReportPage key={id} id={id} onChange={() => void reload()} />;
  else if (section === "candidates") page = <Candidates {...lists} />;
  else if (section === "changes") page = <Changes />;
  else if (section === "settings") page = <Settings part={id} me={me} onMe={onMe} />;
  else if (section === "interviews" && id) page = <Builder key={id} id={id} ai={me.ai} />;
  else if (section === "interviews") page = <Interviews {...lists} />;
  else page = <Dashboard {...lists} />;

  const here =
    NAV.find(([key]) => key === section)?.[0] ?? (section === "settings" ? null : "dashboard");
  return (
    <>
      <aside className="side">
        <Logo />
        <NewInterview />
        <nav aria-label="Main">
          {NAV.map(([key, name, icon]) => (
            <Link
              key={key}
              className={`nav ${key}`}
              href={`/hire/${key}`}
              aria-current={here === key ? "page" : undefined}
            >
              <Icon name={icon} />
              {name}
              {key === "candidates" && !!overview.data?.counts.review && (
                <i title="To review">{overview.data.counts.review}</i>
              )}
            </Link>
          ))}
        </nav>
        <You me={me} path={path} onSignOut={onSignOut} />
      </aside>
      <main className="work">{page}</main>
    </>
  );
}

/** The person signed in, and what is only theirs. */
function You({ me, path, onSignOut }: { me: Me; path: string; onSignOut: (me: Me) => void }) {
  const [open, setOpen] = useState(false);
  const [theme, setNow] = useState(readTheme);
  const box = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  useEffect(() => setOpen(false), [path]);
  useEffect(() => {
    if (!open) return;
    setNow(readTheme());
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
        aria-current={path.startsWith("/hire/settings") ? "true" : undefined}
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
          <Link href="/hire/settings">
            <Icon name="settings" />
            Settings
          </Link>
          <Choices<Theme>
            label="Theme"
            look="seg"
            options={[
              ["light", "Light"],
              ["dark", "Dark"],
              ["system", "System"],
            ]}
            value={theme}
            onChange={(next) => {
              setTheme(next);
              setNow(next);
            }}
          />
          <Do
            className="b g"
            doing="Signing out"
            work={async () => {
              const now = await api.post<Me>("/account/sign-out");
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
