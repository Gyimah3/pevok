import {
  useEffect,
  useRef,
  useState,
  type ComponentProps,
  type FormEvent,
  type ReactNode,
} from "react";
import { Codes, Scan, SixDigits } from "../Account";
import type { Authenticator } from "../api";
import { Button, Loading, say } from "../feedback";
import { Icon, type IconName } from "../parts";
import { readTheme, setTheme, type Theme } from "../theme";
import {
  api,
  dayOf,
  useLoad,
  YEARS,
  type Me,
  type Security,
  type Settings as Chosen,
} from "./client";
import { LogoPicker, Preview } from "./Company";
import { Choices, Dialog, Do, Link, Page, Problem, useRun } from "./parts";

const PARTS = {
  profile: ["You", "Profile", "user"],
  security: ["You", "Sign-in and security", "lock"],
  company: ["Company", "Name and logo", "home"],
  ai: ["Company", "AI", "aim"],
  "new-interviews": ["Company", "New interviews", "list"],
  data: ["Company", "Candidate data", "clock"],
} as const satisfies Record<string, [group: string, name: string, icon: IconName]>;
type Part = keyof typeof PARTS;

export function Settings({ part, me, onMe }: { part?: string; me: Me; onMe: (me: Me) => void }) {
  const now: Part = part && part in PARTS ? (part as Part) : "profile";
  const chosen = useLoad<Chosen>("/settings");
  // On a phone these are one row, so bring the open one into view.
  const menu = useRef<HTMLElement>(null);
  useEffect(() => {
    const open = menu.current?.querySelector<HTMLElement>("[aria-current]");
    if (menu.current && open) menu.current.scrollLeft = open.offsetLeft - 60;
  }, [now]);
  const save = async (changes: Partial<Chosen>) => {
    await api.put<Chosen>("/settings", changes);
    await chosen.load();
  };
  const company = (draw: (now: Chosen) => ReactNode) =>
    chosen.data ? draw(chosen.data) : !chosen.problem && <Loading rows={4} />;
  return (
    <Page path={[["Settings", "/hire/settings"], [PARTS[now][1]]]}>
      <div className="setp">
        <nav ref={menu} className="setn" aria-label="Settings">
          {(["You", "Company"] as const).map((group) => (
            <div key={group}>
              <p>{group}</p>
              {Object.entries(PARTS).map(
                ([key, [of, name, icon]]) =>
                  of === group && (
                    <Link
                      key={key}
                      href={`/hire/settings/${key}`}
                      aria-current={key === now ? "page" : undefined}
                    >
                      <Icon name={icon} />
                      {name}
                    </Link>
                  ),
              )}
            </div>
          ))}
        </nav>
        <div className="stack">
          <h1>{PARTS[now][1]}</h1>
          <Problem text={chosen.problem} />
          {now === "profile" && <Profile me={me} onMe={onMe} />}
          {now === "security" && <SignInSettings />}
          {now === "company" && company((c) => <NameAndLogo chosen={c} save={save} />)}
          {now === "ai" && company((c) => <AI chosen={c} save={save} />)}
          {now === "new-interviews" && company((c) => <NewOnes chosen={c} save={save} />)}
          {now === "data" && company((c) => <Data chosen={c} save={save} />)}
        </div>
      </div>
    </Page>
  );
}

const Group = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="card box setc">
    <h2>{title}</h2>
    {children}
  </section>
);

const Line = ({
  name,
  about,
  children,
}: {
  name: string;
  about?: ReactNode;
  children?: ReactNode;
}) => (
  <div className="swr">
    <span>
      <b>{name}</b>
      {about && <small>{about}</small>}
    </span>
    {children}
  </div>
);

/** A list that saves as soon as something else is picked. */
function Pick({
  name,
  about,
  value,
  options,
  onPick,
}: {
  name: string;
  about?: string;
  value: string;
  options: [value: string, name: string][];
  onPick: (value: string) => Promise<void>;
}) {
  const { busy, problem, run } = useRun();
  const [picked, setPicked] = useState(value);
  return (
    <label className="swr">
      <span>
        <b>{name}</b>
        {about && <small>{about}</small>}
        {problem && <small className="bad">{problem}</small>}
      </span>
      {busy && <span className="spin" aria-hidden="true" />}
      <select
        value={busy ? picked : value}
        disabled={busy}
        onChange={(event) => {
          const next = event.target.value;
          setPicked(next);
          void run(() => onPick(next)).then((saved) => saved && say(`${name} saved`));
        }}
      >
        {options.map(([key, words]) => (
          <option key={key} value={key}>
            {words}
          </option>
        ))}
      </select>
    </label>
  );
}

