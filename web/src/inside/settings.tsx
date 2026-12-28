import { useRef, useState, type ComponentProps, type ReactNode } from "react";
import { Button, say } from "../feedback";
import { readTheme, setTheme, type Theme } from "../theme";
import { useKept } from "./drafts";
import { Choices, Problem, Section, useRun } from "./parts";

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

/** A titled box of lines and forms. */
export const Group = ({ children, ...rest }: ComponentProps<typeof Section>) => (
  <Section {...rest}>
    <div className="card setc">{children}</div>
  </Section>
);

export const Line = ({
  name,
  about,
  children,
}: {
  name?: string;
  about?: ReactNode;
  children?: ReactNode;
}) => (
  <div className="swr">
    <span>
      {name && <b>{name}</b>}
      {about && <small>{about}</small>}
    </span>
    {children}
  </div>
);

/** One field with its own Save. Its name stands above the box, so here only screen readers get it. */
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
  const [typed, setTyped] = useKept<string>(name);
  const words = typed ?? value;
  const latest = useRef(words);
  latest.current = words;
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void run(() => onSave(words.trim())).then((saved) => {
          if (!saved) return;
          // Not what was typed while it was saving.
          if (latest.current === words) setTyped(undefined);
          say(`${name} saved`);
        });
      }}
    >
      <label className="f">
        <span className="hide">{name}</span>
        <input
          {...rest}
          value={words}
          onChange={(e) => setTyped(e.target.value === value ? undefined : e.target.value)}
        />
      </label>
      <Problem text={problem} />
      <div className="row">
        <Button className="b" busy={busy} disabled={words.trim() === value} doing="Saving">
          Save
        </Button>
        {words.trim() !== value && !busy && <span className="s">Not saved yet</span>}
      </div>
    </form>
  );
}
