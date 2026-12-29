import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Button, Loading, say } from "../feedback";
import { More } from "../inside/menu";
import { Icon, plural } from "../parts";
import { stateText, useCandidates } from "./Candidates";
import {
  api,
  useLoad,
  when,
  type Candidate,
  type Finding,
  type Page,
  type QuestionReport,
  type Report,
} from "./client";
import { pieces, sentence, shorten } from "./marks";
import { Choices, Dialog, go, None, Page as Frame, Problem, useRun } from "./parts";
import "./report.css";

const TAG: Record<Finding["state"], string> = {
  evidence: "Clear evidence",
  not_enough: "Not enough evidence",
  not_asked: "Not asked",
  checking: "Still reading",
  not_checked: "Not checked",
};
const Tag = ({ state }: { state: Finding["state"] }) => (
  <span className={state === "evidence" ? "tag mo" : "tag"}>{TAG[state]}</span>
);

const NO_ANSWER: Partial<Record<QuestionReport["state"], [short: string, long: string]>> = {
  passed: ["Skipped", "The candidate skipped this question."],
  time_up: ["No answer", "Time ran out before they sent an answer."],
  skipped: [
    "Not asked",
    "Not asked, to save time for the must-ask questions. Do not count it against them.",
  ],
  not_asked: ["Not asked", "Not asked. The interview ended first."],
  open: ["Now", "They are on this question now."],
  waiting: ["Not asked yet", "Not asked yet."],
};
const first = (name: string) => name.split(" ")[0]!;

/** Someone else means a fresh page, with nothing open. */
export const ReportPage = (props: { id: string; onChange: () => void }) => (
  <Person key={props.id} {...props} />
);

function Person({ id, onChange }: { id: string; onChange: () => void }) {
  const [reading, setReading] = useState(false);
  const { data: c, problem, load } = useLoad<Report>(`/interviews/${id}`, reading && 4000);
  const waiting = useLoad<Page<Candidate>>("/interviews?show=review");
  const [deciding, setDeciding] = useState<boolean | null>(null);
  useEffect(
    () => setReading(!!c?.finished_at && c.findings.some((f) => f.state === "checking")),
    [c],
  );
  const changed = () => {
    void load();
    void waiting.load();
    onChange();
  };
  const { items, dialogs } = useCandidates({
    onChange: changed,
    onGone: () => {
      go("/hire/candidates");
      onChange();
    },
    inside: true,
  });
  const queue = waiting.data?.rows ?? [];
  const at = queue.findIndex((other) => other.id === id);
  const next = queue[at + 1];
  const onward = () => {
    if (next) return go(`/hire/candidates/${next.id}`);
    go("/hire/candidates?show=review");
    const left = queue.length;
    say(
      left
        ? `That’s everyone. ${left} still ${left === 1 ? "needs" : "need"} your decision`
        : "That’s everyone",
    );
  };
  const toNext = (look: string) =>
    waiting.data && (
      <button className={look} onClick={onward}>
        {next || c?.state === "review" ? "Next Person" : "Back to the List"} <Icon name="right" />
      </button>
    );
  return (
    <Frame
      from={["Candidates", "/hire/candidates"]}
      title={c?.name}
      about={c && `${c.title}, ${c.email}`}
      beside={
        c && (
          <>
            {c.state === "review" && queue.length > 1 && toNext("b later")}
            <More of={c.name} items={items(c)} />
          </>
        )
      }
      actions={
        c?.state === "review" ? (
          <>
            <span className="saved never">Pevok never decides. You do.</span>
            <button className="b" onClick={() => setDeciding(false)}>
              Turn Down
            </button>
            <button className="b p" onClick={() => setDeciding(true)}>
              Move Forward
            </button>
          </>
        ) : (
          c?.state === "decided" && toNext("b p")
        )
      }
    >
      <Problem text={problem} />
      {!c && !problem && <Loading rows={4} tall />}
      {c && (
        <div className="read report">
          {c.state === "invited" ? (
            <None title="No answers yet" about="They appear here when this person starts." />
          ) : (
            <Answers c={c} />
          )}
          <aside className="stack near">
            {c.decision && (
              <section className="card pad decided">
                <h2>{c.decision.forward ? "Moved forward" : "Turned down"}</h2>
                <p className="s">
                  {c.decision.by}, {when(c.decision.at)}
                </p>
                {c.decision.message && (
                  <div>
                    <small>Message to {first(c.name)}</small>
                    <p className="words">{c.decision.message}</p>
                  </div>
                )}
                <p className="s">
                  {first(c.name)} sees this after opening their link and signing in. No email was
                  sent.
                </p>
                <button className="b" onClick={() => setDeciding(c.decision!.forward)}>
                  Change Decision
                </button>
              </section>
            )}
            <section className="card pad">
              <h2>Details</h2>
              <dl className="kv">
                {!c.decision && <Fact name="Status" value={stateText(c)} />}
                <Fact name="Invited" value={when(c.invited_at)} />
                {c.finished_at && (
                  <>
                    <Fact name="Finished" value={when(c.finished_at)} />
                    <Fact
                      name="Time used"
                      value={c.minutes ? plural(c.minutes, "minute") : "Under a minute"}
                    />
                  </>
                )}
                {c.extra_time && <Fact name="Extra time" value="Asked for it" />}
                {c.ended_early && <Fact name="Ended early" value="By the candidate" />}
                <Fact
                  name="Deleted on"
                  value={c.delete_at ? when(c.delete_at) : "When someone deletes it"}
                />
              </dl>
            </section>
          </aside>
        </div>
      )}
      {dialogs}
      {c && deciding !== null && (
        <Decide
          candidate={c}
          start={deciding}
          reading={reading}
          onClose={() => setDeciding(null)}
          onDone={() => {
            setDeciding(null);
            changed();
          }}
        />
      )}
    </Frame>
  );
}

