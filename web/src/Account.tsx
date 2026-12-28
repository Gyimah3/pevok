import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { explain, get, post, type Authenticator, type Info } from "./api";

interface Props {
  interviewKey: string;
  info: Info;
  onInfo: (info: Info) => void;
}

/** Shows whichever account step is next, or nothing to do when there is none. */
export function Account(props: Props) {
  const { info } = props;
  if (info.account === "none") return <Create {...props} />;
  if (!info.signed_in) return <SignIn {...props} />;
  return <Protect {...props} />;
}

function useAction() {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  async function run(action: () => Promise<void>) {
    setBusy(true);
    setProblem(null);
    try {
      await action();
    } catch (error) {
      setProblem(explain(error));
    }
    setBusy(false);
  }
  return { busy, problem, run };
}

function Step({
  info,
  title,
  step,
  problem,
  onSubmit,
  children,
}: {
  info: Info;
  title: string;
  step?: number;
  problem: string | null;
  onSubmit: () => void;
  children: ReactNode;
}) {
  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit();
  }
  return (
    <main className="solo">
      <form onSubmit={submit}>
        <div>
          <p className="m">
            {info.title} · {info.company}
          </p>
          <h1>{title}</h1>
          {step && <p className="m step">Step {step} of 3</p>}
        </div>
        {children}
        <div role="alert">{problem && <p className="bad">{problem}</p>}</div>
      </form>
    </main>
  );
}

function Password({ email, isNew }: { email: string; isNew: boolean }) {
  const [shown, setShown] = useState(false);
  return (
    <>
      <label>
        Email
        <input type="email" name="email" autoComplete="username" value={email} readOnly />
      </label>
      <div>
        <label>
          Password
          <input
            type={shown ? "text" : "password"}
            name="password"
            autoComplete={isNew ? "new-password" : "current-password"}
            autoFocus
            required
            minLength={isNew ? 12 : undefined}
            maxLength={200}
          />
        </label>
        <div className="row hint">
          <small className="sp">{isNew && "At least 12 characters."}</small>
          <button
            type="button"
            className="b g"
            aria-pressed={shown}
            onClick={() => setShown(!shown)}
          >
            {shown ? "Hide Password" : "Show Password"}
          </button>
        </div>
      </div>
    </>
  );
}

function SixDigits({ focus = false }: { focus?: boolean }) {
  return (
    <label>
      6-digit code
      <input
        className="code"
        name="code"
        inputMode="numeric"
        autoComplete="one-time-code"
        pattern="[0-9 ]*"
        maxLength={7}
        autoFocus={focus}
        required
      />
    </label>
  );
}

const typed = (name: string) =>
  document.querySelector<HTMLInputElement>(`input[name=${name}]`)?.value ?? "";

function Create({ interviewKey, info, onInfo }: Props) {
  const { busy, problem, run } = useAction();
  const create = () =>
    run(async () =>
      onInfo(await post<Info>(interviewKey, "/account", { password: typed("password") })),
    );
  return (
    <Step
      info={info}
      title="Create your account"
      step={1}
      problem={problem}
      onSubmit={() => void create()}
    >
      <p>You need this to start, to come back later, and to see the decision.</p>
      <Password email={info.email} isNew />
      <div>
        <button className="b p" disabled={busy}>
          Continue
        </button>
      </div>
    </Step>
  );
}

function SignIn({ interviewKey, info, onInfo }: Props) {
  const { busy, problem, run } = useAction();
  const [backup, setBackup] = useState(false);
  // Someone who left before adding the app has only a password so far.
  const needsCode = info.account !== "authenticator";
  const signIn = () =>
    run(async () =>
      onInfo(
        await post<Info>(interviewKey, "/account/sign-in", {
          password: typed("password"),
          code: typed("code"),
          backup_code: typed("backup"),
        }),
      ),
    );
  return (
    <Step info={info} title="Sign in to continue" problem={problem} onSubmit={() => void signIn()}>
      <Password email={info.email} isNew={false} />
      {needsCode &&
        (backup ? (
          <label>
            Backup code
            <input className="code" name="backup" autoComplete="off" maxLength={20} required />
          </label>
        ) : (
          <SixDigits />
        ))}
      <div className="row">
        <button className="b p" disabled={busy}>
          Sign In
        </button>
        {needsCode && (
          <button type="button" className="b g" onClick={() => setBackup(!backup)}>
            {backup ? "Use the App Instead" : "Use a Backup Code"}
          </button>
        )}
      </div>
      <p className="s">
        Lost your password, or your phone and your codes? Ask {info.company} to reset your sign-in.
      </p>
    </Step>
  );
}