/** One field with its own Save. */
function Words({
  name,
  value,
  onSave,
  ...rest
}: Omit<ComponentProps<"input">, "value"> & {
  name: string;
  value: string;
  onSave: (value: string) => Promise<unknown>;
}) {
  const { busy, problem, run } = useRun();
  const [words, setWords] = useState(value);
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void run(() => onSave(words.trim())).then((saved) => saved && say(`${name} saved`));
      }}
    >
      <div className="keyf">
        <label className="f">
          {name}
          <input {...rest} value={words} onChange={(e) => setWords(e.target.value)} />
        </label>
        <Button className="b" busy={busy} disabled={words.trim() === value} doing="Saving">
          Save
        </Button>
      </div>
      <Problem text={problem} />
    </form>
  );
}

function Profile({ me, onMe }: { me: Me; onMe: (me: Me) => void }) {
  const [theme, setNow] = useState(readTheme);
  return (
    <>
      <Group title="About you">
        <Words
          name="Your name"
          value={me.name}
          maxLength={100}
          autoComplete="name"
          onSave={async (name) => onMe(await api.put<Me>("/account/name", { name }))}
        />
        <Line name="Email" about={me.email} />
      </Group>
      <Group title="How Pevok looks">
        <Line name="Theme" about="Only on this device">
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
        </Line>
      </Group>
    </>
  );
}

type Asking = "password" | "phone" | "codes" | null;

function SignInSettings() {
  const { data, problem, load } = useLoad<Security>("/account/security");
  const [asking, setAsking] = useState<Asking>(null);
  const close = () => {
    setAsking(null);
    void load();
  };
  if (!data) return problem ? <Problem text={problem} /> : <Loading rows={4} />;
  const button = (what: Asking, name: string) => (
    <button className="b" onClick={() => setAsking(what)}>
      {name}
    </button>
  );
  return (
    <>
      <Group title="How you sign in">
        <Line name="Password" about="At least 12 characters">
          {button("password", "Change")}
        </Line>
        <Line name="Phone app" about="Makes a new code every 30 seconds">
          {button("phone", "Move to New Phone")}
        </Line>
        <Line name="Backup codes" about={`${data.codes_left} left. Each one works once`}>
          {button("codes", "Make New Codes")}
        </Line>
      </Group>
      <Group title="Where you are signed in">
        {data.devices.map((d, i) => (
          <Line key={i} name={d.device || "Unknown browser"} about={`Since ${dayOf(d.since)}`}>
            {d.here && <span className="tag mo">This one</span>}
          </Line>
        ))}
        {data.devices.length > 1 && (
          <div className="under">
            <Do
              doing="Signing out"
              done="Signed out everywhere else"
              work={async () => {
                await api.post("/account/sign-out-others");
                await load();
              }}
            >
              Sign Out Everywhere Else
            </Do>
          </div>
        )}
      </Group>
      {asking === "password" && <ChangePassword onClose={close} />}
      {asking === "codes" && <NewCodes onClose={close} />}
      {asking === "phone" && <NewPhone onClose={close} />}
    </>
  );
}

type Proof = { password: string; code: string; backup_code: string };

/** Asks who it is again, because an open laptop is not proof. */
function Prove({
  children,
  button,
  doing,
  onSend,
}: {
  children?: ReactNode;
  button: string;
  doing: string;
  onSend: (proof: Proof, given: FormData) => Promise<unknown>;
}) {
  const { busy, problem, run } = useRun();
  const [backup, setBackup] = useState(false);
  function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const given = new FormData(event.currentTarget);
    const text = (name: string) => String(given.get(name) ?? "");
    const proof = { password: text("now"), code: text("code"), backup_code: text("backup") };
    void run(() => onSend(proof, given));
  }
  return (
    <form className="stack" onSubmit={send}>
      <label className="f">
        Current password
        <input name="now" type="password" autoComplete="current-password" required autoFocus />
      </label>
      {children}
      {backup ? (
        <label className="f">
          Backup code
          <input name="backup" autoComplete="off" maxLength={20} required />
        </label>
      ) : (
        <SixDigits label="6-digit code from your phone app" />
      )}
      <Problem text={problem} />
      <div className="row">
        <Button className="b p" busy={busy} doing={doing}>
          {button}
        </Button>
        <button type="button" className="b g" onClick={() => setBackup(!backup)}>
          {backup ? "Use the App Instead" : "Use a Backup Code"}
        </button>
      </div>
    </form>
  );
}