const Fact = ({ name, value }: { name: string; value: string }) => (
  <div>
    <dt>{name}</dt>
    <dd>{value}</dd>
  </div>
);

/** The few things that matter most, then every question with its answers. */
function Answers({ c }: { c: Report }) {
  const { questions, findings } = c;
  const [open, setOpen] = useState<ReadonlySet<string>>(
    () => new Set(questions.length === 1 ? [questions[0]!.id] : []),
  );
  const [from, setFrom] = useState<Finding | null>(null);
  const [back, setBack] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const important = findings.filter((f) => f.important);

  // Straight to the words, once the question is open. The page keeps its place otherwise.
  useLayoutEffect(() => {
    const question =
      from && box.current?.querySelector(`[data-question="${CSS.escape(from.question)}"]`);
    if (!question) return;
    const here = question.querySelector(".here");
    const top = (at: Element) => at.getBoundingClientRect().top + scrollY;
    const bar = innerWidth > 860 ? 64 : 52;
    const far = here && top(here) - top(question) > innerHeight * 0.4;
    scrollTo(0, far ? top(here) - bar - 12 : top(question) - bar);
    question.querySelector("button")?.focus({ preventScroll: true });
  }, [from]);
  useLayoutEffect(() => {
    if (back === null) return;
    scrollTo(0, 0);
    box.current
      ?.querySelector<HTMLElement>(`[data-point="${CSS.escape(back)}"]`)
      ?.focus({ preventScroll: true });
    setBack(null);
  }, [back]);

  const toggle = (id: string) => {
    const now = new Set(open);
    if (!now.delete(id)) now.add(id);
    setOpen(now);
  };
  const all = open.size === questions.length;
  const marked = c.finished_at && findings.some((f) => f.state === "evidence");
  return (
    <div className="stack" ref={box}>
      {c.finished_at && (
        <Evidence
          name={first(c.name)}
          found={important}
          questions={questions}
          onOpen={(f) => {
            setOpen(new Set(open).add(f.question));
            setFrom({ ...f });
          }}
        />
      )}
      <section className="sec">
        <div className="top">
          <h2>
            {questions.length === 1
              ? "The question and answer"
              : `All ${questions.length} questions and answers`}
          </h2>
          {questions.length > 1 && (
            <button
              className="b"
              onClick={() => setOpen(new Set(all ? [] : questions.map((q) => q.id)))}
            >
              {all ? "Close All" : "Open All"}
            </button>
          )}
        </div>
        {marked && (
          <p className="s">
            Words in <mark>purple</mark> are the evidence.
          </p>
        )}
        <div className="card">
          {questions.map((q, i) => (
            <Question
              key={q.id}
              q={q}
              number={i + 1}
              findings={c.finished_at ? findings.filter((f) => f.question === q.id) : []}
              open={open.has(q.id)}
              onToggle={() => toggle(q.id)}
              from={from?.question === q.id ? from : null}
              onBack={() => {
                setBack(from && key(from));
                setFrom(null);
              }}
            />
          ))}
        </div>
      </section>
    </div>
  );
}

