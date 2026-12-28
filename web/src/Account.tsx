import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { explain, type Api, type Authenticator, type Who } from "./api";

interface Props<W extends Who> {
  api: Api;
  who: W;
  /** Small words over the title. */
  above: string;
  why: string;
  /** What to do after losing the password or the phone. */
  lost: string;
  onChange: (who: W) => void;
}

/** Shows whichever account step is next, or nothing to do when there is none. */
export function Account<W extends Who>(props: Props<W>) {
  const { who } = props;
  if (who.account === "none" && who.email) return <Create {...props} />;
  if (!who.signed_in) return <SignIn {...props} />;
  return <Protect {...props} />;
}

export function useAction() {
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
  above,
  title,
  step,
  problem,
  onSubmit,
  children,
}: {
  above: string;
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
          <p className="m">{above}</p>
          <h1>{title}</h1>
          {step && <p className="m step">Step {step} of 3</p>}
        </div>
        {children}
        <div role="alert">{problem && <p className="bad">{problem}</p>}</div>
      </form>
    </main>
  );
}

function Password({ email, isNew }: { email: string | null; isNew: boolean }) {
  const [shown, setShown] = useState(false);
  return (
    <>
      <label>
        Email
        <input
          type="email"
          name="email"
          autoComplete="username"
          defaultValue={email ?? ""}
          readOnly={email !== null}
          autoFocus={email === null}
          required
        />
      </label>
      <div>
        <label>
          Password
          <input
            type={shown ? "text" : "password"}
            name="password"
            autoComplete={isNew ? "new-password" : "current-password"}
            autoFocus={email !== null}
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

function SixDigits({ focus = false, optional = false }) {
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
        required={!optional}
      />
    </label>
  );
}

const typed = (name: string) =>
  document.querySelector<HTMLInputElement>(`input[name=${name}]`)?.value ?? "";

function Create<W extends Who>({ api, who, above, why, onChange }: Props<W>) {
  const { busy, problem, run } = useAction();
  const create = () =>
    run(async () => onChange(await api.post<W>("/account", { password: typed("password") })));
  return (
    <Step
      above={above}
      title="Create your account"
      step={1}
      problem={problem}
      onSubmit={() => void create()}
    >
      <p>{why}</p>
      <Password email={who.email} isNew />
      <div>
        <button className="b p" disabled={busy}>
          Continue
        </button>
      </div>
    </Step>
  );
}

function SignIn<W extends Who>({ api, who, above, lost, onChange }: Props<W>) {
  const { busy, problem, run } = useAction();
  const [backup, setBackup] = useState(false);
  // Someone who left before adding the app has only a password so far.
  const needsCode = who.account !== "authenticator";
  // Before signing in we do not know the account, so the server says what is missing.
  const unknown = who.email === null;
  const signIn = () =>
    run(async () =>
      onChange(
        await api.post<W>("/account/sign-in", {
          email: typed("email"),
          password: typed("password"),
          code: typed("code"),
          backup_code: typed("backup"),
        }),
      ),
    );
  return (
    <Step
      above={above}
      title="Sign in to continue"
      problem={problem}
      onSubmit={() => void signIn()}
    >
      <Password email={who.email} isNew={false} />
      {needsCode &&
        (backup ? (
          <label>
            Backup code
            <input className="code" name="backup" autoComplete="off" maxLength={20} required />
          </label>
        ) : (
          <SixDigits optional={unknown} />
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
        {unknown && "Leave the code empty if you have not added an app yet. "}
        Lost your password, or your phone and your codes? {lost}
      </p>
    </Step>
  );
}

/** The app and then the backup codes, which arrive together with the first right code. */
function Protect<W extends Who>(props: Props<W>) {
  const [codes, setCodes] = useState<string[] | null>(null);
  if (codes || props.who.account === "codes") return <BackupCodes {...props} codes={codes} />;
  return <AddApp {...props} onCodes={setCodes} />;
}

function AddApp<W extends Who>({
  api,
  above,
  onCodes,
}: Props<W> & { onCodes: (codes: string[]) => void }) {
  const { busy, problem, run } = useAction();
  const [app, setApp] = useState<Authenticator | null>(null);
  const load = () =>
    run(async () => setApp(await api.get<Authenticator>("/account/authenticator")));
  useEffect(() => void load(), []);
  const confirm = () =>
    run(async () => {
      const body = { code: typed("code") };
      onCodes((await api.post<{ codes: string[] }>("/account/authenticator", body)).codes);
    });
  return (
    <Step
      above={above}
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

function BackupCodes<W extends Who>({
  api,
  above,
  onChange,
  codes,
}: Props<W> & { codes: string[] | null }) {
  const { busy, problem, run } = useAction();
  const [shown, setShown] = useState(codes);
  const [saved, setSaved] = useState(false);
  const [copied, setCopied] = useState(false);
  const make = () =>
    run(async () => setShown((await api.post<{ codes: string[] }>("/account/codes")).codes));
  const done = () => run(async () => onChange(await api.post<W>("/account/codes/saved")));

  if (!shown)
    return (
      <Step
        above={above}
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
      above={above}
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