function ChangePassword({ onClose }: { onClose: () => void }) {
  return (
    <Dialog title="Change your password" onClose={onClose}>
      <p>Every other device is signed out.</p>
      <Prove
        button="Change Password"
        doing="Changing your password"
        onSend={async (proof, given) => {
          await api.post("/account/password", { ...proof, new_password: given.get("next") });
          say("Password changed. Other devices are signed out");
          onClose();
        }}
      >
        <label className="f">
          New password
          <input
            name="next"
            type="password"
            autoComplete="new-password"
            minLength={12}
            maxLength={200}
            required
          />
        </label>
      </Prove>
    </Dialog>
  );
}

function Save({ codes, onClose }: { codes: string[]; onClose: () => void }) {
  return (
    <>
      <p>Your old codes no longer work. We cannot show these again.</p>
      <Codes codes={codes} />
      <button className="b p" onClick={onClose}>
        I Saved Them
      </button>
    </>
  );
}

function NewCodes({ onClose }: { onClose: () => void }) {
  const [codes, setCodes] = useState<string[] | null>(null);
  return (
    <Dialog title={codes ? "Save your new codes" : "Make new backup codes"} onClose={onClose}>
      {codes ? (
        <Save codes={codes} onClose={onClose} />
      ) : (
        <Prove
          button="Make New Codes"
          doing="Making new codes"
          onSend={async (proof) => {
            setCodes((await api.post<{ codes: string[] }>("/account/codes/new", proof)).codes);
            say("New backup codes made");
          }}
        />
      )}
    </Dialog>
  );
}

function NewPhone({ onClose }: { onClose: () => void }) {
  const { busy, problem, run } = useRun();
  const [app, setApp] = useState<Authenticator | null>(null);
  const [codes, setCodes] = useState<string[] | null>(null);
  if (codes)
    return (
      <Dialog title="Save your new codes" onClose={onClose}>
        <Save codes={codes} onClose={onClose} />
      </Dialog>
    );
  return (
    <Dialog title="Move to a new phone" onClose={onClose}>
      {app ? (
        <form
          className="stack"
          onSubmit={(event) => {
            event.preventDefault();
            const code = new FormData(event.currentTarget).get("code");
            void run(async () => {
              const made = await api.post<{ codes: string[] }>("/account/phone/confirm", { code });
              setCodes(made.codes);
              say("Your new phone is ready");
            });
          }}
        >
          <p>Scan this with the app on your new phone. The old one works until you finish.</p>
          <Scan app={app} />
          <SixDigits label="6-digit code from the new phone" focus />
          <Problem text={problem} />
          <div>
            <Button className="b p" busy={busy} doing="Checking the code">
              Confirm
            </Button>
          </div>
        </form>
      ) : (
        <Prove
          button="Continue"
          doing="Checking"
          onSend={async (proof) => setApp(await api.post<Authenticator>("/account/phone", proof))}
        />
      )}
    </Dialog>
  );
}

type Save = (changes: Partial<Chosen>) => Promise<void>;

