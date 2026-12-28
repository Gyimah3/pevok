import { useState, type ReactNode } from "react";
import { Refused } from "../api";
import { Button, say } from "../feedback";
import { Group, Line } from "../inside/settings";
import { api, type Settings as Chosen } from "./client";
import { Do, Problem, useRun } from "./parts";

type Save = (changes: Partial<Chosen>) => Promise<void>;
type Slot = "model" | "backup";

interface Check {
  ok: boolean;
  trouble: string | null;
  seconds: number;
}

/** Asks for one real follow-up about a made-up answer. */
async function check(model: string): Promise<number> {
  const found = await api.post<Check>("/settings/ai-test", { model });
  if (!found.ok) throw new Refused(`ai_${found.trouble}`, 0);
  return found.seconds;
}

function split(model: string): [provider: string, name: string] {
  const at = model.indexOf(":");
  return [model.slice(0, at), model.slice(at + 1)];
}

const many = (n: number) => n.toLocaleString("en");

export function ChooseAI({
  chosen,
  save,
  reload,
}: {
  chosen: Chosen;
  save: Save;
  reload: () => Promise<unknown>;
}) {
  const [open, setOpen] = useState<Slot | null>(null);
  const slot = (which: Slot, name: string, empty: string, off: ReactNode) => (
    <OneAI
      key={which}
      name={name}
      empty={empty}
      off={off}
      chosen={chosen}
      model={chosen[which]}
      open={open === which}
      setOpen={(yes) => setOpen(yes ? which : null)}
      save={(model) => save({ [which]: model })}
      reload={reload}
    />
  );
  return (
    <>
      <Group title="Follow-up questions">
        {slot("model", "Main AI", "None. Candidates get only your questions", "Turn Off")}
        {chosen.model &&
          slot("backup", "Backup", "None. It takes over when the main AI fails", "Remove")}
      </Group>
      <p className="s">
        Candidates are told which companies may read their answers before they agree. If you change
        them later, people who already agreed get follow-ups only from the ones they agreed to.
      </p>
      <Limit chosen={chosen} save={save} />
      <Group title="What this server can use">
        {chosen.providers.map((p) => (
          <Line
            key={p.id}
            name={p.name}
            about={
              p.ready ? undefined : (
                <>
                  Add <code>{p.setting}</code> to the server's settings file, then restart Pevok
                </>
              )
            }
          >
            <span className={p.ready ? "tag mo" : "tag"}>
              {!p.ready ? "Not set up" : p.setting ? "Ready" : "Needs no key"}
            </span>
          </Line>
        ))}
      </Group>
    </>
  );
}

function OneAI({
  name,
  empty,
  off,
  chosen,
  model,
  open,
  setOpen,
  save,
  reload,
}: {
  name: string;
  empty: string;
  off: ReactNode;
  chosen: Chosen;
  model: string | null;
  open: boolean;
  setOpen: (open: boolean) => void;
  save: (model: string | null) => Promise<void>;
  reload: () => Promise<unknown>;
}) {
  const [provider, called] = model ? split(model) : ["", ""];
  const company = chosen.providers.find((p) => p.id === provider);
  return (
    <div className="who">
      <Line name={name} about={model ? `${company?.name ?? provider}: ${called}` : empty}>
        {!open && (
          <span className="acts">
            {model && <TestButton model={model} label={name} reload={reload} />}
            <button
              className="b"
              aria-label={`${model ? "Change" : "Choose"} ${name}`}
              onClick={() => setOpen(true)}
            >
              {model ? "Change" : "Choose"}
            </button>
            {model && (
              <Do
                doing="Saving"
                done={
                  name === "Backup"
                    ? "Backup removed"
                    : "No AI now. Candidates get only your questions"
                }
                work={() => save(null)}
              >
                {off}
              </Do>
            )}
          </span>
        )}
      </Line>
      {open && (
        <ChooseForm
          chosen={chosen}
          model={model}
          label={name}
          onClose={() => setOpen(false)}
          onSave={async (next) => {
            await save(next);
            setOpen(false);
            say(`${name} saved`);
          }}
          reload={reload}
        />
      )}
    </div>
  );
}

