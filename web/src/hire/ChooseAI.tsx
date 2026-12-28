import { useEffect, useId, useRef, useState } from "react";
import { explain, Refused } from "../api";
import { Button, say, Spinner } from "../feedback";
import { forgetIfUnchanged, isKept, useKept } from "../inside/drafts";
import { Group, Line } from "../inside/settings";
import { Icon, plural } from "../parts";
import { api, noticeSignOut, type Save, type Settings as Chosen } from "./client";
import { Dialog, Do, Problem, useRun } from "./parts";

interface Props {
  chosen: Chosen;
  save: Save;
  reload: () => Promise<unknown>;
}

interface AiTestResult {
  ok: boolean;
  trouble: string | null;
  seconds: number;
}

const SLOTS = {
  model: {
    name: "Main AI",
    empty: "None. Candidates get only your questions",
    remove: "Turn Off",
    // A backup left behind would come back, unasked, with the next main AI.
    off: { model: null, backup: null },
    removed: "No AI now. Candidates get only your questions",
  },
  backup: {
    name: "Backup",
    empty: "Takes over when the main AI fails",
    remove: "Remove",
    off: { backup: null },
    removed: "Backup removed",
  },
} as const;
type Slot = keyof typeof SLOTS;

/** Asks for one real follow-up about a made-up answer. */
async function check(model: string): Promise<number> {
  const found = await api.post<AiTestResult>("/settings/ai-test", { model });
  if (!found.ok) throw new Refused(`ai_${found.trouble}`, 0);
  return found.seconds;
}

/**
 * One test at a time for each AI. It can take 20 seconds, so what it says names the model, and
 * it says nothing once another test has begun or that model was given up.
 */
function useTest(name: string, reload: Props["reload"]) {
  const now = useRef<string | null>(null);
  const [testing, setTesting] = useState<string | null>(null);
  const turnTo = (model: string | null) => {
    now.current = model;
    setTesting(model);
  };
  async function test(model: string) {
    turnTo(model);
    const finish = (words: string, bad = false) => {
      if (now.current !== model) return;
      turnTo(null);
      say(`${name}, ${split(model)[1]}: ${words}`, bad);
    };
    try {
      const seconds = await check(model).catch(noticeSignOut);
      finish(`It works. It wrote a follow-up in ${plural(seconds, "second")}`);
    } catch (error) {
      finish(explain(error), true);
    }
    void reload();
  }
  /** Forgets a test of any other model. */
  const keepOnly = (model: string | null) => {
    if (now.current !== model) turnTo(null);
  };
  return { testing, test, keepOnly };
}

/** The button that opened a form gets the keyboard back when the form closes. */
function useReturn(open: boolean) {
  const button = useRef<HTMLButtonElement>(null);
  const was = useRef(open);
  useEffect(() => {
    // Not when the person has already moved on to something else.
    if (was.current && !open && document.activeElement === document.body) button.current?.focus();
    was.current = open;
  }, [open]);
  return button;
}

function split(model: string | null): [provider: string, name: string] {
  const at = model?.indexOf(":") ?? -1;
  return model && at > 0 ? [model.slice(0, at), model.slice(at + 1)] : ["", ""];
}

/** Ollama passes these on to its own company. `providers/chat.py` goes by the same names. */
const inCloud = (model: string) => /^ollama:.*:(.*-)?cloud$/i.test(model);

const many = (n: number) => n.toLocaleString("en");

const draftOf = (slot: Slot) => SLOTS[slot].name;
const LIMIT = "Token limit";

