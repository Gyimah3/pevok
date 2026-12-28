import { useState } from "react";
import { download } from "../api";
import { Icon, plural } from "../parts";
import {
  api,
  useLoad,
  when,
  type Candidate,
  type Overview,
  type Page,
  type Report,
  type Show,
} from "./client";
import { Pages, Requests } from "./Interviews";
import { NewLink } from "./NewLink";
import { Dialog, go, Link, Problem, useRun } from "./parts";

const TABS: [Show, string][] = [
  ["all", "All"],
  ["invited", "Invited"],
  ["review", "To Review"],
  ["decided", "Decided"],
];

export function stateText(c: Candidate): string {
  if (c.state === "decided") return c.forward ? "Moved forward" : "Not now";
  if (c.state === "review") return "To review";
  if (c.link_ended) return "Link ended";
  return c.state === "started" ? "Started" : "Invited";
}

function chip(c: Candidate): string {
  if (c.state === "review") return "chip look";
  return c.state === "decided" && c.forward ? "chip yes" : "chip";
}

function initials(name: string): string {
  const words = name.trim().split(/\s+/);
  const letters = [words[0], words.length > 1 ? words.at(-1) : ""].map((w) => [...(w ?? "")][0]);
  return letters.join("").toUpperCase();
}

export function Candidates(props: { overview: Overview | null; onChange: () => void }) {
  const [show, setShow] = useState<Show>("all");
  const counts = props.overview?.counts;
  return (
    <div className="w">
      <h1>Candidates</h1>
      <Requests {...props} />
      <div className="tabs" role="group" aria-label="Show">
        {TABS.map(([key, name]) => (
          <button key={key} aria-pressed={show === key} onClick={() => setShow(key)}>
            {name} {counts?.[key]}
          </button>
        ))}
      </div>
      <CandidateList
        key={show}
        filter={`show=${show}`}
        empty={show === "all" ? "Nobody yet. Open an interview to invite someone." : "Nobody here."}
      />
    </div>
  );
}

export function CandidateList({ filter, empty }: { filter: string; empty: string }) {
  const [after, setAfter] = useState("");
  const { data, problem } = useLoad<Page<Candidate>>(
    `/interviews?${filter}${after.replace("?", "&")}`,
  );
  return (
    <>
      <Problem text={problem} />
      {data?.rows.length === 0 && <p className="m">{empty}</p>}
      <div className="list">
        {data?.rows.map((c) => (
          <Link key={c.id} className="li" href={`/hire/candidates/${c.id}`}>
            <span className="face" aria-hidden="true">
              {initials(c.name)}
            </span>
            <span className="sp">
              <b>{c.name}</b>
              <small>
                {c.title} ·{" "}
                {c.finished_at
                  ? `Finished ${when(c.finished_at)}`
                  : `Invited ${when(c.invited_at)}`}
              </small>
            </span>
            <span className={chip(c)}>{stateText(c)}</span>
          </Link>
        ))}
      </div>
      <Pages after={after} next={data?.next ?? null} onMove={setAfter} />
    </>
  );
}

const NO_ANSWER: Partial<Record<Report["questions"][number]["state"], string>> = {
  passed: "The candidate skipped this question.",
  time_up: "Time ran out before they sent an answer.",
  skipped: "Not asked, to save time for the must-ask questions. Do not count it against them.",
  not_asked: "Not asked. The interview ended first.",
  open: "They are on this question now.",
  waiting: "Not asked yet.",
};

