import { Password, Step, typed } from "../Account";
import { Button, useAction } from "../feedback";
import { Link } from "../inside/parts";
import { api, type Me } from "./client";
import { hasGuestAnswer } from "./Guest";

export function Join({ onDone }: { onDone: (me: Me) => void }) {
  const { busy, problem, run } = useAction();
  const kept = hasGuestAnswer();
  const join = () =>
    run(async () =>
      onDone(
        await api.post<Me>("/account", {
          name: typed("name"),
          email: typed("email"),
          password: typed("password"),
        }),
      ),
    );
  return (
    <Step
      above="Practice"
      title="Create your account"
      why={
        kept
          ? "It keeps the answer you just wrote. Employers do not see it."
          : "It keeps your answers for next time. Employers do not see them."
      }
      problem={problem}
      onSubmit={() => void join()}
      after={
        <p className="alt">
          Have an account? <Link href="/practice/sign-in">Sign In</Link>
        </p>
      }
    >
      <div className="field">
        <label htmlFor="name">Your name</label>
        <input id="name" name="name" autoComplete="name" maxLength={100} autoFocus required />
      </div>
      <Password email={null} isNew first={false} />
      <div className="stack tight">
        <Button className="b p" busy={busy} doing="Creating your account">
          Create Account
        </Button>
        {!kept && (
          <Link className="b g" href="/practice/try">
            Try One Question First
          </Link>
        )}
      </div>
    </Step>
  );
}