function TestButton({
  model,
  label,
  disabled,
  reload,
}: {
  model: string;
  label: string;
  disabled?: boolean;
  reload: () => Promise<unknown>;
}) {
  return (
    <Do
      doing="Testing"
      disabled={disabled}
      aria-label={`Test ${label}`}
      work={async () => {
        try {
          say(`It works. It wrote a follow-up in ${await check(model)} seconds`);
        } finally {
          void reload();
        }
      }}
    >
      Test
    </Do>
  );
}

function ChooseForm({
  chosen,
  model,
  label,
  onClose,
  onSave,
  reload,
}: {
  chosen: Chosen;
  model: string | null;
  label: string;
  onClose: () => void;
  onSave: (model: string) => Promise<void>;
  reload: () => Promise<unknown>;
}) {
  const { busy, problem, run } = useRun();
  const ready = chosen.providers.filter((p) => p.ready);
  const [was, called] = model ? split(model) : ["", ""];
  const [provider, setProvider] = useState(
    ready.some((p) => p.id === was) ? was : (ready[0]?.id ?? ""),
  );
  const [name, setName] = useState(called);
  const next = `${provider}:${name.trim()}`;
  const complete = /^\w+:\S+$/.test(next);
  if (!ready.length)
    return <p className="s">This server cannot use any AI yet. Set one up from the list below.</p>;
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void run(() => onSave(next));
      }}
    >
      <div className="two">
        <label className="f">
          Provider
          <select value={provider} onChange={(e) => setProvider(e.target.value)}>
            {ready.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        <label className="f">
          Model name
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            autoFocus
            maxLength={150}
            pattern="\s*\S+\s*"
            title="No spaces"
            autoComplete="off"
            spellCheck={false}
          />
        </label>
      </div>
      <Problem text={problem} />
      <div className="acts">
        <Button className="b p" busy={busy} disabled={!complete || next === model} doing="Saving">
          Save
        </Button>
        <TestButton model={next} label={label} disabled={!complete || busy} reload={reload} />
        <button type="button" className="b" onClick={onClose}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function Limit({ chosen, save }: { chosen: Chosen; save: Save }) {
  const { requests, tokens } = chosen.used;
  const limit = chosen.month_tokens;
  const [words, setWords] = useState(limit === null ? "" : String(limit));
  const { busy, problem, run } = useRun();
  const next = words.trim() === "" ? null : Number(words);
  return (
    <Group title="This month">
      <Line
        name={`${many(tokens)} tokens used`}
        about={
          requests
            ? `${many(requests)} ${requests === 1 ? "request" : "requests"}, about ${many(Math.round(tokens / requests))} tokens each`
            : "No requests yet"
        }
      >
        {limit !== null && tokens >= limit && <span className="tag li">Limit reached</span>}
      </Line>
      {limit !== null && tokens >= limit && (
        <p className="bad">
          Interviews go on without follow-ups until next month, or until you raise the limit.
        </p>
      )}
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void run(() => save({ month_tokens: next })).then(
            (saved) => saved && say(next === null ? "No limit now" : "Limit saved"),
          );
        }}
      >
        <div className="keyf">
          <label className="f">
            Most tokens a month
            <input
              type="number"
              min={1000}
              max={1e12}
              value={words}
              placeholder="No limit"
              onChange={(e) => setWords(e.target.value)}
            />
          </label>
          <Button className="b" busy={busy} disabled={next === limit} doing="Saving">
            Save
          </Button>
        </div>
        <Problem text={problem} />
      </form>
      <p className="s">
        Providers charge by tokens, which are pieces of words. Prices differ, so also set a money
        limit in your provider's own account.
      </p>
    </Group>
  );
}