/** The app and then the backup codes, which arrive together with the first right code. */
function Protect(props: Props) {
  const [codes, setCodes] = useState<string[] | null>(null);
  if (codes || props.info.account === "codes") return <BackupCodes {...props} codes={codes} />;
  return <AddApp {...props} onCodes={setCodes} />;
}

function AddApp({ interviewKey, info, onCodes }: Props & { onCodes: (codes: string[]) => void }) {
  const { busy, problem, run } = useAction();
  const [app, setApp] = useState<Authenticator | null>(null);
  const load = () =>
    run(async () => setApp(await get<Authenticator>(interviewKey, "/account/authenticator")));
  useEffect(() => void load(), []);
  const confirm = () =>
    run(async () => {
      const body = { code: typed("code") };
      onCodes(
        (await post<{ codes: string[] }>(interviewKey, "/account/authenticator", body)).codes,
      );
    });
  return (
    <Step
      info={info}
      title="Add an authenticator app"
      step={2}
      problem={problem}
      onSubmit={() => void (app ? confirm() : load())}
    >
      <p>Open Google Authenticator, Microsoft Authenticator or any similar app, then scan this.</p>
      {app && (
        <>
          <div className="row scan">
            <img src={app.picture} width="180" height="180" alt="Square code to scan" />
            <div className="sp">
              <b>On this phone already?</b>
              <p>
                <a href={app.link}>Open your authenticator app</a>, or type this key into it:
              </p>
              <pre>{app.key.replace(/(.{4})(?=.)/g, "$1 ")}</pre>
            </div>
          </div>
          <SixDigits focus />
        </>
      )}
      <div>
        <button className="b p" disabled={busy}>
          {app || busy ? "Confirm" : "Try Again"}
        </button>
      </div>
    </Step>
  );
}

function BackupCodes({ interviewKey, info, onInfo, codes }: Props & { codes: string[] | null }) {
  const { busy, problem, run } = useAction();
  const [shown, setShown] = useState(codes);
  const [saved, setSaved] = useState(false);
  const [copied, setCopied] = useState(false);
  const make = () =>
    run(async () =>
      setShown((await post<{ codes: string[] }>(interviewKey, "/account/codes")).codes),
    );
  const done = () =>
    run(async () => onInfo(await post<Info>(interviewKey, "/account/codes/saved")));

  if (!shown)
    return (
      <Step
        info={info}
        title="Save your backup codes"
        step={3}
        problem={problem}
        onSubmit={() => void make()}
      >
        <p>You left before saving your codes. We cannot show the old ones, so make new ones.</p>
        <div>
          <button className="b p" disabled={busy}>
            Show New Codes
          </button>
        </div>
      </Step>
    );
  return (
    <Step
      info={info}
      title="Save your backup codes"
      step={3}
      problem={problem}
      onSubmit={() => void done()}
    >
      <p>If you lose your phone, each code signs you in once. We cannot show them again.</p>
      <ul className="codes">
        {shown.map((code) => (
          <li key={code}>{code}</li>
        ))}
      </ul>
      <div>
        <button
          type="button"
          className="b"
          onClick={() =>
            void run(async () => {
              await navigator.clipboard.writeText(shown.join("\n"));
              setCopied(true);
            })
          }
        >
          {copied ? "Copied" : "Copy Codes"}
        </button>
      </div>
      <label className="sw">
        <input
          type="checkbox"
          role="switch"
          checked={saved}
          onChange={(e) => setSaved(e.target.checked)}
        />
        <span>I saved these codes</span>
      </label>
      <div>
        <button className="b p" disabled={!saved || busy}>
          Continue
        </button>
      </div>
    </Step>
  );
}