const key = (f: Finding) => `${f.question} ${f.point}`;

function Evidence({
  name,
  found,
  questions,
  onOpen,
}: {
  name: string;
  found: Finding[];
  questions: QuestionReport[];
  onOpen: (f: Finding) => void;
}) {
  // Skipped and unasked questions are known without an AI, so they do not count as read.
  const only = (state: Finding["state"]) =>
    found.some((f) => f.state === state) &&
    found.every((f) => f.state === state || f.state === "not_asked" || !f.words);
  if (!found.length) return null;
  if (only("checking"))
    return (
      <section className="card pad" role="status">
        <h2>Pevok is still reading</h2>
        <p className="m">This usually takes a few minutes. You can read the answers below now.</p>
      </section>
    );
  if (only("not_checked"))
    return (
      <section className="card pad">
        <h2>Pevok could not check these answers</h2>
        <p className="m">
          No AI read them. It may have been off, or it stopped working. The answers are safe, and
          you can read them below.
        </p>
      </section>
    );
  const about = (f: Finding): ReactNode => {
    if (f.state === "not_asked") return "We did not get to ask. Do not count it against them.";
    const q = questions.find((one) => one.id === f.question);
    const answer = f.state === "evidence" && f.part !== null && q?.said[f.part]?.answer;
    const words = answer ? sentence(answer, f.start, f.end) : f.words;
    if (words)
      return (
        <>
          {f.related && "They did not know, so Pevok asked something easier. "}
          <span dir="auto">“{shorten(words)}”</span>
          {f.then && (
            <span className="then">
              Asked more about it: <span dir="auto">“{shorten(f.then)}”</span>
            </span>
          )}
        </>
      );
    return (q && NO_ANSWER[q.state]?.[1]) ?? "Open to read the answer.";
  };
  return (
    <section className="card">
      <div className="intro">
        <h2>Evidence in {name}’s answers</h2>
        <p className="m">The things you asked for. Choose one to read the full answer.</p>
      </div>
      <ul>
        {found.map((f) => {
          const inside = (
            <>
              <span className="sp">
                <b>{f.point}</b>
                <span className="m">{about(f)}</span>
              </span>
              <Tag state={f.state} />
            </>
          );
          return (
            <li key={key(f)}>
              {f.state === "not_asked" ? (
                <div className="pt">{inside}</div>
              ) : (
                <button className="pt" data-point={key(f)} onClick={() => onOpen(f)}>
                  {inside}
                  <Icon name="chevron" />
                </button>
              )}
            </li>
          );
        })}
      </ul>
      <p className="under s">
        An AI marked these, and it can be wrong. Read the answer when it matters.
      </p>
    </section>
  );
}