export function ReportPage({ id, onChange }: { id: string; onChange: () => void }) {
  const { data: c, problem, load } = useLoad<Report>(`/interviews/${id}`);
  const [deciding, setDeciding] = useState<boolean | null>(null);
  const [linking, setLinking] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const { busy, problem: failed, run } = useRun();
  const changed = () => {
    void load();
    onChange();
  };
  return (
    <div className="w narrow">
      <div>
        <Link className="b g back" href="/hire/candidates">
          <Icon name="back" />
          Candidates
        </Link>
      </div>
      <Problem text={problem ?? failed} />
      {c && (
        <>
          <div className="row top">
            <div className="sp">
              <h1>{c.name}</h1>
              <p className="m">
                {c.title} · {c.email}
              </p>
              <p className="s">
                {c.finished_at
                  ? `Finished ${when(c.finished_at)} · ${c.minutes ? plural(c.minutes, "minute") : "under a minute"}`
                  : `Invited ${when(c.invited_at)} · ${stateText(c)}`}
                {c.extra_time && " · Asked for extra time"}
                {c.ended_early && " · Ended early by the candidate"}
              </p>
            </div>
            {c.state === "review" && (
              <div className="row">
                <button className="b" onClick={() => setDeciding(false)}>
                  Not Now
                </button>
                <button className="b p" onClick={() => setDeciding(true)}>
                  Move Forward
                </button>
              </div>
            )}
            {(c.state === "invited" || c.state === "started") && (
              <>
                {c.state === "invited" && !c.link_ended && (
                  <button
                    className="b g"
                    disabled={busy}
                    onClick={() =>
                      void run(async () => {
                        await api.post(`/interviews/${id}/end-link`);
                        changed();
                      })
                    }
                  >
                    End Link
                  </button>
                )}
                <button className="b" onClick={() => setLinking(true)}>
                  Make New Link
                </button>
              </>
            )}
          </div>
          {c.decision && (
            <div className="ask stack">
              <div className="row">
                <span className="sp">
                  <b>{c.decision.forward ? "Moved forward" : "Not now"}</b>
                  <small>
                    {c.decision.by} · {when(c.decision.at)}
                  </small>
                </span>
                <button className="b g" onClick={() => setLinking(true)}>
                  Make New Link
                </button>
                <button className="b g" onClick={() => setDeciding(c.decision!.forward)}>
                  Change
                </button>
              </div>
              {c.decision.message && <p className="words m">{c.decision.message}</p>}
              <p className="s">
                They see this when they open their link and sign in. No email was sent.
              </p>
            </div>
          )}
          {c.state === "invited" ? (
            <p className="m">Their answers appear here when they start.</p>
          ) : (
            c.questions.map((q, i) => (
              <section key={q.id} className="said" aria-label={`Question ${i + 1}`}>
                <h2>
                  {i + 1}. {q.text}
                </h2>
                <p className="s">
                  <b>A good answer shows:</b> {q.looking_for}
                </p>
                {q.said.map(
                  (part, n) =>
                    (part.answer !== null || part.follow_up) && (
                      <div key={n} className="stack tight">
                        {part.follow_up && (
                          <p className="m">
                            <b>AI follow-up:</b> {part.asked}
                          </p>
                        )}
                        {part.answer === null ? (
                          <p className="s">No answer.</p>
                        ) : (
                          <blockquote className="words">{part.answer}</blockquote>
                        )}
                      </div>
                    ),
                )}
                {q.state !== "answered" && <p className="s">{NO_ANSWER[q.state]}</p>}
              </section>
            ))
          )}
        </>
      )}
      {c && (
        <div className="row said">
          <p className="s sp">
            {c.delete_at
              ? `Pevok deletes this candidate on ${when(c.delete_at)}.`
              : "Kept until someone deletes it."}
          </p>
          <button
            className="b"
            disabled={busy}
            onClick={() =>
              void run(async () =>
                download(`${c.name}.json`, await api.post<object>(`/interviews/${id}/export`)),
              )
            }
          >
            Download Copy
          </button>
          <button className="b g" onClick={() => setDeleting(true)}>
            Delete Candidate
          </button>
        </div>
      )}
      {c && deleting && (
        <Dialog title={`Delete ${c.name}?`} onClose={() => setDeleting(false)}>
          <p>
            This removes their answers, your decision and their link for everyone. Their account
            goes too, unless they have another interview. It cannot be undone.
          </p>
          <Problem text={failed} />
          <div>
            <button
              className="b p"
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  await api.remove(`/interviews/${id}`);
                  go("/hire/candidates");
                  onChange();
                })
              }
            >
              Delete for Good
            </button>
          </div>
        </Dialog>
      )}
      {c && deciding !== null && (
        <Decide
          candidate={c}
          start={deciding}
          onClose={() => setDeciding(null)}
          onDone={() => {
            setDeciding(null);
            changed();
          }}
        />
      )}
      {c && linking && (
        <NewLink
          id={id}
          name={c.name}
          onClose={() => {
            setLinking(false);
            changed();
          }}
        />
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
  onClose,
  onDone,
}: {
  candidate: Report;
  start: boolean;
  onClose: () => void;
  onDone: () => void;
}) {
  const [forward, setForward] = useState(start);
  const [message, setMessage] = useState(
    candidate.decision?.message ?? (start ? WORDS.yes : WORDS.no),
  );
  const { busy, problem, run } = useRun();
  function choose(next: boolean) {
    // Only replace our own words, never theirs.
    if (message === (forward ? WORDS.yes : WORDS.no)) setMessage(next ? WORDS.yes : WORDS.no);
    setForward(next);
  }
  return (
    <Dialog title={`Tell ${candidate.name}`} onClose={onClose}>
      <form
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          void run(async () => {
            await api.post(`/interviews/${candidate.id}/decision`, { forward, message });
            onDone();
          });
        }}
      >
        <div className="tabs" role="group" aria-label="Decision">
          <button type="button" aria-pressed={forward} onClick={() => choose(true)}>
            Move forward
          </button>
          <button type="button" aria-pressed={!forward} onClick={() => choose(false)}>
            Not now
          </button>
        </div>
        <label>
          Message
          <textarea
            rows={5}
            maxLength={2000}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
          />
        </label>
        <p className="s">
          They see this on their link after signing in,{" "}
          {candidate.delete_at ? `until ${when(candidate.delete_at)}` : "for at least 30 days"}.
          Pevok does not send emails yet, so tell them to look.
        </p>
        <Problem text={problem} />
        <div>
          <button className="b p" disabled={busy}>
            {forward ? "Show and Move Forward" : "Show and Close"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
