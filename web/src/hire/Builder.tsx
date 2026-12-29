import { useEffect, useState, useSyncExternalStore } from "react";
import { Button, Loading, say, Spinner } from "../feedback";
import { More, type Item } from "../inside/menu";
import { Icon, plural } from "../parts";
import { CandidateList } from "./Candidates";
import {
  api,
  noticeSignOut,
  useLoad,
  YEARS,
  type Draft,
  type DraftQuestion,
  type Page as Rows,
  type Template,
  type TemplateRow,
} from "./client";
import { DeleteDraft, gapText, Invite } from "./Invite";
import { Choices, Do, go, None, Page, Problem, Section, useRun } from "./parts";
import { Assistant } from "./Assistant";
import { follow, keep, MostImportant, withReady, type Ready } from "./Important";
import { KINDS } from "./ready";
import { Points } from "./Points";
import { Saver, type SaveStatus } from "./saver";

const STATUS: Record<SaveStatus, string> = {
  saved: "Saved automatically",
  saving: "Saving",
  failed: "Not saved. Trying again…",
  conflict: "Someone else changed this. Reload the page to see it.",
};

interface Props {
  ai: boolean;
  /** After something the lists and numbers elsewhere show has changed. */
  onChange: () => void;
}

export function Builder({ id, ...props }: Props & { id: string }) {
  // Read once. Reading again would replace what someone is typing.
  const [found, setFound] = useState<Template | null>(null);
  const { problem, run } = useRun();
  useEffect(() => {
    void run(async () => setFound(await api.get<Template>(`/templates/${id}`)));
  }, [id]);
  if (found) return <Editor key={found.version} approved={setFound} first={found} {...props} />;
  return (
    <Page from={LIST}>
      <Problem text={problem} />
      {!problem && <Loading rows={4} tall />}
    </Page>
  );
}

