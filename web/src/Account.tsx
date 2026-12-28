import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { explain, saveFile, type Api, type Authenticator, type Who } from "./api";
import { Icon, Panel, Top, type Path } from "./parts";

interface Props<W extends Who> {
  api: Api;
  who: W;
  /** Beside the logo: what this is for. */
  above: string;
  path: Path;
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

const STAGES = ["Password", "Phone app", "Backup codes"];

function Step({
  above,
  path,
  title,
  why,
  step,
  problem,
  onSubmit,
  children,
}: {
  above: string;
  path: Path;
  title: string;
  why?: string;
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
    <div className="split">
      <main className="solo">
        <Top about={above} />
        <form onSubmit={submit}>
          <div>
            {step && (
              <ol className="stages" aria-label={`Step ${step} of ${STAGES.length}`}>
                {STAGES.map((name, i) => (
                  <li
                    key={name}
                    className={i + 1 < step ? "done" : undefined}
                    aria-current={i + 1 === step ? "step" : undefined}
                  >
                    {name}
                  </li>
                ))}
              </ol>
            )}
            <h1>{title}</h1>
            {why && <p className="m">{why}</p>}
          </div>
          {children}
          <div role="alert">{problem && <p className="bad">{problem}</p>}</div>
        </form>
      </main>
      <Panel path={path} hasAccount={!step} />
    </div>
  );
}

const SHORTEST = 12;

function Password({ email, isNew }: { email: string | null; isNew: boolean }) {
  const [shown, setShown] = useState(false);
  const [length, setLength] = useState(0);
  const enough = length >= SHORTEST;
  return (
    <>
      {email === null ? (
        <div className="field">
          <label htmlFor="email">Email</label>
          <input id="email" type="email" name="email" autoComplete="username" autoFocus required />
        </div>
      ) : (
        // Still a real field, so password managers save the right name.
        <div className="identity">
          <div>
            <label htmlFor="email">Email</label>
            <input
              id="email"
              type="email"
              name="email"
              autoComplete="username"
              defaultValue={email}
              readOnly
            />
          </div>
          <Icon name="lock" />
        </div>
      )}
      <div className="field">
        <label htmlFor="password">Password</label>
        <div className="secret">
          <input
            id="password"
            type={shown ? "text" : "password"}
            name="password"
            autoComplete={isNew ? "new-password" : "current-password"}
            autoFocus={email !== null}
            aria-describedby={isNew ? "rule" : undefined}
            onChange={(e) => setLength(e.target.value.length)}
            required
            minLength={isNew ? SHORTEST : undefined}
            maxLength={200}
          />
          <button
            type="button"
            className="b g i"
            aria-label={shown ? "Hide password" : "Show password"}
            onClick={() => setShown(!shown)}
          >
            <Icon name={shown ? "hidden" : "eye"} />
          </button>
        </div>
        {isNew && (
          <small id="rule" className={enough ? "ok" : undefined}>
            {enough && <Icon name="check" />}
            {enough
              ? "Long enough"
              : length
                ? `${SHORTEST - length} more to go`
                : `At least ${SHORTEST} characters. A few random words work well.`}
          </small>
        )}
      </div>
    </>
  );
}

function SixDigits({
  label,
  focus = false,
  optional = false,
  hint,
}: {
  label: string;
  focus?: boolean;
  optional?: boolean;
  hint?: string;
}) {
  return (
    <div className="field">
      <label htmlFor="code">{label}</label>
      <div className="digits">
        <input
          id="code"
          name="code"
          inputMode="numeric"
          autoComplete="one-time-code"
          pattern="[0-9]{6}"
          title="6 digits"
          autoFocus={focus}
          required={!optional}
          onChange={(e) => {
            // Apps show "123 456", so people paste it with a space.
            e.target.value = e.target.value.replace(/\D/g, "").slice(0, 6);
          }}
        />
      </div>
      {hint && <small>{hint}</small>}
    </div>
  );
}

const typed = (name: string) =>
  document.querySelector<HTMLInputElement>(`input[name=${name}]`)?.value ?? "";

function Create<W extends Who>({ api, who, above, path, why, onChange }: Props<W>) {
  const { busy, problem, run } = useAction();
  const create = () =>
    run(async () => onChange(await api.post<W>("/account", { password: typed("password") })));
  return (
    <Step
      above={above}
      path={path}
      title="Create your account"
      why={why}
      step={1}
      problem={problem}
      onSubmit={() => void create()}
    >
      <Password email={who.email} isNew />
      <div>
        <button className="b p" disabled={busy}>
          Continue
        </button>
      </div>
    </Step>
  );
}

function SignIn<W extends Who>({ api, who, above, path, lost, onChange }: Props<W>) {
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
      path={path}
      title="Sign in to continue"
      problem={problem}
      onSubmit={() => void signIn()}
    >
      <Password email={who.email} isNew={false} />
      {needsCode &&
        (backup ? (
          <div className="field">
            <label htmlFor="backup">Backup code</label>
            <input id="backup" name="backup" autoComplete="off" maxLength={20} required />
          </div>
        ) : (
          <SixDigits
            label="6-digit code from your phone app"
            optional={unknown}
            hint={unknown ? "No app yet? Leave this empty." : undefined}
          />
        ))}
      <div className="stack">
        <button className="b p" disabled={busy}>
          Sign In
        </button>
        {needsCode && (
          <button type="button" className="b g" onClick={() => setBackup(!backup)}>
            {backup ? "Use the App Instead" : "Use a Backup Code"}
          </button>
        )}
      </div>
      <details>
        <summary>Cannot sign in?</summary>
        <p>
          Lost your phone? Use one of your backup codes. Lost your password, or the codes too?{" "}
          {lost}
        </p>
      </details>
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
  path,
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
      path={path}
      title="Add an authenticator app"
      why="It makes a new code every 30 seconds, so a stolen password is not enough. Google Authenticator and Microsoft Authenticator are both free."
      step={2}
      problem={problem}
      onSubmit={() => void (app ? confirm() : load())}
    >
      {app && (
        <ol className="do">
          <li>
            <b>1. Scan this with the app</b>
            <div className="scan">
              <img src={app.picture} width="168" height="168" alt="Square code to scan" />
              <div>
                <span>Cannot scan? Type this key into the app:</span>
                <pre>{app.key.replace(/(.{4})(?=.)/g, "$1 ")}</pre>
                <a className="b" href={app.link}>
                  Open App on This Device
                </a>
              </div>
            </div>
          </li>
          <li>
            <SixDigits label="2. Type the 6-digit code it shows" focus />
          </li>
        </ol>
      )}
      <button className="b p" disabled={busy}>
        {app || busy ? "Confirm" : "Try Again"}
      </button>
    </Step>
  );
}

function BackupCodes<W extends Who>({
  api,
  above,
  path,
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
        path={path}
        title="Save your backup codes"
        why="You left before saving your codes. We cannot show the old ones, so make new ones."
        step={3}
        problem={problem}
        onSubmit={() => void make()}
      >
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
      path={path}
      title="Save your backup codes"
      why="If you lose your phone, each code signs you in once. We cannot show them again."
      step={3}
      problem={problem}
      onSubmit={() => void done()}
    >
      <ul className="codes">
        {shown.map((code) => (
          <li key={code}>{code}</li>
        ))}
      </ul>
      <div className="pair">
        <button
          type="button"
          className="b"
          onClick={() => saveFile("pevok-backup-codes.txt", shown.join("\n") + "\n", "text/plain")}
        >
          Download
        </button>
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
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <label className="sw">
        <input
          type="checkbox"
          className="tick"
          checked={saved}
          onChange={(e) => setSaved(e.target.checked)}
        />
        <span>I saved these codes somewhere safe</span>
      </label>
      <div>
        <button className="b p" disabled={!saved || busy}>
          Continue
        </button>
      </div>
    </Step>
  );
}