function AI({ chosen, save }: { chosen: Chosen; save: Save }) {
  const [provider, model] = split(chosen.model);
  const [adding, setAdding] = useState<string | null>(null);
  return (
    <>
      <Group title="Who writes the follow-up questions">
        {chosen.providers.map((p) => (
          <div key={p.id} className="who">
            <Line
              name={p.name}
              about={
                p.id === provider
                  ? model
                  : p.ready
                    ? p.key
                      ? "Key found on this server"
                      : "Runs without a key"
                    : p.key && (
                        <>
                          No key yet. Add <code>{p.key}</code> to the server's settings file, then
                          restart Pevok
                        </>
                      )
              }
            >
              {p.id === provider && <span className="tag mo">In use</span>}
              {p.ready && adding !== p.id && (
                <button className="b" onClick={() => setAdding(p.id)}>
                  {p.id === provider ? "Change Model" : "Use This"}
                </button>
              )}
            </Line>
            {adding === p.id && (
              <Words
                name="Model name"
                value={p.id === provider ? model : ""}
                required
                autoFocus
                maxLength={150}
                pattern="\S+"
                title="No spaces"
                autoComplete="off"
                spellCheck={false}
                onSave={async (words) => {
                  await save({ model: `${p.id}:${words}` });
                  setAdding(null);
                }}
              />
            )}
          </div>
        ))}
        {provider && (
          <div className="under">
            <Do
              doing="Turning it off"
              done="No AI now. Candidates get only your questions"
              work={() => save({ model: null })}
            >
              Turn AI Off
            </Do>
          </div>
        )}
      </Group>
      <p className="s">
        Candidates are told which company reads their answers before they agree. If you change it
        later, people who already agreed get your questions without follow-ups.
      </p>
    </>
  );
}

function split(model: string | null): [string, string] {
  const at = model?.indexOf(":") ?? -1;
  return model && at > 0 ? [model.slice(0, at), model.slice(at + 1)] : ["", ""];
}

const several = (from: number[], now: number, name: (n: number) => string): [string, string][] =>
  [...new Set([...from, now])].sort((a, b) => a - b).map((n) => [String(n), name(n)]);

function NameAndLogo({ chosen, save }: { chosen: Chosen; save: Save }) {
  const [logo, setLogo] = useState(chosen.logo);
  return (
    <>
      <Group title="Your company">
        <Words
          name="Company name"
          value={chosen.company}
          maxLength={200}
          autoComplete="organization"
          onSave={(company) => save({ company })}
        />
        <LogoPicker name={chosen.company} logo={logo} onChange={setLogo} />
      </Group>
      <p className="s">
        New interviews start with this name. The logo shows only on interviews with exactly this
        company name.
      </p>
      <Preview name={chosen.company} logo={logo} />
    </>
  );
}

function NewOnes({ chosen, save }: { chosen: Chosen; save: Save }) {
  return (
    <Group title="Start every new interview with">
      <Pick
        name="Length"
        value={String(chosen.minutes)}
        options={several([10, 15, 20, 30, 45, 60, 90], chosen.minutes, (n) => `${n} minutes`)}
        onPick={(n) => save({ minutes: Number(n) })}
      />
      <Pick
        name="Follow-up questions"
        value={String(chosen.follow_ups)}
        options={several([0, 1, 2, 3], chosen.follow_ups, (n) => (n ? `Up to ${n} each` : "None"))}
        onPick={(n) => save({ follow_ups: Number(n) })}
      />
      <Pick
        name="Years of experience"
        value={String(chosen.level)}
        options={YEARS.map((name, i) => [String(i), name])}
        onPick={(n) => save({ level: Number(n) })}
      />
    </Group>
  );
}

function Data({ chosen, save }: { chosen: Chosen; save: Save }) {
  const days = several([30, 90, 180, 365], chosen.keep_days ?? 30, (n) => `${n} days`);
  return (
    <>
      <Group title="How long you keep it">
        <Pick
          name="Delete answers after"
          about="New invitations only. People already invited keep what they were told"
          value={String(chosen.keep_days ?? "never")}
          options={[...days, ["never", "Only when we delete them"]]}
          onPick={(n) => save({ keep_days: n === "never" ? null : Number(n) })}
        />
      </Group>
      <Group title="Candidates can always">
        <Line name="Download their answers" about="After they finish">
          <span className="tag mo">On</span>
        </Line>
        <Line name="Delete their answers" about="After they finish">
          <span className="tag mo">On</span>
        </Line>
        <Line name="Ask for a person instead of the AI">
          <span className="tag mo">On</span>
        </Line>
      </Group>
      <Group title="Who changed what">
        <Line name="Change log" about="Every invitation, change and decision">
          <Link className="b" href="/hire/changes">
            Open
          </Link>
        </Line>
      </Group>
    </>
  );
}
