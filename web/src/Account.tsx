import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { saveFile, type Api, type Authenticator, type Who } from "./api";
import { MadeWith, Top } from "./brand";
import { Button, Do, Loading, say, useAction } from "./feedback";
import { Icon } from "./parts";

interface Props<W extends Who> {
  api: Api;
  who: W;
  /** Beside the logo: what this is for. */
  above: string;
  why: string;
  /** What to do after losing the password or the phone. */
  lost: string;
  /** Another way in, below the sign-in. */
  other?: ReactNode;
  onChange: (who: W) => void;
}

/** Shows whichever account step is next, or nothing to do when there is none. */
export function Account<W extends Who>(props: Props<W>) {
  const { who } = props;
  if (who.account === "none" && who.email) return <Create {...props} />;
  if (!who.signed_in) return <SignIn {...props} />;
  return <Protect {...props} />;
}

const STAGES = ["Password", "Phone app", "Backup codes"];

export function Step({
  above,
  title,
  why,
  step,
  problem,
  onSubmit,
  after,
  children,
}: {
  above: string;
  title: string;
  why?: string;
  step?: number;
  problem: string | null;
  onSubmit: () => void;
  /** Below everything, even below a problem. */
  after?: ReactNode;
  children: ReactNode;
}) {
  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit();
  }
  return (
    <main className="solo sky">
      <Top about={above} />
      <form className="acc" onSubmit={submit}>
        <div className="hd">
          {step && (
            <ol className="st" aria-label={`Step ${step} of ${STAGES.length}`}>
              {STAGES.map((name, i) => (
                <li
                  key={name}
                  className={i + 1 < step ? "tag did" : "tag"}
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
        <div className="card">
          {children}
          <div role="alert">{problem && <p className="bad">{problem}</p>}</div>
          {after}
        </div>
      </form>
      <MadeWith />
    </main>
  );
}

const SHORTEST = 12;

export function Password({
  email,
  isNew,
  first = true,
}: {
  email: string | null;
  isNew: boolean;
  /** Whether nothing stands above it, so typing starts here. */
  first?: boolean;
}) {
  const [shown, setShown] = useState(false);
  const [length, setLength] = useState(0);
  const [refused, setRefused] = useState(false);
  const enough = length >= SHORTEST;
  return (
    <>
      {email === null ? (
        <div className="field">
          <label htmlFor="email">Email</label>
          <input
            id="email"
            type="email"
            name="email"
            autoComplete="username"
            autoFocus={first}
            required
          />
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
            onInvalid={(e) => {
              // Our own words below the field, instead of the browser's bubble over the button.
              if (!isNew) return;
              e.preventDefault();
              e.currentTarget.focus();
              setRefused(true);
            }}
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
          <small id="rule" role="status" className={enough ? "ok" : refused ? "bad" : undefined}>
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

export function SixDigits({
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

export const typed = (name: string) =>
  document.querySelector<HTMLInputElement>(`input[name=${name}]`)?.value ?? "";

function Create<W extends Who>({ api, who, above, why, onChange }: Props<W>) {
  const { busy, problem, run } = useAction();
  const create = () =>
    run(async () => onChange(await api.post<W>("/account", { password: typed("password") })));
  return (
    <Step
      above={above}
      title="Create your account"
      why={why}
      step={1}
      problem={problem}
      onSubmit={() => void create()}
    >
      <Password email={who.email} isNew />
      <div>
        <Button className="b p" busy={busy} doing="Creating your account">
          Continue
        </Button>
      </div>
    </Step>
  );
}

function SignIn<W extends Who>({ api, who, above, lost, other, onChange }: Props<W>) {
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
      after={
        <>
          {other}
          <details>
            <summary className="sign-in-help">
              Cannot sign in?
              <Icon name="chevron" />
            </summary>
            <p>
              Lost your phone? Use one of your backup codes. Lost your password, or the codes too?{" "}
              {lost}
            </p>
          </details>
        </>
      }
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
        <Button className="b p" busy={busy} doing="Signing in">
          Sign In
        </Button>
        {needsCode && (
          <button type="button" className="b g" onClick={() => setBackup(!backup)}>
            {backup ? "Use the App Instead" : "Use a Backup Code"}
          </button>
        )}
      </div>
    </Step>
  );
}

/** The square code for an authenticator app, and the same thing as words. */
export function Scan({ app }: { app: Authenticator }) {
  return (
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
  );
}

export function Codes({ codes }: { codes: string[] }) {
  const words = codes.join("\n");
  return (
    <>
      <ul className="codes">
        {codes.map((code) => (
          <li key={code}>{code}</li>
        ))}
      </ul>
      <div className="pair">
        <button
          type="button"
          className="b"
          onClick={() => {
            saveFile("pevok-backup-codes.txt", words + "\n", "text/plain");
            say("Codes downloaded");
          }}
        >
          Download
        </button>
        <Do work={() => navigator.clipboard.writeText(words)} done="Codes copied" doing="Copying">
          Copy
        </Do>
      </div>
    </>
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
      why="It makes a new code every 30 seconds, so a stolen password is not enough. Google Authenticator and Microsoft Authenticator are both free."
      step={2}
      problem={problem}
      onSubmit={() => void (app ? confirm() : load())}
    >
      {app && (
        <ol className="do">
          <li>
            <b>1. Scan this with the app</b>
            <Scan app={app} />
          </li>
          <li>
            <SixDigits label="2. Type the 6-digit code it shows" focus />
          </li>
        </ol>
      )}
      {!app && busy && <Loading />}
      <Button className="b p" busy={busy && app !== null} disabled={busy} doing="Checking the code">
        {app || busy ? "Confirm" : "Try Again"}
      </Button>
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
  const make = () =>
    run(async () => setShown((await api.post<{ codes: string[] }>("/account/codes")).codes));
  const done = () => run(async () => onChange(await api.post<W>("/account/codes/saved")));

  if (!shown)
    return (
      <Step
        above={above}
        title="Save your backup codes"
        why="You left before saving your codes. We cannot show the old ones, so make new ones."
        step={3}
        problem={problem}
        onSubmit={() => void make()}
      >
        <div>
          <Button className="b p" busy={busy} doing="Making new codes">
            Show New Codes
          </Button>
        </div>
      </Step>
    );
  return (
    <Step
      above={above}
      title="Save your backup codes"
      why="If you lose your phone, each code signs you in once. We cannot show them again."
      step={3}
      problem={problem}
      onSubmit={() => void done()}
    >
      <Codes codes={shown} />
      <label className="ck">
        <input type="checkbox" checked={saved} onChange={(e) => setSaved(e.target.checked)} />
        <span>I saved these codes somewhere safe</span>
      </label>
      <div>
        <Button className="b p" busy={busy} disabled={!saved} doing="Opening">
          Continue
        </Button>
      </div>
    </Step>
  );
}
