import {
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
  type AnchorHTMLAttributes,
  type ReactNode,
} from "react";
import { useAction } from "../Account";
import { Icon } from "../parts";
import { noticeSignOut } from "./client";

const MOVED = "pevok:moved";

export function go(path: string, replace = false) {
  history[replace ? "replaceState" : "pushState"](null, "", path);
  dispatchEvent(new Event(MOVED));
  document.querySelector("main")?.scrollTo(0, 0);
}

export const usePath = () =>
  useSyncExternalStore(
    (changed) => {
      addEventListener("popstate", changed);
      addEventListener(MOVED, changed);
      return () => {
        removeEventListener("popstate", changed);
        removeEventListener(MOVED, changed);
      };
    },
    () => location.pathname,
  );

/** A real link, so opening it in a new tab still works. */
export function Link({
  href,
  ...rest
}: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) {
  return (
    <a
      href={href}
      {...rest}
      onClick={(event) => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        go(href);
      }}
    />
  );
}

export function Dialog({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const box = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    box.current?.showModal();
  }, []);
  return (
    <dialog ref={box} onClose={onClose} aria-label={title}>
      <div className="stack">
        <div className="row">
          <h2 className="sp">{title}</h2>
          <button className="b g i" aria-label="Close" onClick={() => box.current?.close()}>
            <Icon name="close" />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}

export function Problem({ text }: { text: string | null }) {
  return <div role="alert">{text && <p className="bad">{text}</p>}</div>;
}

/** A button that does one thing and says so if it fails. */
export function useRun() {
  const { busy, problem, run } = useAction();
  return {
    busy,
    problem,
    run: (work: () => Promise<unknown>) =>
      run(async () => void (await work().catch(noticeSignOut))),
  };
}

/** Links are private: anyone who has one can open the first page. */
export function PrivateLink({ link, name }: { link: string; name: string }) {
  const { busy, problem, run } = useAction();
  const [copied, setCopied] = useState(false);
  const local = /^https?:\/\/(127\.0\.0\.1|localhost)[:/]/.test(link);
  return (
    <>
      <p>
        Send this to {name} yourself, only to their own email. The first person to open it creates
        the account. We cannot show it again.
      </p>
      <label>
        Private link
        <input readOnly value={link} onFocus={(event) => event.target.select()} />
      </label>
      {local && (
        <p className="s">
          This link only works on this computer. To invite people elsewhere, share Pevok on a public
          address first.
        </p>
      )}
      <Problem text={problem} />
      <div>
        <button
          className="b p"
          disabled={busy}
          onClick={() =>
            void run(async () => {
              await navigator.clipboard.writeText(link);
              setCopied(true);
            })
          }
        >
          {copied ? "Copied" : "Copy Link"}
        </button>
      </div>
    </>
  );
}

export function DaysOpen() {
  return (
    <label>
      The link works for
      <select name="days" defaultValue="7">
        {[1, 3, 7, 14, 30].map((days) => (
          <option key={days} value={days}>
            {days === 1 ? "1 day" : `${days} days`}
          </option>
        ))}
      </select>
    </label>
  );
}
