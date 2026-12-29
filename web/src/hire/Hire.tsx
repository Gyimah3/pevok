import { useCallback, useEffect, useMemo, useState } from "react";
import { Account } from "../Account";
import { LinkEnded } from "../api";
import { Notice } from "../brand";
import { Loading } from "../feedback";
import "../inside/inside.css";
import { useDraftsOf } from "../inside/drafts";
import { You } from "../inside/you";
import { Icon, Logo, type IconName } from "../parts";
import { Builder } from "./Builder";
import { Candidates } from "./Candidates";
import { ReportPage } from "./Report";
import { Changes } from "./Changes";
import { api, setupApi, SIGNED_OUT, useLoad, type Me, type Overview } from "./client";
import { wantsCompany, YourCompany } from "./Company";
import { Dashboard } from "./Dashboard";
import { Interviews, NewInterview } from "./Interviews";
import { Live } from "./Live";
import { Watch } from "./Watch";
import { AccountPage } from "../inside/account";
import { go, Link, Moved, usePath } from "./parts";
import { CompanySettings } from "./Settings";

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
  useDraftsOf(me?.email);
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
        <div className="inside" hidden={!inside}>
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
  ["live", "Live", "live"],
  ["interviews", "Interviews", "chat"],
  ["candidates", "Candidates", "people"],
  ["changes", "Changes", "clock"],
];

/** The parts of the one list of settings there was before. The others were about the person. */
const WAS_COMPANY: Record<string, string> = {
  company: "name",
  ai: "ai",
  "new-interviews": "new-interviews",
  data: "data",
};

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
  if (section === "live" && id) return <Watch key={id} id={id} />;
  let page;
  if (section === "candidates" && id)
    page = <ReportPage key={id} id={id} onChange={lists.onChange} />;
  else if (section === "candidates") page = <Candidates {...lists} />;
  else if (section === "live") page = <Live />;
  else if (section === "changes") page = <Changes />;
  else if (section === "account")
    page = (
      <AccountPage api={api} me={me} onMe={onMe} about="Only yours. Colleagues do not see these." />
    );
  else if (section === "company") page = <CompanySettings part={id} me={me} onMe={onMe} />;
  else if (section === "settings") {
    const part = id && WAS_COMPANY[id];
    page = <Moved to={part ? `/hire/company/${part}` : "/hire/account"} />;
  } else if (section === "interviews" && id)
    page = <Builder key={id} id={id} ai={me.ai} onChange={lists.onChange} />;
  else if (section === "interviews") page = <Interviews onChange={lists.onChange} />;
  else page = <Dashboard {...lists} />;

  const elsewhere = ["account", "company", "settings"].includes(section ?? "");
  const here = NAV.find(([key]) => key === section)?.[0] ?? (elsewhere ? section : "dashboard");
  const waiting = overview.data && overview.data.counts.review + overview.data.requests.length;
  return (
    <>
      <aside className="side">
        <Logo />
        <NewInterview className="b" />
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
              {key === "live" && !!overview.data?.live && (
                <i title="Going on now">{overview.data.live}</i>
              )}
              {key === "candidates" && !!waiting && <i title="Waiting for you">{waiting}</i>}
            </Link>
          ))}
          <Link
            className="nav company"
            href="/hire/company/name"
            aria-current={here === "company" ? "page" : undefined}
          >
            <Icon name="settings" />
            <span>
              Company<span className="desk"> Settings</span>
            </span>
          </Link>
        </nav>
        <You api={api} me={me} path={path} settings="/hire/account" onSignOut={onSignOut} />
      </aside>
      <main className="work">{page}</main>
    </>
  );
}
