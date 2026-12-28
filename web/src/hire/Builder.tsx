import { useEffect, useState, useSyncExternalStore } from "react";
import { Button, Loading, say, Spinner } from "../feedback";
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
import { Choices, DaysOpen, Dialog, Do, go, Page, PrivateLink, Problem, useRun } from "./parts";
import { KINDS } from "./ready";
import { Saver, type SaveStatus } from "./saver";

const STATUS: Record<SaveStatus, string> = {
  saved: "Saved automatically",
  saving: "Saving",
  failed: "Not saved. Trying again…",
  conflict: "Someone else changed this. Reload the page to see it.",
};

function gapText(gap: string): string {
  if (gap === "title") return "Write the job title.";
  if (gap === "company") return "Write the company name.";
  if (gap === "no_questions") return "Add at least one question.";
  if (gap === "too_long") return "The must-ask questions need more time than the interview has.";
  return `Question ${gap.split("_")[1]} needs a question and what a good answer shows.`;
}

export function Builder({ id, ai }: { id: string; ai: string | null }) {
  // Read once. Reading again would replace what someone is typing.
  const [found, setFound] = useState<Template | null>(null);
  const { problem, run } = useRun();
  useEffect(() => {
    void run(async () => setFound(await api.get<Template>(`/templates/${id}`)));
  }, [id]);
  if (found) return <Editor first={found} ai={ai} />;
  return (
    <Page path={[["Interviews", "/hire/interviews"], ["Interview"]]}>
      <Problem text={problem} />
      {!problem && <Loading rows={4} tall />}
    </Page>
  );
}

