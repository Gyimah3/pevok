import { useState } from "react";
import { Refused } from "../api";
import { Button, say } from "../feedback";
import { Group, Line } from "../inside/settings";
import { Icon } from "../parts";
import { api, type Settings as Chosen } from "./client";
import { Do, Problem, useRun } from "./parts";

type Save = (changes: Partial<Chosen>) => Promise<void>;

interface Props {
  chosen: Chosen;
  save: Save;
  reload: () => Promise<unknown>;
}

interface Check {
  ok: boolean;
  trouble: string | null;
  seconds: number;
}

const SLOTS = {
  model: {
    name: "Main AI",
    empty: "None. Candidates get only your questions",
    remove: "Turn Off",
    removed: "No AI now. Candidates get only your questions",
  },
  backup: {
    name: "Backup",
    empty: "Takes over when the main AI fails",
    remove: "Remove",
    removed: "Backup removed",
  },
} as const;
type Slot = keyof typeof SLOTS;

/** Asks for one real follow-up about a made-up answer. */
async function check(model: string): Promise<number> {
  const found = await api.post<Check>("/settings/ai-test", { model });
  if (!found.ok) throw new Refused(`ai_${found.trouble}`, 0);
  return found.seconds;
}

function split(model: string | null): [provider: string, name: string] {
  const at = model?.indexOf(":") ?? -1;
  return model && at > 0 ? [model.slice(0, at), model.slice(at + 1)] : ["", ""];
}

const many = (n: number) => n.toLocaleString("en");

export function ChooseAI(props: Props) {
  const { chosen } = props;
  const [open, setOpen] = useState<Slot | null>(null);
  const missing = chosen.providers.filter((p) => !p.ready);
  const slot = (which: Slot) => (
    <OneAI
      {...props}
      key={which}
      slot={which}
      open={open === which}
      setOpen={(yes) => setOpen(yes ? which : null)}
    />
  );
  return (
    <>
      <Group title="Follow-up questions">
        {slot("model")}
        {chosen.model && slot("backup")}
      </Group>
      {chosen.model && (
        <p className="s">Candidates see who reads their answers before they agree.</p>
      )}
      <Use {...props} />
      {missing.length > 0 && (
        <details className="more" open={missing.length === chosen.providers.length}>
          <summary>
            Connect another provider
            <Icon name="chevron" />
          </summary>
          <p className="s">Add its line to the server's settings file, then restart Pevok.</p>
          {missing.map((p) => (
            <Line key={p.id} name={p.name}>
              <code>{p.setting}</code>
            </Line>
          ))}
        </details>
      )}
    </>
  );
}

function OneAI({
  slot,
  chosen,
  save,
  reload,
  open,
  setOpen,
}: Props & { slot: Slot; open: boolean; setOpen: (open: boolean) => void }) {
  const { name, empty } = SLOTS[slot];
  const model = chosen[slot];
  const [provider, called] = split(model);
  const company = chosen.providers.find((p) => p.id === provider)?.name ?? provider;
  return (
    <div className="who">
      <Line name={name} about={model ? `${company}: ${called}` : empty}>
        {!open && (
          <span className="acts">
            {model && <TestButton model={model} name={name} reload={reload} />}
            <button
              className="b"
              aria-label={`${model ? "Change" : "Choose"} ${name}`}
              onClick={() => setOpen(true)}
            >
              {model ? "Change" : "Choose"}
            </button>
          </span>
        )}
      </Line>
      {open && (
        <ChooseForm
          slot={slot}
          chosen={chosen}
          save={save}
          reload={reload}
          onClose={() => setOpen(false)}
        />
      )}
    </div>
  );
}

function TestButton({
  model,
  name,
  disabled,
  reload,
}: {
  model: string;
  name: string;
  disabled?: boolean;
  reload: () => Promise<unknown>;
}) {
  return (
    <Do
      doing="Testing"
      disabled={disabled}
      aria-label={`Test ${name}`}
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
  slot,
  chosen,
  save,
  reload,
  onClose,
}: Props & { slot: Slot; onClose: () => void }) {
  const { name, remove, removed } = SLOTS[slot];
  const model = chosen[slot];
  const { busy, problem, run } = useRun();
  const ready = chosen.providers.filter((p) => p.ready);
  const [was, called] = split(model);
  const [provider, setProvider] = useState(
    ready.some((p) => p.id === was) ? was : (ready[0]?.id ?? ""),
  );
  const [typed, setTyped] = useState(called);
  const next = `${provider}:${typed.trim()}`;
  const complete = /^\w+:\S+$/.test(next);
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void run(() => save({ [slot]: next })).then((saved) => {
          if (!saved) return;
          say(`${name} saved`);
          onClose();
        });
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
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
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
      {was && provider !== was && (
        <p className="s">People who already agreed get no follow-ups from the new company.</p>
      )}
      <Problem text={problem} />
      <div className="acts">
        <Button className="b p" busy={busy} disabled={!complete || next === model} doing="Saving">
          Save
        </Button>
        <TestButton model={next} name={name} disabled={!complete || busy} reload={reload} />
        <button type="button" className="b" onClick={onClose}>
          Cancel
        </button>
        {model && (
          <span className="last">
            <Do
              doing="Saving"
              done={removed}
              work={async () => {
                await save({ [slot]: null });
                onClose();
              }}
            >
              {remove}
            </Do>
          </span>
        )}
      </div>
    </form>
  );
}

/** What was used this month, and the most that may be. */
function Use({ chosen, save }: Props) {
  const [open, setOpen] = useState(false);
  const { tokens } = chosen.used;
  const limit = chosen.month_tokens;
  const reached = limit !== null && tokens >= limit;
  return (
    <Group title="This month">
      <Line
        name={`${many(tokens)} tokens`}
        about={
          reached ? (
            <span className="bad">
              Over your limit of {many(limit)}. Interviews go on without follow-ups
            </span>
          ) : limit === null ? (
            "No limit"
          ) : (
            `Stops at ${many(limit)}`
          )
        }
      >
        {!open && (
          <button className="b" onClick={() => setOpen(true)}>
            {limit === null ? "Set Limit" : "Change Limit"}
          </button>
        )}
      </Line>
      {open && <LimitForm limit={limit} save={save} onClose={() => setOpen(false)} />}
    </Group>
  );
}

function LimitForm({
  limit,
  save,
  onClose,
}: {
  limit: number | null;
  save: Save;
  onClose: () => void;
}) {
  const [typed, setTyped] = useState(limit === null ? "" : String(limit));
  const { busy, problem, run } = useRun();
  const next = typed.trim() === "" ? null : Number(typed);
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void run(() => save({ month_tokens: next })).then((saved) => {
          if (!saved) return;
          say(next === null ? "No limit now" : "Limit saved");
          onClose();
        });
      }}
    >
      <label className="f">
        Most tokens a month
        <input
          type="number"
          min={1000}
          max={1e12}
          value={typed}
          autoFocus
          placeholder="No limit"
          onChange={(e) => setTyped(e.target.value)}
        />
        <small>
          Tokens are pieces of words. Prices differ, so set a money limit at your provider too.
        </small>
      </label>
      <Problem text={problem} />
      <div className="acts">
        <Button className="b p" busy={busy} disabled={next === limit} doing="Saving">
          Save
        </Button>
        <button type="button" className="b" onClick={onClose}>
          Cancel
        </button>
      </div>
    </form>
  );
}