export function ChooseAI(props: Props) {
  const { chosen } = props;
  const [open, setOpen] = useState<Slot | null>(
    () => (["model", "backup"] as const).find((which) => isKept(draftOf(which))) ?? null,
  );
  const [, clearBackup] = useKept(draftOf("backup"));
  useEffect(() => {
    if (!chosen.model && isKept(draftOf("backup"))) clearBackup(undefined);
  }, [chosen.model]);
  const missing = chosen.providers.filter((p) => !p.ready);
  const noneReady = missing.length === chosen.providers.length;
  const slot = (which: Slot) => (
    <OneAI
      {...props}
      key={which}
      slot={which}
      open={open === which}
      setOpen={(yes) => setOpen((now) => (yes ? which : now === which ? null : now))}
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
        <details className="more" open={noneReady}>
          <summary>
            {noneReady ? "Connect a provider" : "Connect another provider"}
            <Icon name="chevron" />
          </summary>
          <p className="s">
            Use Add Model above, or run <code>uv run pevok connect</code> in a terminal. With
            Docker, run <code>./install/connect.sh</code>.
          </p>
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
  const { testing, test, keepOnly } = useTest(name, reload);
  const button = useReturn(open);
  const company = chosen.providers.find((p) => p.id === provider)?.name ?? provider;
  const ready = chosen.providers.some((p) => p.ready);
  const words = [model && `${company}: ${called}`, !ready && "No provider is ready"];
  useEffect(() => {
    // However the form closed, a test of a model that was not kept says nothing.
    if (!open) keepOnly(model);
  }, [open, model]);
  return (
    <div className="who">
      <Line name={name} about={words.filter(Boolean).join(". ") || empty}>
        {!ready ? (
          model && <TurnOff backup={chosen.backup} slot={slot} save={save} />
        ) : open ? null : (
          <span className="row">
            {model && (
              <TestButton name={name} busy={testing === model} onTest={() => void test(model)} />
            )}
            <button
              ref={button}
              className="b"
              aria-label={`${model ? "Change" : "Choose"} ${name}`}
              onClick={() => setOpen(true)}
            >
              {model ? "Change" : "Choose"}
            </button>
          </span>
        )}
      </Line>
      {open && ready && (
        <ChooseForm
          slot={slot}
          chosen={chosen}
          save={save}
          testing={testing}
          onTest={(next) => void test(next)}
          onClose={() => setOpen(false)}
        />
      )}
      <span className="hide" role="status">
        {testing && `Testing ${name}`}
      </span>
    </div>
  );
}

function TurnOff({
  slot,
  save,
  onDone,
  backup,
}: {
  backup: string | null;
  slot: Slot;
  save: Save;
  onDone?: () => void;
}) {
  const [backupDraft] = useKept(draftOf("backup"));
  const { remove, removed, off } = SLOTS[slot];
  const [ask, setAsk] = useState(false);
  const { busy, problem, run } = useRun();
  if (slot === "model" && backup) {
    const finish = (promote: boolean) =>
      void run(() => save({ model: promote ? backup : null, backup: null })).then((saved) => {
        if (!saved) return;
        forgetIfUnchanged(draftOf("backup"), backupDraft);
        setAsk(false);
        onDone?.();
        say(promote ? "Backup is now Main" : removed);
      });
    return (
      <>
        <button type="button" className="b" onClick={() => setAsk(true)}>
          Turn Off
        </button>
        {ask && (
          <Dialog title="Remove Main AI?" onClose={() => setAsk(false)}>
            <p className="model-name">Use {backup} as Main, or turn off both models?</p>
            <p className="s">Answers go only to companies each candidate agreed to.</p>
            <Problem text={problem} />
            <div className="row">
              <Button type="button" className="b" disabled={busy} onClick={() => finish(false)}>
                Turn Off Both
              </Button>
              <Button
                type="button"
                className="b p"
                busy={busy}
                doing="Saving"
                onClick={() => finish(true)}
              >
                Make Backup Main
              </Button>
            </div>
          </Dialog>
        )}
      </>
    );
  }
  return (
    <Do doing="Saving" done={removed} work={() => save(off).then(onDone)}>
      {remove}
    </Do>
  );
}

/** It is not disabled while it works, because that would take the keyboard away from it. */
function TestButton({
  name,
  busy,
  disabled,
  onTest,
}: {
  name: string;
  busy: boolean;
  disabled?: boolean;
  onTest: () => void;
}) {
  const words = busy ? "Testing" : "Test";
  return (
    <button
      type="button"
      className="b"
      disabled={disabled}
      aria-label={`${words} ${name}`}
      aria-busy={busy || undefined}
      aria-disabled={busy || undefined}
      onClick={() => busy || onTest()}
    >
      {busy && <Spinner />}
      {words}
    </button>
  );
}

function ChooseForm({
  slot,
  chosen,
  save,
  testing,
  onTest,
  onClose: close,
}: Omit<Props, "reload"> & {
  slot: Slot;
  testing: string | null;
  onTest: (model: string) => void;
  onClose: () => void;
}) {
  const { name } = SLOTS[slot];
  const model = chosen[slot];
  const { busy, problem, run } = useRun();
  const ready = chosen.providers.filter((p) => p.ready);
  const [was, called] = split(model);
  // Until something is changed here, the form follows what a colleague chooses.
  const [mine, setMine] = useKept<{ picked: string; typed: string }>(draftOf(slot));
  const { picked, typed } = mine ?? { picked: was, typed: called };
  const provider = ready.some((p) => p.id === picked) ? picked : ready[0]?.id;
  const next = `${provider}:${typed.trim()}`;
  const spaces = /\s/.test(typed.trim());
  const complete = typed.trim() !== "" && !spaces;
  const onClose = () => {
    forgetIfUnchanged(draftOf(slot), mine);
    close();
  };
  const why = useId();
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
          <select
            autoFocus={!mine}
            value={provider}
            onChange={(e) =>
              setMine(
                e.target.value === was && typed === called
                  ? undefined
                  : { picked: e.target.value, typed },
              )
            }
          >
            {ready.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        <div>
          <label className="f">
            Model name
            <input
              value={typed}
              onChange={(e) =>
                setMine(
                  e.target.value === called && (provider === was || !model)
                    ? undefined
                    : { picked: provider ?? "", typed: e.target.value },
                )
              }
              required
              maxLength={150}
              aria-invalid={spaces || undefined}
              aria-describedby={why}
              autoComplete="off"
              spellCheck={false}
            />
          </label>
          <div id={why}>
            <Problem text={spaces ? "A model name has no spaces." : null} />
          </div>
        </div>
      </div>
      {model && (provider !== was || inCloud(next) !== inCloud(model)) && (
        <p className="s">
          People who already agreed get follow-ups only from companies they agreed to.
        </p>
      )}
      <Problem text={problem} />
      <div className="row">
        <Button className="b p" busy={busy} disabled={!complete || next === model} doing="Saving">
          Save
        </Button>
        <TestButton
          name={name}
          busy={testing === next}
          disabled={!complete || busy}
          onTest={() => onTest(next)}
        />
        <button type="button" className="b" onClick={onClose}>
          Cancel
        </button>
        {model && (
          <span className="last">
            <TurnOff backup={chosen.backup} slot={slot} save={save} onDone={onClose} />
          </span>
        )}
      </div>
    </form>
  );
}

/** What was used this month, and the most that may be. */
function Use({ chosen, save }: Props) {
  const [open, setOpen] = useState(() => isKept(LIMIT));
  const button = useReturn(open);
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
          <button ref={button} className="b" onClick={() => setOpen(true)}>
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
  onClose: close,
}: {
  limit: number | null;
  save: Save;
  onClose: () => void;
}) {
  // What was typed, and the limit it was typed over. A colleague may change that meanwhile.
  const [typed, setTyped] = useKept<{ words: string; over: number | null }>(LIMIT);
  const onClose = () => {
    forgetIfUnchanged(LIMIT, typed);
    close();
  };
  const [warned, setWarned] = useState(false);
  const { busy, problem, run } = useRun();
  const words = typed ? typed.words : String(limit ?? "");
  const next = words.trim() === "" ? null : Number(words);
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        const unseen = typed !== undefined && typed.over !== limit;
        setWarned(unseen);
        if (unseen) return setTyped({ ...typed, over: limit });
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
          value={words}
          autoFocus={!typed}
          placeholder="No limit"
          onChange={(e) =>
            setTyped(
              e.target.value === String(limit ?? "")
                ? undefined
                : { words: e.target.value, over: typed ? typed.over : limit },
            )
          }
        />
        <small>
          Tokens are pieces of words. Prices differ, so set a money limit at your provider too.
        </small>
      </label>
      <Problem
        text={
          warned
            ? `Someone ${limit === null ? "removed the limit" : `changed the limit to ${many(limit)}`} meanwhile. Press Save again to use yours.`
            : problem
        }
      />
      <div className="row">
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