const newId = () => `q${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;

function Editor({ first, ai }: { first: Template; ai: string | null }) {
  const [draft, setDraft] = useState(first.draft);
  const [missing, setMissing] = useState(first.missing);
  const [open, setOpen] = useState<string | null>(null);
  const [tab, setTab] = useState<"questions" | "candidates">("questions");
  const [start, setStart] = useState<"manual" | "copy">("manual");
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
  const edit = (index: number, changes: Partial<DraftQuestion>) =>
    change({ questions: questions.map((q, i) => (i === index ? { ...q, ...changes } : q)) });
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
    change({ questions: [...questions, fresh] });
    if (!given.text) setOpen(fresh.id);
  }

  const total = questions.reduce((sum, q) => sum + q.seconds, 0) / 60;
  const over = total - draft.minutes;
  const empty = !used && !questions.length;
  const title = draft.title || "Untitled interview";
  return (
    <Page path={[["Interviews", "/hire/interviews"], [title]]}>
      <div className="head">
        <h1>{title}</h1>
        <span
          className={`saved${status === "failed" || status === "conflict" ? " bad" : ""}`}
          role="status"
        >
          {status === "saving" && <Spinner />}
          {status === "saved" && <Icon name="check" />}
          <span>{STATUS[status]}</span>
        </span>
        <Do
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
          busy={busy && !deleting}
          doing="Saving first"
          onClick={() =>
            void run(async () => {
              if (await saver.flush()) setInviting(true);
            })
          }
        >
          Invite Candidate
        </Button>
      </div>
      {empty ? (
        <Choices
          label="How to start"
          look="seg"
          options={[
            ["manual", "Manual"],
            ["copy", "Copy One"],
          ]}
          value={start}
          onChange={setStart}
        />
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
      {empty && start === "copy" ? (
        <CopyOne
          not={first.id}
          onCopy={(from) => {
            change({ ...from, questions: from.questions.map((q) => ({ ...q, id: newId() })) });
            setStart("manual");
          }}
        />
      ) : tab === "candidates" ? (
        <CandidateList
          filter={`template=${first.id}`}
          empty="Nobody yet. Invite your first candidate."
        />
      ) : (
        <div className="read">
          <div className="stack">
            {used && (
              <p className="m">
                People already invited keep the questions they were given. Changes here reach new
                invitations only.
              </p>
            )}
            <section className="card sec">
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
                  No AI is set up, so candidates get your questions without follow-ups. Choose one
                  in Settings.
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
            </section>
            <section className="card sec">
              <h2>Questions</h2>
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
              <button className="add" disabled={questions.length >= 50} onClick={() => add()}>
                <Icon name="plus" />
                Add Question
              </button>
            </section>
            <ReadyOnes
              level={draft.level}
              used={questions.map((q) => q.text)}
              full={questions.length >= 50}
              onAdd={(text, looking_for) => {
                add({ text, looking_for, seconds: 240 });
                say("Question added");
              }}
            />
            {!used && (
              <div>
                <button className="b g bad" onClick={() => setDeleting(true)}>
                  Delete Draft
                </button>
              </div>
            )}
          </div>
          <aside className="stack stick">
            <section className="card dec">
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
            <section className="card dec">
              <h2>{missing.length ? "Before you invite" : "Ready to invite"}</h2>
              {missing.length ? (
                <ul className="todo">
                  {missing.map((gap) => (
                    <li key={gap}>{gapText(gap)}</li>
                  ))}
                </ul>
              ) : (
                <p className="m">Everything a candidate needs is here.</p>
              )}
            </section>
          </aside>
        </div>
      )}
      <Problem text={problem} />
      {deleting && (
        <Dialog title="Delete this draft?" onClose={() => setDeleting(false)}>
          <p>Its questions are gone for good. Nobody was invited with it.</p>
          <Problem text={problem} />
          <div>
            <Button
              className="b p"
              busy={busy}
              doing="Deleting"
              onClick={() =>
                void run(async () => {
                  await saver.flush();
                  await api.remove(`/templates/${first.id}`);
                  go("/hire/interviews");
                  say("Draft deleted");
                })
              }
            >
              Delete Draft
            </Button>
          </div>
        </Dialog>
      )}
      {inviting && (
        <Invite
          template={first.id}
          missing={missing}
          onInvited={() => setUsed(true)}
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
    <section className="card sec">
      <h2>Ready questions for {YEARS[level]}</h2>
      <Choices
        label="Kind of question"
        options={KINDS.map((k, i) => [i, k.name, k.icon] as const)}
        value={kind}
        onChange={setKind}
      />
      <div className="rows">
        {KINDS[kind]!.questions.map(({ about, text, shows }) => {
          const words = text[level]!;
          const there = used.includes(words);
          return (
            <div key={about} className="per plain">
              <span className="sp">
                <b>{words}</b>
                <small>
                  {about}. {shows}
                </small>
              </span>
              <button
                className="b"
                disabled={there || full}
                aria-label={there ? undefined : `Add: ${words}`}
                onClick={() => onAdd(words, shows)}
              >
                {there ? "Added" : "Add"}
              </button>
            </div>
          );
        })}
      </div>
    </section>
  );
}

/** Starts from an interview made earlier. The original stays as it is. */
function CopyOne({ not, onCopy }: { not: string; onCopy: (draft: Draft) => void }) {
  const { data, problem } = useLoad<Rows<TemplateRow>>("/templates");
  const rows = data?.rows.filter((row) => row.id !== not && row.questions > 0);
  return (
    <section className="card sec">
      <h2>Which one?</h2>
      <Problem text={problem} />
      {!rows && !problem && <Loading rows={3} />}
      {rows?.length === 0 && <p className="m">There is no other interview to copy yet.</p>}
      <div className="rows">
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
    </section>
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
  return (
    <section className={`q${open ? " open" : ""}`} aria-label={`Question ${number}`}>
      <button className="qr" aria-expanded={open} onClick={onOpen}>
        <span className="n">{number}</span>
        <span className="sp">{q.text || "New question"}</span>
        <small>
          {!q.required && "Optional · "}
          {q.seconds / 60} min
        </small>
      </button>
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
          <label className="f">
            What a good answer shows
            <textarea
              rows={2}
              value={q.looking_for}
              maxLength={2000}
              onChange={(e) => onEdit({ looking_for: e.target.value })}
            />
            <small>Candidates can read this before they start.</small>
          </label>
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
            <span className="sp" />
            <button
              className="b g i"
              aria-label="Move up"
              disabled={number === 1}
              onClick={() => onMove(-1)}
            >
              <Icon name="up" />
            </button>
            <button
              className="b g i"
              aria-label="Move down"
              disabled={last}
              onClick={() => onMove(1)}
            >
              <Icon name="down" />
            </button>
            <button className="b g" onClick={onRemove}>
              Remove
            </button>
          </div>
        </div>
      )}
    </section>
  );
}

function Invite({
  template,
  missing,
  onInvited,
  onClose,
}: {
  template: string;
  missing: string[];
  onInvited: () => void;
  onClose: () => void;
}) {
  const { busy, problem, run } = useRun();
  const [done, setDone] = useState<{ link: string; name: string } | null>(null);
  if (missing.length)
    return (
      <Dialog title="Before you invite someone" onClose={onClose}>
        <ul>
          {missing.map((gap) => (
            <li key={gap}>{gapText(gap)}</li>
          ))}
        </ul>
      </Dialog>
    );
  return (
    <Dialog title={done ? "Invitation ready" : "Invite a candidate"} onClose={onClose}>
      {done ? (
        <PrivateLink {...done} />
      ) : (
        <form
          className="stack"
          onSubmit={(event) => {
            event.preventDefault();
            const given = new FormData(event.currentTarget);
            const name = String(given.get("name")).trim();
            void run(async () => {
              const body = { name, email: given.get("email"), days: Number(given.get("days")) };
              const made = await api.post<{ link: string }>(`/templates/${template}/invite`, body);
              setDone({ link: made.link, name });
              onInvited();
              say(`${name} is invited. Now send them the link`);
            });
          }}
        >
          <label className="f">
            Name
            <input
              name="name"
              required
              maxLength={200}
              pattern=".*\S.*"
              autoComplete="off"
              autoFocus
            />
          </label>
          <label className="f">
            Email
            <input name="email" type="email" required maxLength={254} autoComplete="off" />
          </label>
          <DaysOpen />
          <Problem text={problem} />
          <div>
            <Button className="b p" busy={busy} doing="Making the link">
              Make Link
            </Button>
          </div>
        </form>
      )}
    </Dialog>
  );
}