const LIST = ["Interviews", "/hire/interviews"] as const;
const newId = () => `q${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;

function Editor({
  first,
  ai,
  onChange,
  approved,
}: Props & { first: Template; approved: (t: Template) => void }) {
  const [draft, setDraft] = useState(first.draft);
  const [missing, setMissing] = useState(first.missing);
  const [suggested, setSuggested] = useState(first.important);
  const [open, setOpen] = useState<string | null>(null);
  const [tab, setTab] = useState<"questions" | "candidates">("questions");
  const [start, setStart] = useState<"manual" | "copy" | "help" | "run">(
    first.draft.preparation?.mode ?? "manual",
  );
  const [planning, setPlanning] = useState(false);

  const [inviting, setInviting] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [used, setUsed] = useState(first.used);
  const { busy, problem, run } = useRun();
  const [saver] = useState(
    () =>
      new Saver<Draft>(async (version, words) => {
        const saved = await api
          .put<Template>(`/templates/${first.id}`, { version, draft: words })
          .catch(noticeSignOut);
        setMissing(saved.missing);
        setSuggested(saved.important);
        return saved.version;
      }, first.version),
  );
  const status = useSyncExternalStore(saver.subscribe, saver.read);

  useEffect(() => {
    const leaving = (event: BeforeUnloadEvent) => {
      if (saver.read() !== "saved") event.preventDefault();
    };
    addEventListener("beforeunload", leaving);
    return () => {
      removeEventListener("beforeunload", leaving);
      if (saver.read() !== "saved") void saver.flush();
    };
  }, [saver]);

  function change(changes: Partial<Draft>) {
    const next = { ...draft, ...changes };
    setDraft(next);
    saver.change(next);
  }
  const { questions } = draft;
  const edit = (index: number, changes: Partial<DraftQuestion>) => {
    const [before, after] = [
      questions[index]!,
      keep(questions[index]!, { ...questions[index]!, ...changes }),
    ];
    change({
      questions: questions.with(index, after),
      ...(draft.important ? { important: follow(draft.important, before, after) } : {}),
    });
  };
  function move(index: number, by: number) {
    const next = [...questions];
    [next[index], next[index + by]] = [next[index + by]!, next[index]!];
    change({ questions: next });
  }
  function add(given: Partial<DraftQuestion> = {}) {
    const fresh = {
      id: newId(),
      text: "",
      looking_for: "",
      follow_up_about: "",
      seconds: 180,
      required: true,
      ...given,
    };
    change({ questions: [...questions, fresh], ...(empty ? { preparation: null } : {}) });
    if (!given.text) setOpen(fresh.id);
  }

  const total = questions.reduce((sum, q) => sum + q.seconds, 0) / 60;
  const over = total - draft.minutes;
  const empty = !used && !questions.length;
  const title = draft.title || "Untitled interview";
  const actions = (
    <>
      <span
        className={`saved${status === "failed" || status === "conflict" ? " bad" : ""}`}
        role="status"
      >
        {status === "saving" && <Spinner />}
        {status === "saved" && <Icon name="check" />}
        <span>{STATUS[status]}</span>
      </span>
      <Do
        disabled={planning}
        className="b"
        doing="Saving"
        work={async () => {
          if (!(await saver.flush())) return;
          say("Saved. You can come back to it any time");
          go("/hire/interviews");
        }}
      >
        Save and Close
      </Do>
      <Button
        className="b p"
        busy={busy}
        disabled={planning}
        doing="Saving first"
        onClick={() =>
          void run(async () => {
            if (await saver.flush()) setInviting(true);
          })
        }
      >
        Invite Candidate
      </Button>
    </>
  );
  return (
    <Page
      from={LIST}
      title={title}
      beside={
        !used && (
          <More
            of={title}
            items={[{ name: "Delete Draft", icon: "bin", bad: true, run: () => setDeleting(true) }]}
          />
        )
      }
      actions={actions}
    >
      {empty ? (
        <div className="row" inert={planning}>
          <Choices<"manual" | "copy" | "help" | "run">
            label="How to start"
            options={[
              ["manual", "Write it myself"],
              ["help", "AI helps me write"],
              ["run", "Let AI run it"],
              ["copy", "Copy One"],
            ]}
            value={start}
            onChange={(next) => {
              setStart(next);
              if (next === "run" || next === "help") {
                change({
                  preparation: draft.preparation
                    ? { ...draft.preparation, mode: next }
                    : {
                        mode: next,
                        field: "",
                        description: "",
                        priorities: "",
                        seniority:
                          (["junior", "intermediate", "senior"] as const)[draft.level] ??
                          "intermediate",
                        tone: "friendly",
                        areas: [],
                      },
                });
              }
            }}
          />
        </div>
      ) : (
        <Choices
          label="This interview"
          look="seg"
          options={[
            ["questions", `Questions ${questions.length}`],
            ["candidates", "Candidates"],
          ]}
          value={tab}
          onChange={setTab}
        />
      )}
      {empty && (start === "help" || start === "run") && draft.preparation ? (
        <Assistant
          id={first.id}
          draft={draft}
          brief={draft.preparation}
          change={change}
          saver={saver}
          approved={approved}
          setPlanning={setPlanning}
        />
      ) : empty && start === "copy" ? (
        <CopyOne
          not={first.id}
          onCopy={(from) => {
            change({
              ...from,
              preparation: null,
              important: null,
              questions: from.questions.map((q) => ({ ...q, id: newId() })),
            });
            setStart("manual");
          }}
        />
      ) : tab === "candidates" ? (
        <CandidateList
          filter={`template=${first.id}`}
          empty={["Nobody yet", "Invite your first candidate."]}
          one
          onChange={onChange}
        />
      ) : (
        <div className="read">
          <div className="stack">
            <Section
              title="About the job"
              about={
                used &&
                "People already invited keep the questions they were given. Changes here reach new invitations only."
              }
            >
              <div className="card pad">
                <div className="two">
                  <label className="f">
                    Job title
                    <input
                      value={draft.title}
                      maxLength={200}
                      autoFocus={!draft.title}
                      onChange={(e) => change({ title: e.target.value })}
                    />
                  </label>
                  <label className="f">
                    Company
                    <input
                      value={draft.company}
                      maxLength={200}
                      onChange={(e) => change({ company: e.target.value })}
                    />
                  </label>
                  <label className="f">
                    Length
                    <select
                      value={draft.minutes}
                      onChange={(e) => change({ minutes: Number(e.target.value) })}
                    >
                      {[...new Set([10, 15, 20, 30, 45, 60, 90, draft.minutes])]
                        .sort((a, b) => a - b)
                        .map((n) => (
                          <option key={n} value={n}>
                            {n} minutes
                          </option>
                        ))}
                    </select>
                  </label>
                  <label className="f">
                    Follow-ups
                    <select
                      value={draft.follow_ups}
                      onChange={(e) => change({ follow_ups: Number(e.target.value) })}
                    >
                      {[0, 1, 2, 3].map((n) => (
                        <option key={n} value={n}>
                          {n ? `Up to ${n} each` : "None"}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                {draft.follow_ups > 0 && !ai && (
                  <p className="s">
                    No AI is set up, so the only follow-ups are the ones you keep ready. Choose an
                    AI in Company Settings.
                  </p>
                )}
                <div className="fld">
                  <span>Years of experience</span>
                  <Choices
                    label="Years of experience"
                    options={YEARS.map((name, i) => [i, name] as const)}
                    value={draft.level}
                    onChange={(level) => change({ level })}
                  />
                </div>
                <label className="ck watchable">
                  <input
                    type="checkbox"
                    role="switch"
                    checked={draft.watch}
                    onChange={(e) => change({ watch: e.target.checked })}
                  />
                  <span>
                    Your team may watch live
                    <small>
                      Candidates are told before they agree, and see a sign while someone watches.
                    </small>
                  </span>
                </label>
              </div>
            </Section>
            <Section
              title="Questions"
              side={
                <button className="b" disabled={questions.length >= 50} onClick={() => add()}>
                  <Icon name="plus" />
                  Add Question
                </button>
              }
            >
              {!questions.length && (
                <None
                  title="No questions yet"
                  about="Add the first one, or take a ready one below."
                />
              )}
              <div className="card" hidden={!questions.length}>
                {questions.map((q, i) => (
                  <Question
                    key={q.id}
                    q={q}
                    number={i + 1}
                    last={i === questions.length - 1}
                    open={open === q.id}
                    followUps={draft.follow_ups > 0}
                    onOpen={() => setOpen(open === q.id ? null : q.id)}
                    onEdit={(changes) => edit(i, changes)}
                    onMove={(by) => move(i, by)}
                    onRemove={() => {
                      change({ questions: questions.filter((other) => other !== q) });
                      say("Question removed");
                    }}
                  />
                ))}
              </div>
            </Section>
            <ReadyOnes
              level={draft.level}
              used={questions.map((q) => q.text)}
              full={questions.length >= 50}
              onAdd={(text, looking_for) => {
                add({ text, looking_for, seconds: 240 });
                say("Question added");
              }}
            />
          </div>
          <aside className="stack near">
            <section className="card pad">
              <h2>Time</h2>
              <div className="time" aria-hidden="true">
                {questions.map((q) => (
                  <i key={q.id} className={q.required ? "" : "opt"} style={{ flex: q.seconds }} />
                ))}
                {over < 0 && <u style={{ flex: -over * 60 }} />}
              </div>
              <p className={over > 0 ? "warn" : "m"}>
                {plural(questions.length, "question")} in {total} min.{" "}
                {over > 0
                  ? `${over} min over, so optional questions are skipped first.`
                  : `${-over} min spare${ai && draft.follow_ups ? " for follow-ups" : ""}.`}
              </p>
            </section>
            <MostImportant
              questions={questions}
              chosen={draft.important ?? suggested}
              onChoose={(important) => {
                change({ important });
                say("Saved. Results show these first");
              }}
              followUps={draft.follow_ups > 0}
              write={async (model) => {
                if (!(await saver.flush())) throw Error();
                const version = saver.revision();
                const path = `/templates/${first.id}/deeper`;
                return (await api.post<{ questions: Ready }>(path, { version, model })).questions;
              }}
              onReady={(ready) => {
                change({ questions: withReady(questions, ready) });
                say("Follow-ups saved");
              }}
            />
            <section className="card pad">
              <h2>{missing.length ? "Before you invite" : "Ready to invite"}</h2>
              {missing.length ? (
                <ul className="todo">
                  {missing.map((gap) => (
                    <li key={gap}>{gapText(gap)}</li>
                  ))}
                </ul>
              ) : (
                <p className="m">Everything a candidate needs is here. Press Invite Candidate.</p>
              )}
            </section>
          </aside>
        </div>
      )}
      <Problem text={problem} />
      {deleting && (
        <DeleteDraft
          id={first.id}
          before={() => saver.flush()}
          onClose={() => setDeleting(false)}
          onDone={() => go("/hire/interviews")}
        />
      )}
      {inviting && (
        <Invite
          template={first.id}
          missing={missing}
          onInvited={() => {
            setUsed(true);
            onChange();
          }}
          onClose={() => setInviting(false)}
        />
      )}
    </Page>
  );
}

/** Our own questions for this much experience, to add with one press. */
function ReadyOnes({
  level,
  used,
  full,
  onAdd,
}: {
  level: number;
  used: string[];
  full: boolean;
  onAdd: (text: string, shows: string) => void;
}) {
  const [kind, setKind] = useState(1);
  return (
    <Section title={`Ready questions for ${YEARS[level]}`}>
      <Choices
        label="Kind of question"
        options={KINDS.map((k, i) => [i, k.name, k.icon] as const)}
        value={kind}
        onChange={setKind}
      />
      <div className="card people">
        {KINDS[kind]!.questions.map(({ about, text, shows }) => {
          const words = text[level]!;
          const there = used.includes(words);
          return (
            <div key={about} className="per plain">
              <span className="sp">
                <b>{words}</b>
                <small>
                  {about}. {shows.join(". ")}
                </small>
              </span>
              <button
                className="b"
                disabled={there || full}
                aria-label={there ? undefined : `Add: ${words}`}
                onClick={() => onAdd(words, shows.join("\n"))}
              >
                {there ? "Added" : "Add"}
              </button>
            </div>
          );
        })}
      </div>
    </Section>
  );
}

/** Starts from an interview made earlier. The original stays as it is. */
function CopyOne({ not, onCopy }: { not: string; onCopy: (draft: Draft) => void }) {
  const { data, problem } = useLoad<Rows<TemplateRow>>("/templates");
  const rows = data?.rows.filter((row) => row.id !== not && row.questions > 0);
  return (
    <Section title="Which one?">
      <Problem text={problem} />
      {!rows && !problem && <Loading rows={3} as="list" />}
      {rows?.length === 0 && <None title="There is no other interview to copy yet" />}
      <div className="card people" hidden={!rows?.length}>
        {rows?.map((row) => (
          <div key={row.id} className="per plain">
            <span className="sp">
              <b>{row.title || "Untitled interview"}</b>
              <small>
                {plural(row.questions, "question")}, {row.minutes} min
              </small>
            </span>
            <Do
              doing="Copying"
              done="Questions copied. Change what you like"
              work={async () => onCopy((await api.get<Template>(`/templates/${row.id}`)).draft)}
            >
              Copy
            </Do>
          </div>
        ))}
      </div>
    </Section>
  );
}

function Question({
  q,
  number,
  last,
  open,
  followUps,
  onOpen,
  onEdit,
  onMove,
  onRemove,
}: {
  q: DraftQuestion;
  number: number;
  last: boolean;
  open: boolean;
  followUps: boolean;
  onOpen: () => void;
  onEdit: (changes: Partial<DraftQuestion>) => void;
  onMove: (by: number) => void;
  onRemove: () => void;
}) {
  const times = [...new Set([1, 2, 3, 4, 5, 8, 10, 12, 15, 20, q.seconds / 60])].sort(
    (a, b) => a - b,
  );
  const items: Item[] = [
    { name: open ? "Close" : "Edit", icon: open ? "close" : "list", run: onOpen },
    ...(number > 1 ? [{ name: "Move Up", icon: "up", run: () => onMove(-1) } as const] : []),
    ...(last ? [] : [{ name: "Move Down", icon: "down", run: () => onMove(1) } as const]),
    { name: "Remove", icon: "bin", bad: true, run: onRemove },
  ];
  return (
    <section className="q" aria-label={`Question ${number}`}>
      <div className="qr">
        <button aria-expanded={open} onClick={onOpen}>
          <span className="num">{number}</span>
          <span className="sp">{q.text || "New question"}</span>
          <small>
            {!q.required && "Optional · "}
            {q.seconds / 60} min
          </small>
        </button>
        <More of={`question ${number}`} items={items} />
      </div>
      {open && (
        <div className="stack edit">
          <label className="f">
            Question
            <textarea
              rows={2}
              value={q.text}
              maxLength={2000}
              autoFocus={!q.text}
              onChange={(e) => onEdit({ text: e.target.value })}
            />
          </label>
          <Points
            text={q.looking_for}
            followUps={followUps}
            onEdit={(looking_for) => onEdit({ looking_for })}
          />
          {followUps && (
            <label className="f">
              What a follow-up should ask about (optional)
              <textarea
                rows={1}
                value={q.follow_up_about}
                maxLength={2000}
                onChange={(e) => onEdit({ follow_up_about: e.target.value })}
              />
            </label>
          )}
          <div className="row">
            <select
              aria-label="Minutes"
              value={q.seconds}
              onChange={(e) => onEdit({ seconds: Number(e.target.value) })}
            >
              {times.map((n) => (
                <option key={n} value={n * 60}>
                  {n} min
                </option>
              ))}
            </select>
            <label className="ck">
              <input
                type="checkbox"
                role="switch"
                checked={q.required}
                onChange={(e) => onEdit({ required: e.target.checked })}
              />
              <span>Must ask</span>
            </label>
          </div>
        </div>
      )}
    </section>
  );
}
