import { useEffect, useRef, useState, type ComponentProps, type ReactNode } from "react";
import type { Api } from "../api";
import { Button, say } from "../feedback";
import { readTheme, setTheme, type Theme } from "../theme";
import { Icon, type IconName } from "../parts";
import { Choices, Link, Page, Problem, useRun } from "./parts";

export function ThemeChoice() {
  const [theme, setNow] = useState(readTheme);
  return (
    <Choices<Theme>
      label="Theme"
      look="seg"
      options={[
        ["light", "Light"],
        ["dark", "Dark"],
        ["system", "System"],
      ]}
      value={theme}
      onChange={(next) => {
        setTheme(next);
        setNow(next);
      }}
    />
  );
}

export const Group = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="card box setc">
    <h2>{title}</h2>
    {children}
  </section>
);

export const Line = ({
  name,
  about,
  children,
}: {
  name: string;
  about?: ReactNode;
  children?: ReactNode;
}) => (
  <div className="swr">
    <span>
      <b>{name}</b>
      {about && <small>{about}</small>}
    </span>
    {children}
  </div>
);

/** One field with its own Save. */
export function Words({
  name,
  value,
  onSave,
  ...rest
}: Omit<ComponentProps<"input">, "value"> & {
  name: string;
  value: string;
  onSave: (value: string) => Promise<unknown>;
}) {
  const { busy, problem, run } = useRun();
  const [words, setWords] = useState(value);
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void run(() => onSave(words.trim())).then((saved) => saved && say(`${name} saved`));
      }}
    >
      <div className="keyf">
        <label className="f">
          {name}
          <input {...rest} value={words} onChange={(e) => setWords(e.target.value)} />
        </label>
        <Button className="b" busy={busy} disabled={words.trim() === value} doing="Saving">
          Save
        </Button>
      </div>
      <Problem text={problem} />
    </form>
  );
}

interface Person {
  name: string;
  email: string | null;
}

export function Profile<M extends Person>({
  api,
  me,
  onMe,
}: {
  api: Api;
  me: M;
  onMe: (me: M) => void;
}) {
  return (
    <>
      <Group title="About you">
        <Words
          name="Your name"
          value={me.name}
          maxLength={100}
          autoComplete="name"
          onSave={async (name) => onMe(await api.put<M>("/account/name", { name }))}
        />
        <Line name="Email" about={me.email} />
      </Group>
      <Group title="How Pevok looks">
        <Line name="Theme" about="Only on this device">
          <ThemeChoice />
        </Line>
      </Group>
    </>
  );
}

export type Parts = Record<string, readonly [group: string, name: string, icon: IconName]>;

export function SettingsPage({
  base,
  parts,
  now,
  children,
}: {
  base: string;
  parts: Parts;
  /** The open part. */
  now: string;
  children: ReactNode;
}) {
  // On a phone these are one row, so bring the open one into view.
  const menu = useRef<HTMLElement>(null);
  useEffect(() => {
    const open = menu.current?.querySelector<HTMLElement>("[aria-current]");
    if (menu.current && open) menu.current.scrollLeft = open.offsetLeft - 60;
  }, [now]);
  const title = parts[now]![1];
  return (
    <Page path={[["Settings", base], [title]]}>
      <div className="setp">
        <nav ref={menu} className="setn" aria-label="Settings">
          {[...new Set(Object.values(parts).map(([group]) => group))].map((group) => (
            <div key={group}>
              <p>{group}</p>
              {Object.entries(parts).map(
                ([key, [of, name, icon]]) =>
                  of === group && (
                    <Link
                      key={key}
                      href={`${base}/${key}`}
                      aria-current={key === now ? "page" : undefined}
                    >
                      <Icon name={icon} />
                      {name}
                    </Link>
                  ),
              )}
            </div>
          ))}
        </nav>
        <div className="stack">
          <h1>{title}</h1>
          {children}
        </div>
      </div>
    </Page>
  );
}
