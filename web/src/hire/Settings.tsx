import { AddModel } from "./AddModel";
import { useState, type ReactNode } from "react";
import { Loading, say } from "../feedback";
import { Group, Line, Words } from "../inside/settings";
import { Icon, type IconName } from "../parts";
import { api, useLoad, YEARS, type Me, type Save, type Settings as Chosen } from "./client";
import { ChooseAI } from "./ChooseAI";
import { LogoPicker, Preview } from "./Company";
import { go, Head, Link, Page, Problem, Section, useRun } from "./parts";

const PARTS = {
  name: ["Name and Logo", "tag", "What candidates see before they start."],
  ai: ["AI", "aim", "Asks short follow-up questions about what a candidate just said."],
  "new-interviews": [
    "New Interviews",
    "list",
    "What every new interview starts with. You can change it in each one.",
  ],
  data: ["Candidate Data", "clock", "How long answers are kept, and what candidates can do."],
} as const satisfies Record<string, readonly [name: string, icon: IconName, about: string]>;
type Part = keyof typeof PARTS;
const ALL = Object.entries(PARTS) as [Part, (typeof PARTS)[Part]][];

export function CompanySettings({
  part,
  me,
  onMe,
}: {
  part?: string;
  me: Me;
  onMe: (me: Me) => void;
}) {
  const now: Part = part && part in PARTS ? (part as Part) : "name";
  const chosen = useLoad<Chosen>("/settings");
  const save: Save = async (changes) => {
    const saved = await api.put<Chosen>("/settings", changes);
    // The interview page asks `me` whether there is an AI.
    const ai = saved.model !== null;
    if (ai !== me.ai) onMe({ ...me, ai });
    await chosen.load();
  };
  const draw = (c: Chosen): ReactNode => {
    if (now === "name") return <NameAndLogo chosen={c} save={save} />;
    if (now === "ai") return <ChooseAI chosen={c} save={save} reload={chosen.load} />;
    if (now === "data") return <Data chosen={c} save={save} />;
    return <NewOnes chosen={c} save={save} />;
  };
  const [title, , about] = PARTS[now];
  return (
    <Page className="set">
      <nav className="setn" aria-label="Company Settings">
        <h2>Company Settings</h2>
        {ALL.map(([key, [name, icon]]) => (
          <Link
            key={key}
            className="nav"
            href={`/hire/company/${key}`}
            aria-current={key === now ? "page" : undefined}
          >
            <Icon name={icon} />
            {name}
          </Link>
        ))}
      </nav>
      <label className="f setpick">
        Company Settings
        <select value={now} onChange={(e) => go(`/hire/company/${e.target.value}`)}>
          {ALL.map(([key, [name]]) => (
            <option key={key} value={key}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <div className="stack">
        <Head title={title} about={about}>
          {now === "ai" && chosen.data && (
            <AddModel chosen={chosen.data} save={save} reload={chosen.load} />
          )}
        </Head>
        <Problem text={chosen.problem} />
        {chosen.data ? draw(chosen.data) : !chosen.problem && <Loading rows={3} />}
      </div>
    </Page>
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
      <Group title="Company name" about="New interviews start with this name.">
        <Words
          name="Company name"
          value={chosen.company}
          maxLength={200}
          autoComplete="organization"
          onSave={(company) => save({ company })}
        />
      </Group>
      <Group title="Logo" about="It shows on interviews with exactly this company name.">
        <LogoPicker name={chosen.company} logo={logo} onChange={setLogo} />
      </Group>
      <Section title="What candidates see">
        <Preview name={chosen.company} logo={logo} />
      </Section>
    </>
  );
}

function NewOnes({ chosen, save }: { chosen: Chosen; save: Save }) {
  return (
    <div className="card setc">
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
    </div>
  );
}

function Data({ chosen, save }: { chosen: Chosen; save: Save }) {
  const days = several([30, 90, 180, 365], chosen.keep_days ?? 30, (n) => `${n} days`);
  return (
    <>
      <Group title="How long you keep it" about="People already invited keep what they were told.">
        <Pick
          name="Delete answers after"
          about="New invitations only"
          value={String(chosen.keep_days ?? "never")}
          options={[...days, ["never", "Only when we delete them"]]}
          onPick={(n) => save({ keep_days: n === "never" ? null : Number(n) })}
        />
      </Group>
      <Group title="Candidates can always" about="Nobody can turn these off.">
        <Line name="Download their answers" about="After they finish" />
        <Line name="Delete their answers" about="After they finish" />
        <Line name="Ask for a person instead of the AI" about="Before they start" />
      </Group>
    </>
  );
}
