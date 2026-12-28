import {
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
  type ButtonHTMLAttributes,
  type ReactNode,
} from "react";
import { explain } from "./api";
import { Icon } from "./parts";

/* Nothing a person presses may look as if nothing happened: a button shows that it is working,
   and a message says what came of it. */

interface Said {
  words: string;
  bad: boolean;
}
let said: Said | null = null;
let timer: ReturnType<typeof setTimeout> | undefined;
const listeners = new Set<() => void>();

function tell(next: Said | null) {
  said = next;
  for (const listener of listeners) listener();
}

/** Says what just happened, for a few seconds. */
export function say(words: string, bad = false) {
  clearTimeout(timer);
  tell({ words, bad });
  timer = setTimeout(() => tell(null), bad ? 8000 : 4000);
}

export function Message() {
  const now = useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => void listeners.delete(listener);
    },
    () => said,
  );
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // Opening it again puts it above a dialog that opened later.
    box.current?.hidePopover();
    if (now) box.current?.showPopover();
  }, [now]);
  return (
    <div ref={box} popover="manual" className={`toast${now?.bad ? " wrong" : ""}`}>
      {now && (
        <>
          <Icon name={now.bad ? "close" : "check"} />
          {now.words}
        </>
      )}
      <span className="hide" role="log">
        {now?.words}
      </span>
    </div>
  );
}

export function useAction() {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  async function run(action: () => Promise<unknown>): Promise<boolean> {
    setBusy(true);
    setProblem(null);
    try {
      await action();
      return true;
    } catch (error) {
      setProblem(explain(error));
      return false;
    } finally {
      setBusy(false);
    }
  }
  return { busy, problem, run };
}

export const Spinner = () => <span className="spin" aria-hidden="true" />;

/** A button that shows when its work is still going on. */
export function Button({
  busy = false,
  doing,
  children,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  busy?: boolean;
  /** What it says meanwhile, such as "Saving". */
  doing?: string;
}) {
  return (
    <button {...rest} disabled={busy || rest.disabled} aria-busy={busy || undefined}>
      {busy && <Spinner />}
      {busy && doing ? doing : children}
    </button>
  );
}

/** A button that does one thing, and says when it is done or why it failed. */
export function Do({
  work,
  done,
  className = "b",
  ...rest
}: {
  work: () => Promise<unknown>;
  done?: string;
  doing: string;
  className?: string;
  disabled?: boolean;
  "aria-label"?: string;
  children: ReactNode;
}) {
  const [busy, setBusy] = useState(false);
  return (
    <Button
      type="button"
      {...rest}
      className={className}
      busy={busy}
      onClick={async () => {
        setBusy(true);
        try {
          await work();
          if (done) say(done);
        } catch (error) {
          say(explain(error), true);
        }
        setBusy(false);
      }}
    />
  );
}

/** The shape of what is coming. It stays unseen when the answer is quick. */
export function Loading({
  rows = 3,
  tall = false,
  as = "",
}: {
  rows?: number;
  tall?: boolean;
  /** A page layout to copy, such as "grid". */
  as?: string;
}) {
  return (
    <div className={`wait ${tall ? "tall" : ""} ${as}`} role="status" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => (
        <i key={i} />
      ))}
    </div>
  );
}
