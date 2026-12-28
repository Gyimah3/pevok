import { useEffect, useState, useSyncExternalStore } from "react";
import { Icon } from "../parts";
import { CandidateList } from "./Candidates";
import { api, noticeSignOut, type Draft, type DraftQuestion, type Template } from "./client";
import { DaysOpen, Dialog, go, Link, PrivateLink, Problem, useRun } from "./parts";
import { Saver, type SaveStatus } from "./saver";

const STATUS: Record<SaveStatus, string> = {
  saved: "Saved",
  saving: "Saving…",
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
    <div className="w">
      <Back />
      <Problem text={problem} />
    </div>
  );
}

const Back = () => (
  <div>
    <Link className="b g back" href="/hire/interviews">
      <Icon name="back" />
      Interviews
    </Link>
  </div>
);

function Editor({ first, ai }: { first: Template; ai: string | null }) {
  const [draft, setDraft] = useState(first.draft);
  const [missing, setMissing] = useState(first.missing);
  const [open, setOpen] = useState<string | null>(null);
  const [tab, setTab] = useState<"questions" | "candidates">("questions");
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
  function add() {
    const id = `q${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
    const fresh = {
      id,
      text: "",
      looking_for: "",
      follow_up_about: "",
      seconds: 180,
      required: true,
    };
    change({ questions: [...questions, fresh] });
    setOpen(id);
  }

  const total = questions.reduce((sum, q) => sum + q.seconds, 0) / 60;
  const over = total - draft.minutes;
  return (
    <div className="w">
      <Back />
      <div className="row">
        <h1 className="sp">{draft.title || "Untitled interview"}</h1>
        <span
          className={`s${status === "failed" || status === "conflict" ? " bad" : ""}`}
          role="status"
        >
          {STATUS[status]}
        </span>
        <button
          className="b p"
          disabled={busy}
          onClick={() =>
            void run(async () => {
              if (await saver.flush()) setInviting(true);
            })
          }
        >
          Invite Candidate
        </button>
      </div>
      <div className="tabs" role="group" aria-label="This interview">
        <button aria-pressed={tab === "questions"} onClick={() => setTab("questions")}>
          Questions {questions.length}
        </button>
        <button aria-pressed={tab === "candidates"} onClick={() => setTab("candidates")}>
          Candidates
        </button>
      </div>
      {tab === "candidates" ? (
        <CandidateList
          filter={`template=${first.id}`}
          empty="Nobody yet. Invite your first candidate."
        />
      ) : (
        <>
          {used && (
            <p className="m">
              People already invited keep the questions they were given. Changes here reach new
              invitations only.
            </p>
          )}
          <div className="fields">
            <label className="big">
              Job title
              <input
                value={draft.title}
                maxLength={200}
                autoFocus={!draft.title}
                onChange={(e) => change({ title: e.target.value })}
              />
            </label>
            <label className="big">
              Company
              <input
                value={draft.company}
                maxLength={200}
                onChange={(e) => change({ company: e.target.value })}
              />
            </label>
            <label>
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
            <label>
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
              No AI model is set up, so candidates get your questions without follow-ups.
            </p>
          )}
          <div>
            <div className="row">
              <h2 className="sp">Questions</h2>
              <span className={`s${over > 0 ? " warn" : ""}`}>
                {over > 0
                  ? `${over} min over. Optional questions are skipped first.`
                  : `${total} of ${draft.minutes} min`}
              </span>
            </div>
            <div className="time" aria-hidden="true">
              {questions.map((q) => (
                <span key={q.id} className={q.required ? "" : "opt"} style={{ flex: q.seconds }} />
              ))}
              {over < 0 && <span className="free" style={{ flex: -over * 60 }} />}
            </div>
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
                onRemove={() => change({ questions: questions.filter((other) => other !== q) })}
              />
            ))}
            <div className="row under">
              <button className="b" disabled={questions.length >= 50} onClick={add}>
                <Icon name="plus" />
                Add Question
              </button>
              <span className="sp" />
              {!used && (
                <button className="b g" onClick={() => setDeleting(true)}>
                  Delete Draft
                </button>
              )}
            </div>
          </div>
        </>
      )}
      <Problem text={problem} />
      {deleting && (
        <Dialog title="Delete this draft?" onClose={() => setDeleting(false)}>
          <p>Its questions are gone for good. Nobody was invited with it.</p>
          <Problem text={problem} />
          <div>
            <button
              className="b p"
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  await saver.flush();
                  await api.remove(`/templates/${first.id}`);
                  go("/hire/interviews");
                })
              }
            >
              Delete Draft
            </button>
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
    </div>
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
    <section className="q" aria-label={`Question ${number}`}>
      <button className="qr" aria-expanded={open} onClick={onOpen}>
        <span className="num">{number}</span>
        <span className="sp">{q.text || "New question"}</span>
        <small>
          {!q.required && "Optional · "}
          {q.seconds / 60} min
        </small>
      </button>
      {open && (
        <div className="stack edit">
          <label>
            Question
            <textarea
              rows={2}
              value={q.text}
              maxLength={2000}
              autoFocus={!q.text}
              onChange={(e) => onEdit({ text: e.target.value })}
            />
          </label>
          <label>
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
            <label>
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
            <label className="sw">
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
            });
          }}
        >
          <label>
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
          <label>
            Email
            <input name="email" type="email" required maxLength={254} autoComplete="off" />
          </label>
          <DaysOpen />
          <Problem text={problem} />
          <div>
            <button className="b p" disabled={busy}>
              Make Link
            </button>
          </div>
        </form>
      )}
    </Dialog>
  );
}
