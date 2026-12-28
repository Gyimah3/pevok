import { useCallback, useEffect, useMemo, useState } from "react";
import { Account } from "../Account";
import { LinkEnded } from "../api";
import { Icon, Logo, Notice, type Path } from "../parts";
import { Builder } from "./Builder";
import { Candidates, ReportPage } from "./Candidates";
import { Changes } from "./Changes";
import { api, setupApi, SIGNED_OUT, useLoad, type Me, type Overview } from "./client";
import { Interviews } from "./Interviews";
import { go, Link, usePath } from "./parts";
import "./hire.css";

const PATH: Path = {
  title: (
    <>
      Read what they <span className="hl">really said</span>.
    </>
  ),
  steps: [
    ["Set up your account", "Candidates trust you with their words, so it has a second lock."],
    ["Write your questions", "Say what a good answer shows. Candidates see that too."],
    ["Send a private link", "Each person gets their own."],
    ["Read, then decide", "Every answer in full. Pevok never accepts or rejects anyone."],
  ],
};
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
      go("/hire/interviews", true);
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
  if (!me) return <Notice title="Opening Pevok" />;
  return (
    <>
      {!inside && (
        <Account
          api={me.account === "none" && me.email && setup ? setup : api}
          who={me}
          above="For employers"
          path={PATH}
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

function Workspace({ me, onSignOut }: { me: Me; onSignOut: (me: Me) => void }) {
  const path = usePath();
  const overview = useLoad<Overview>("/overview");
  const [, section, id] = path.split("/").slice(1);
  const reload = overview.load;
  useEffect(() => void reload(), [path, reload]);

  let page;
  if (section === "candidates" && id)
    page = <ReportPage key={id} id={id} onChange={() => void reload()} />;
  else if (section === "candidates")
    page = <Candidates overview={overview.data} onChange={() => void reload()} />;
  else if (section === "changes") page = <Changes />;
  else if (section === "interviews" && id) page = <Builder key={id} id={id} ai={me.ai} />;
  else page = <Interviews overview={overview.data} onChange={() => void reload()} />;

  const here = section === "candidates" || section === "changes" ? section : "interviews";
  return (
    <>
      <aside className="side">
        <Logo />
        <nav aria-label="Main">
          <Link href="/hire/interviews" aria-current={here === "interviews" ? "page" : undefined}>
            <Icon name="type" />
            Interviews
          </Link>
          <Link href="/hire/candidates" aria-current={here === "candidates" ? "page" : undefined}>
            <Icon name="people" />
            Candidates
            {!!overview.data?.counts.review && (
              <i title="To review">{overview.data.counts.review}</i>
            )}
          </Link>
          <Link href="/hire/changes" aria-current={here === "changes" ? "page" : undefined}>
            <Icon name="clock" />
            Changes
          </Link>
        </nav>
        <span className="sp" />
        <small title={me.email ?? undefined}>{me.email}</small>
        <button
          className="b g"
          onClick={() => void api.post<Me>("/account/sign-out").then(onSignOut)}
        >
          Sign Out
        </button>
      </aside>
      <main className="work">{page}</main>
    </>
  );
}