function Question({
  q,
  number,
  findings,
  open,
  onToggle,
  from,
  onBack,
}: {
  q: QuestionReport;
  number: number;
  findings: Finding[];
  open: boolean;
  onToggle: () => void;
  /** What someone chose above to get here. */
  from: Finding | null;
  onBack: () => void;
}) {
  const none = NO_ANSWER[q.state];
  const weak = findings.filter((f) => f.state === "not_enough").length;
  const places = (part: number) =>
    findings
      .filter((f) => f.state === "evidence" && f.part === part)
      .map((f): [number, number] => [f.start, f.end]);
  return (
    <div className="q" data-question={q.id}>
      <button className="qh" aria-expanded={open} onClick={onToggle}>
        <span className="num">{number}</span>
        <h3 className="sp">{q.text}</h3>
        {none ? (
          <span className="s">{none[0]}</span>
        ) : (
          weak > 0 && <span className="s">{plural(weak, "thing")} without enough evidence</span>
        )}
        <Icon name="chevron" />
      </button>
      {open && (
        <div className="qa">
          {q.said.map(
            (part, n) =>
              (part.answer !== null || part.follow_up) && [
                from?.part === n && (
                  <p key={`here${n}`} className="here s">
                    <b>{from.point}</b>: {TAG[from.state].toLowerCase()}
                  </p>
                ),
                part.follow_up && (
                  <p key={`asked${n}`} className="aside">
                    <b>Follow-up:</b> {part.asked}
                  </p>
                ),
                part.answer === null ? (
                  <p key={n} className="s">
                    No answer.
                  </p>
                ) : (
                  <blockquote key={n} className="words" dir="auto">
                    {pieces(part.answer, places(n)).map(([words, marked], i) =>
                      marked ? <mark key={i}>{words}</mark> : words,
                    )}
                  </blockquote>
                ),
              ],
          )}
          {none && <p className="s">{none[1]}</p>}
          <div className="wants">
            <h4>A good answer shows</h4>
            <ul className="stack tight">
              {findings.length
                ? findings.map((f) => (
                    <li key={f.point}>
                      <span>{f.point}</span>
                      <Tag state={f.state} />
                    </li>
                  ))
                : q.looking_for
                    .split("\n")
                    .filter((line) => line.trim())
                    .map((line) => (
                      <li key={line}>
                        <span>{line}</span>
                      </li>
                    ))}
            </ul>
          </div>
          {from && (
            <button className="see" onClick={onBack}>
              Back to the summary
            </button>
          )}
        </div>
      )}
    </div>
  );
}

const WORDS = {
  yes: "We would like to meet you. Someone from the team will write to you with times.",
  no: "Thank you for your time. We will not move forward this time.",
};

function Decide({
  candidate,
  start,
  reading,
  onClose,
  onDone,
}: {
  candidate: Report;
  start: boolean;
  /** Whether the AI has not finished with their answers. */
  reading: boolean;
  onClose: () => void;
  onDone: () => void;
}) {
  const [pick, setPick] = useState<"yes" | "no">(start ? "yes" : "no");
  // One draft for each choice, so changing your mind loses nothing.
  const [drafts, setDrafts] = useState(() => {
    const sent = candidate.decision;
    return sent ? { ...WORDS, [sent.forward ? "yes" : "no"]: sent.message } : WORDS;
  });
  const { busy, problem, run } = useRun();
  return (
    <Dialog title={`Tell ${candidate.name}`} onClose={onClose}>
      <form
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          void run(async () => {
            await api.post(`/interviews/${candidate.id}/decision`, {
              forward: pick === "yes",
              message: drafts[pick],
            });
            onDone();
            say(`Decision saved. ${candidate.name} can see it now`);
          });
        }}
      >
        <Choices
          label="Decision"
          look="seg"
          options={[
            ["yes", "Move forward"],
            ["no", "Turn down"],
          ]}
          value={pick}
          onChange={setPick}
        />
        {reading && (
          <p className="warn">Pevok has not finished reading {first(candidate.name)}’s answers.</p>
        )}
        <label className="f">
          Message
          <textarea
            rows={5}
            maxLength={2000}
            value={drafts[pick]}
            onChange={(e) => setDrafts({ ...drafts, [pick]: e.target.value })}
          />
        </label>
        <p className="s">
          They see this on their link after signing in,{" "}
          {candidate.delete_at ? `until ${when(candidate.delete_at)}` : "for at least 30 days"}.
          Pevok does not send emails yet, so tell them to look. You can change it later.
        </p>
        <Problem text={problem} />
        <div>
          <Button className="b p" busy={busy} doing="Saving your decision">
            Save Decision
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
