import {
  useEffect,
  useRef,
  useSyncExternalStore,
  Fragment,
  type AnchorHTMLAttributes,
  type ComponentProps,
  type ReactNode,
} from "react";
import { Do as PlainDo, useAction } from "../feedback";
import { Icon, type IconName } from "../parts";
import { noticeSignOut } from "./client";

const MOVED = "pevok:moved";

export function go(path: string, replace = false) {
  history[replace ? "replaceState" : "pushState"](null, "", path);
  dispatchEvent(new Event(MOVED));
  scrollTo(0, 0);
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
    run: (work: () => Promise<unknown>) => run(() => work().catch(noticeSignOut)),
  };
}

export const Do = ({ work, ...rest }: ComponentProps<typeof PlainDo>) => (
  <PlainDo {...rest} work={() => work().catch(noticeSignOut)} />
);

/** Where this page is, above everything on it. */
export function Page({
  path,
  className = "",
  children,
}: {
  path: [name: string, href?: string][];
  className?: string;
  children: ReactNode;
}) {
  return (
    <>
      <nav className="crumbs" aria-label="Where you are">
        {path.map(([name, href], i) => (
          <Fragment key={i}>
            {i > 0 && <s aria-hidden="true">/</s>}
            {href ? <Link href={href}>{name}</Link> : <b aria-current="page">{name}</b>}
          </Fragment>
        ))}
      </nav>
      <div className={`page ${className}`}>{children}</div>
    </>
  );
}

/** A few choices side by side, one of them chosen. */
export function Choices<T extends string | number>({
  label,
  options,
  value,
  onChange,
  look = "chips",
}: {
  label: string;
  options: readonly (readonly [value: T, name: ReactNode, icon?: IconName])[];
  value: T;
  onChange: (value: T) => void;
  look?: "chips" | "seg" | "view";
}) {
  return (
    <div className={look} role="group" aria-label={label}>
      {options.map(([key, name, icon]) => (
        <button
          key={key}
          type="button"
          className={look === "chips" ? "chip" : undefined}
          aria-pressed={key === value}
          aria-label={look === "view" ? String(name) : undefined}
          title={look === "view" ? String(name) : undefined}
          onClick={() => onChange(key)}
        >
          {icon && <Icon name={icon} />}
          {look !== "view" && name}
        </button>
      ))}
    </div>
  );
}

/** Links are private: anyone who has one can open the first page. */
export function PrivateLink({ link, name }: { link: string; name: string }) {
  const local = /^https?:\/\/(127\.0\.0\.1|localhost)[:/]/.test(link);
  return (
    <>
      <p>
        Send this to {name} yourself, only to their own email. The first person to open it creates
        the account. We cannot show it again.
      </p>
      <label className="f">
        Private link
        <input readOnly value={link} onFocus={(event) => event.target.select()} />
      </label>
      {local && (
        <p className="s">
          This link only works on this computer. To invite people elsewhere, share Pevok on a public
          address first.
        </p>
      )}
      <div>
        <Do
          className="b p"
          work={() => navigator.clipboard.writeText(link)}
          done={`Link copied. Send it to ${name}`}
          doing="Copying"
        >
          Copy Link
        </Do>
      </div>
    </>
  );
}

export function DaysOpen() {
  return (
    <label className="f">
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
