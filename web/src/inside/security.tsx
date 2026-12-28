import { createContext, useContext, useState, type FormEvent, type ReactNode } from "react";
import { Codes, Scan, SixDigits } from "../Account";
import type { Api, Authenticator } from "../api";
import { Button, Loading, say } from "../feedback";
import { dayOf, loader } from "./load";
import { Dialog, Do, Problem, useRun } from "./parts";
import { Group, Line } from "./settings";

type Asking = "password" | "phone" | "codes" | null;

interface Security {
  /** Whether signing in needs an authenticator app. */
  phone: boolean;
  codes_left: number;
  devices: { device: string; since: string; here: boolean }[];
}

/** One side's requests, for the dialogs below. */
const Requests = createContext<Api | null>(null);
const useApi = () => useContext(Requests)!;

export function SignInSettings({ api }: { api: Api }) {
  const [useLoad] = useState(() => loader(api));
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
    <Requests value={api}>
      <Group title="Password">
        <Line about="Use at least 12 characters.">{button("password", "Change Password")}</Line>
      </Group>
      <Group title="Authenticator app">
        {data.phone ? (
          <>
            <Line name="Phone app" about="Makes a new code every 30 seconds">
              {button("phone", "Move to New Phone")}
            </Line>
            <Line name="Backup codes" about={`${data.codes_left} left. Each one works once`}>
              {button("codes", "Make New Codes")}
            </Line>
          </>
        ) : (
          <Line name="Phone app" about="Off. With it, a stolen password is not enough">
            {button("phone", "Add Phone App")}
          </Line>
        )}
      </Group>
      <Group
        title="Signed-in devices"
        side={
          data.devices.length > 1 && (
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
          )
        }
      >
        {data.devices.map((d, i) => (
          <Line key={i} name={d.device || "Unknown browser"} about={`Since ${dayOf(d.since)}`}>
            {d.here && <span className="tag mo">This one</span>}
          </Line>
        ))}
      </Group>
      {asking === "password" && <ChangePassword phone={data.phone} onClose={close} />}
      {asking === "codes" && <NewCodes onClose={close} />}
      {asking === "phone" && <NewPhone first={!data.phone} onClose={close} />}
    </Requests>
  );
}

type Proof = { password: string; code: string; backup_code: string };

/** Asks who it is again, because an open laptop is not proof. */
export function Prove({
  children,
  phone = true,
  danger = false,
  button,
  doing,
  onSend,
}: {
  children?: ReactNode;
  /** Whether this account has an authenticator app. */
  phone?: boolean;
  /** Whether it deletes something. */
  danger?: boolean;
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
      {!phone ? null : backup ? (
        <label className="f">
          Backup code
          <input name="backup" autoComplete="off" maxLength={20} required />
        </label>
      ) : (
        <SixDigits label="6-digit code from your phone app" />
      )}
      <Problem text={problem} />
      <div className="row">
        <Button className={danger ? "b danger" : "b p"} busy={busy} doing={doing}>
          {button}
        </Button>
        {phone && (
          <button type="button" className="b g" onClick={() => setBackup(!backup)}>
            {backup ? "Use the App Instead" : "Use a Backup Code"}
          </button>
        )}
      </div>
    </form>
  );
}

function ChangePassword({ phone, onClose }: { phone: boolean; onClose: () => void }) {
  const api = useApi();
  return (
    <Dialog title="Change your password" onClose={onClose}>
      <p>Every other device is signed out.</p>
      <Prove
        phone={phone}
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

function Save({
  codes,
  first = false,
  onClose,
}: {
  codes: string[];
  first?: boolean;
  onClose: () => void;
}) {
  return (
    <>
      <p>
        {first
          ? "If you lose your phone, each code signs you in once."
          : "Your old codes no longer work."}{" "}
        We cannot show these again.
      </p>
      <Codes codes={codes} />
      <button className="b p" onClick={onClose}>
        I Saved Them
      </button>
    </>
  );
}

function NewCodes({ onClose }: { onClose: () => void }) {
  const api = useApi();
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

function NewPhone({ first, onClose }: { first: boolean; onClose: () => void }) {
  const api = useApi();
  const { busy, problem, run } = useRun();
  // Reading the settings again meanwhile must not change the words halfway.
  const [isFirst] = useState(first);
  const [app, setApp] = useState<Authenticator | null>(null);
  const [codes, setCodes] = useState<string[] | null>(null);
  if (codes)
    return (
      <Dialog title={isFirst ? "Save your backup codes" : "Save your new codes"} onClose={onClose}>
        <Save codes={codes} first={isFirst} onClose={onClose} />
      </Dialog>
    );
  return (
    <Dialog title={isFirst ? "Add a phone app" : "Move to a new phone"} onClose={onClose}>
      {app ? (
        <form
          className="stack"
          onSubmit={(event) => {
            event.preventDefault();
            const code = new FormData(event.currentTarget).get("code");
            void run(async () => {
              const made = await api.post<{ codes: string[] }>("/account/phone/confirm", { code });
              setCodes(made.codes);
              say(isFirst ? "Phone app added" : "Your new phone is ready");
            });
          }}
        >
          <p>
            {isFirst
              ? "Scan this with an authenticator app. Google Authenticator and Microsoft Authenticator are both free."
              : "Scan this with the app on your new phone. The old one works until you finish."}
          </p>
          <Scan app={app} />
          <SixDigits
            label={isFirst ? "6-digit code it shows" : "6-digit code from the new phone"}
            focus
          />
          <Problem text={problem} />
          <div>
            <Button className="b p" busy={busy} doing="Checking the code">
              Confirm
            </Button>
          </div>
        </form>
      ) : (
        <Prove
          phone={!isFirst}
          button="Continue"
          doing="Checking"
          onSend={async (proof) => setApp(await api.post<Authenticator>("/account/phone", proof))}
        />
      )}
    </Dialog>
  );
}
