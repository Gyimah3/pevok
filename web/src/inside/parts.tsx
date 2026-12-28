import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  useSyncExternalStore,
  type AnchorHTMLAttributes,
  type ComponentProps,
  type ReactNode,
} from "react";
import { Do as PlainDo, useAction } from "../feedback";
import { Icon, type IconName } from "../parts";
import { noticeSignOut } from "./load";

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
        <div className="row title">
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

/** What this page is called and what it is for, once. */
export const Head = ({
  title,
  about,
  children,
}: {
  title: string;
  about?: ReactNode;
  /** Beside the title. */
  children?: ReactNode;
}) => (
  <div className="head">
    <div>
      <h1>{title}</h1>
      {about && <p>{about}</p>}
    </div>
    {children}
  </div>
);

export function Page({
  from,
  title,
  about,
  beside,
  actions,
  className = "",
  children,
}: {
  /** The list this page belongs to. Only then there is a bar with the way back. */
  from?: readonly [name: string, href: string];
  /** Empty while it is still loading. */
  title?: string;
  about?: ReactNode;
  beside?: ReactNode;
  /** What to press next. In the bar it stays in sight, and on a phone it always does. */
  actions?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  const next = actions && <div className="acts">{actions}</div>;
  return (
    <>
      {from && (
        <div className="crumbs">
          <nav aria-label="Where you are">
            <Link href={from[1]}>{from[0]}</Link>
            {title && (
              <>
                <s aria-hidden="true">/</s>
                <b aria-current="page">{title}</b>
              </>
            )}
          </nav>
          {next}
        </div>
      )}
      <div className={`page ${className}`}>
        {title && (
          <Head title={title} about={about}>
            {beside}
            {!from && next}
          </Head>
        )}
        {children}
      </div>
    </>
  );
}

/** A titled part of a page. The title stands outside the box. */
export const Section = ({
  title,
  about,
  side,
  className = "",
  children,
}: {
  title: string;
  /** A quiet line below the box. */
  about?: ReactNode;
  /** Buttons beside the title. */
  side?: ReactNode;
  className?: string;
  children: ReactNode;
}) => (
  <section className={`sec ${className}`}>
    <div className="top">
      <h2>{title}</h2>
      {side}
    </div>
    {children}
    {about && <p className="s">{about}</p>}
  </section>
);

/** Says that a list is empty, and what to do about it. */
export const None = ({
  title,
  about,
  children,
}: {
  title: string;
  about?: ReactNode;
  children?: ReactNode;
}) => (
  <div className="card none">
    <h2>{title}</h2>
    {about && <p>{about}</p>}
    {children}
  </div>
);

/** A page that has another address now. */
export function Moved({ to }: { to: string }) {
  useLayoutEffect(() => go(to, true), [to]);
  return null;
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
  /** `full` is as wide as a phone. `icons` shows the names only to screen readers. */
  look?: "chips" | "seg" | "seg full" | "seg icons";
}) {
  return (
    <div className={look} role="group" aria-label={label}>
      {options.map(([key, name, icon]) => (
        <button
          key={key}
          type="button"
          className={look === "chips" ? "chip" : undefined}
          aria-pressed={key === value}
          aria-label={look === "seg icons" ? String(name) : undefined}
          title={look === "seg icons" ? String(name) : undefined}
          onClick={() => onChange(key)}
        >
          {icon && <Icon name={icon} />}
          {look !== "seg icons" && name}
        </button>
      ))}
    </div>
  );
}

/** What someone typed, once they pause, so every letter is not a request. */
export function useSettled(words: string): string {
  const [settled, setSettled] = useState(words);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(words), 250);
    return () => clearTimeout(timer);
  }, [words]);
  return settled;
}

export function Find({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (words: string) => void;
}) {
  return (
    <div className="find">
      <Icon name="find" />
      <input
        type="search"
        aria-label={label}
        placeholder={label}
        value={value}
        maxLength={200}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  );
}

/** A list to filter by. It lights up while it hides something. */
export function Pickr({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: readonly (readonly [value: string, name: string])[];
  onChange: (value: string) => void;
}) {
  return (
    <div className="pickr">
      <select
        aria-label={label}
        className={value === options[0]?.[0] ? undefined : "set"}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        {options.map(([key, name]) => (
          <option key={key} value={key}>
            {name}
          </option>
        ))}
      </select>
    </div>
  );
}

/** Older rows, one page at a time. */
export function Pages({
  after,
  next,
  onMove,
}: {
  after: string;
  next: string | null;
  onMove: (after: string) => void;
}) {
  if (!after && !next) return null;
  return (
    <div className="row">
      {after && (
        <button className="b" onClick={() => onMove("")}>
          Back to Newest
        </button>
      )}
      {next && (
        <button className="b" onClick={() => onMove(`?after=${encodeURIComponent(next)}`)}>
          Show Older
        </button>
      )}
    </div>
  );
}
