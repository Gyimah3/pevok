import { useState, type ReactNode } from "react";
import { Loading, say } from "../feedback";
import { SignInSettings } from "../inside/security";
import { Group, Line, Profile, SettingsPage, Words, type Parts } from "../inside/settings";
import { api, useLoad, YEARS, type Me, type Save, type Settings as Chosen } from "./client";
import { ChooseAI } from "./ChooseAI";
import { LogoPicker, Preview } from "./Company";
import { Link, Problem, useRun } from "./parts";

const PARTS = {
  profile: ["You", "Profile", "user"],
  security: ["You", "Sign-in and security", "lock"],
  company: ["Company", "Name and logo", "home"],
  ai: ["Company", "AI", "aim"],
  "new-interviews": ["Company", "New interviews", "list"],
  data: ["Company", "Candidate data", "clock"],
} as const satisfies Parts;
type Part = keyof typeof PARTS;

export function Settings({ part, me, onMe }: { part?: string; me: Me; onMe: (me: Me) => void }) {
  const now: Part = part && part in PARTS ? (part as Part) : "profile";
  const chosen = useLoad<Chosen>("/settings");
  const save: Save = async (changes) => {
    const saved = await api.put<Chosen>("/settings", changes);
    // The interview page asks `me` whether there is an AI.
    const ai = saved.model !== null;
    if (ai !== me.ai) onMe({ ...me, ai });
    await chosen.load();
  };
  const company = (draw: (now: Chosen) => ReactNode) =>
    chosen.data ? draw(chosen.data) : !chosen.problem && <Loading rows={4} />;
  return (
    <SettingsPage base="/hire/settings" parts={PARTS} now={now}>
      <Problem text={chosen.problem} />
      {now === "profile" && <Profile api={api} me={me} onMe={onMe} />}
      {now === "security" && <SignInSettings api={api} />}
      {now === "company" && company((c) => <NameAndLogo chosen={c} save={save} />)}
      {now === "ai" && company((c) => <ChooseAI chosen={c} save={save} reload={chosen.load} />)}
      {now === "new-interviews" && company((c) => <NewOnes chosen={c} save={save} />)}
      {now === "data" && company((c) => <Data chosen={c} save={save} />)}
    </SettingsPage>
  );
}

/** A list that saves as soon as something else is picked. */
function Pick({
  name,
  about,
  value,
  options,
  onPick,
}: {
  name: string;
  about?: string;
  value: string;
  options: [value: string, name: string][];
  onPick: (value: string) => Promise<void>;
}) {
  const { busy, problem, run } = useRun();
  const [picked, setPicked] = useState(value);
  return (
    <label className="swr">
      <span>
        <b>{name}</b>
        {about && <small>{about}</small>}
        {problem && <small className="bad">{problem}</small>}
      </span>
      {busy && <span className="spin" aria-hidden="true" />}
      <select
        value={busy ? picked : value}
        disabled={busy}
        onChange={(event) => {
          const next = event.target.value;
          setPicked(next);
          void run(() => onPick(next)).then((saved) => saved && say(`${name} saved`));
        }}
      >
        {options.map(([key, words]) => (
          <option key={key} value={key}>
            {words}
          </option>
        ))}
      </select>
    </label>
  );
}

const several = (from: number[], now: number, name: (n: number) => string): [string, string][] =>
  [...new Set([...from, now])].sort((a, b) => a - b).map((n) => [String(n), name(n)]);

function NameAndLogo({ chosen, save }: { chosen: Chosen; save: Save }) {
  const [logo, setLogo] = useState(chosen.logo);
  return (
    <>
      <Group title="Your company">
        <Words
          name="Company name"
          value={chosen.company}
          maxLength={200}
          autoComplete="organization"
          onSave={(company) => save({ company })}
        />
        <LogoPicker name={chosen.company} logo={logo} onChange={setLogo} />
      </Group>
      <p className="s">
        New interviews start with this name. The logo shows only on interviews with exactly this
        company name.
      </p>
      <Preview name={chosen.company} logo={logo} />
    </>
  );
}

function NewOnes({ chosen, save }: { chosen: Chosen; save: Save }) {
  return (
    <Group title="Start every new interview with">
      <Pick
        name="Length"
        value={String(chosen.minutes)}
        options={several([10, 15, 20, 30, 45, 60, 90], chosen.minutes, (n) => `${n} minutes`)}
        onPick={(n) => save({ minutes: Number(n) })}
      />
      <Pick
        name="Follow-up questions"
        value={String(chosen.follow_ups)}
        options={several([0, 1, 2, 3], chosen.follow_ups, (n) => (n ? `Up to ${n} each` : "None"))}
        onPick={(n) => save({ follow_ups: Number(n) })}
      />
      <Pick
        name="Years of experience"
        value={String(chosen.level)}
        options={YEARS.map((name, i) => [String(i), name])}
        onPick={(n) => save({ level: Number(n) })}
      />
    </Group>
  );
}

function Data({ chosen, save }: { chosen: Chosen; save: Save }) {
  const days = several([30, 90, 180, 365], chosen.keep_days ?? 30, (n) => `${n} days`);
  return (
    <>
      <Group title="How long you keep it">
        <Pick
          name="Delete answers after"
          about="New invitations only. People already invited keep what they were told"
          value={String(chosen.keep_days ?? "never")}
          options={[...days, ["never", "Only when we delete them"]]}
          onPick={(n) => save({ keep_days: n === "never" ? null : Number(n) })}
        />
      </Group>
      <Group title="Candidates can always">
        <Line name="Download their answers" about="After they finish">
          <span className="tag mo">On</span>
        </Line>
        <Line name="Delete their answers" about="After they finish">
          <span className="tag mo">On</span>
        </Line>
        <Line name="Ask for a person instead of the AI">
          <span className="tag mo">On</span>
        </Line>
      </Group>
      <Group title="Who changed what">
        <Line name="Change log" about="Every invitation, change and decision">
          <Link className="b" href="/hire/changes">
            Open
          </Link>
        </Line>
      </Group>
    </>
  );
}
