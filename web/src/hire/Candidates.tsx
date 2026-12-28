import { useState } from "react";
import { download } from "../api";
import { Button, Loading, say } from "../feedback";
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
import { Requests } from "./Interviews";
import { NewLink } from "./NewLink";
import { Choices, Dialog, Do, go, Link, Page as Frame, Problem, useRun, Pages } from "./parts";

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
  if (c.state === "review") return "tag li";
  return c.state === "decided" && c.forward ? "tag mo" : "tag";
}

export function Candidates(props: { overview: Overview | null; onChange: () => void }) {
  const asked = new URLSearchParams(location.search).get("show");
  const [show, setShow] = useState<Show>(TABS.find(([key]) => key === asked)?.[0] ?? "all");
  const counts = props.overview?.counts;
  return (
    <Frame path={[["Candidates"]]}>
      <h1>Candidates</h1>
      <Requests {...props} />
      <Choices
        label="Show"
        look="seg"
        options={TABS.map(([key, name]) => [key, `${name} ${counts?.[key] ?? ""}`] as const)}
        value={show}
        onChange={setShow}
      />
      <CandidateList
        key={show}
        filter={`show=${show}`}
        empty={show === "all" ? "Nobody yet. Open an interview to invite someone." : "Nobody here."}
      />
    </Frame>
  );
}

export function CandidateList({ filter, empty }: { filter: string; empty: string }) {
  const [after, setAfter] = useState("");
  const { data, problem } = useLoad<Page<Candidate>>(
    `/interviews?${filter}${after.replace("?", "&")}`,
    true,
  );
  return (
    <>
      <Problem text={problem} />
      {!data && !problem && <Loading rows={4} />}
      {data?.rows.length === 0 && (
        <div className="card none">
          <p className="m">{empty}</p>
        </div>
      )}
      {!!data?.rows.length && <People rows={data.rows} className="card people" />}
      <Pages after={after} next={data?.next ?? null} onMove={setAfter} />
    </>
  );
}

export const People = ({ rows, className }: { rows: Candidate[]; className: string }) => (
  <div className={className}>
    {rows.map((c) => (
      <Link
        key={c.id}
        className={`per${c.state === "review" ? " wait-for" : ""}`}
        href={`/hire/candidates/${c.id}`}
      >
        <span className="sp">
          <b>{c.name}</b>
          <small>
            {c.title},{" "}
            {c.finished_at ? `finished ${when(c.finished_at)}` : `invited ${when(c.invited_at)}`}
          </small>
        </span>
        <span className={chip(c)}>{stateText(c)}</span>
        <Icon name="right" />
      </Link>
    ))}
  </div>
);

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
    <Frame path={[["Candidates", "/hire/candidates"], [c?.name ?? "Candidate"]]}>
      <Problem text={problem ?? failed} />
      {!c && !problem && <Loading rows={4} tall />}
      {c && (
        <>
          <div className="head">
            <div>
              <h1>{c.name}</h1>
              <p className="m">
                {c.title}, {c.email}
              </p>
            </div>
            {(c.state === "invited" || c.state === "started") && (
              <>
                {c.state === "invited" && !c.link_ended && (
                  <Do
                    className="b g"
                    doing="Ending the link"
                    done="Link ended. Nobody can open it now"
                    work={async () => {
                      await api.post(`/interviews/${id}/end-link`);
                      changed();
                    }}
                  >
                    End Link
                  </Do>
                )}
                <button className="b" onClick={() => setLinking(true)}>
                  Make New Link
                </button>
              </>
            )}
          </div>
          <div className="read">
            <div className="stack">
              {c.state === "invited" ? (
                <div className="card none">
                  <p className="m">Their answers appear here when they start.</p>
                </div>
              ) : (
                c.questions.map((q, i) => (
                  <section key={q.id} className="card a" aria-label={`Question ${i + 1}`}>
                    <h2 className="asked">
                      <span className="n">{i + 1}</span>
                      {q.text}
                    </h2>
                    {q.said.map(
                      (part, n) =>
                        (part.answer !== null || part.follow_up) && (
                          <div key={n} className="stack tight">
                            {part.follow_up && (
                              <p className="aside">
                                <b>AI follow-up:</b> {part.asked}
                              </p>
                            )}
                            {part.answer === null ? (
                              <p className="aside">No answer.</p>
                            ) : (
                              <blockquote className="words">{part.answer}</blockquote>
                            )}
                          </div>
                        ),
                    )}
                    {q.state !== "answered" && <p className="aside">{NO_ANSWER[q.state]}</p>}
                    <p className="aim">
                      <b>A good answer shows:</b> {q.looking_for}
                    </p>
                  </section>
                ))
              )}
            </div>
            <aside className="stack stick">
              {c.state === "review" && (
                <section className="card dec">
                  <h2>Your decision</h2>
                  <p className="s">You write what they read. Pevok never decides.</p>
                  <button className="b p wide" onClick={() => setDeciding(true)}>
                    Move Forward
                  </button>
                  <button className="b wide" onClick={() => setDeciding(false)}>
                    Not Now
                  </button>
                </section>
              )}
              {c.decision && (
                <section className="card dec">
                  <h2>{c.decision.forward ? "Moved forward" : "Not now"}</h2>
                  <p className="s">
                    {c.decision.by}, {when(c.decision.at)}
                  </p>
                  {c.decision.message && <p className="words">{c.decision.message}</p>}
                  <p className="s">
                    They see this when they open their link and sign in. No email was sent.
                  </p>
                  <div className="row">
                    <button className="b" onClick={() => setDeciding(c.decision!.forward)}>
                      Change
                    </button>
                    <button className="b g" onClick={() => setLinking(true)}>
                      Make New Link
                    </button>
                  </div>
                </section>
              )}
              <section className="card dec">
                <h2>Details</h2>
                <dl className="kv">
                  <Fact name="Invited" value={when(c.invited_at)} />
                  {c.finished_at ? (
                    <>
                      <Fact name="Finished" value={when(c.finished_at)} />
                      <Fact
                        name="Time used"
                        value={c.minutes ? plural(c.minutes, "minute") : "Under a minute"}
                      />
                    </>
                  ) : (
                    <Fact name="Now" value={stateText(c)} />
                  )}
                  {c.extra_time && <Fact name="Extra time" value="Asked for it" />}
                  {c.ended_early && <Fact name="Ended early" value="By the candidate" />}
                  <Fact
                    name="Deleted on"
                    value={c.delete_at ? when(c.delete_at) : "When someone deletes it"}
                  />
                </dl>
                <Do
                  doing="Preparing the copy"
                  done="Copy downloaded"
                  work={async () =>
                    download(`${c.name}.json`, await api.post<object>(`/interviews/${id}/export`))
                  }
                >
                  Download Copy
                </Do>
                <button className="b g bad" onClick={() => setDeleting(true)}>
                  Delete Candidate
                </button>
              </section>
            </aside>
          </div>
        </>
      )}
      {c && deleting && (
        <Dialog title={`Delete ${c.name}?`} onClose={() => setDeleting(false)}>
          <p>
            This removes their answers, your decision and their link for everyone. Their account
            goes too, unless they have another interview. It cannot be undone.
          </p>
          <Problem text={failed} />
          <div>
            <Button
              className="b p"
              busy={busy}
              doing="Deleting"
              onClick={() =>
                void run(async () => {
                  await api.remove(`/interviews/${id}`);
                  go("/hire/candidates");
                  onChange();
                  say("Candidate deleted");
                })
              }
            >
              Delete for Good
            </Button>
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
    </Frame>
  );
}

const Fact = ({ name, value }: { name: string; value: string }) => (
  <div>
    <dt>{name}</dt>
    <dd>{value}</dd>
  </div>
);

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
            say(`Decision saved. ${candidate.name} can see it now`);
          });
        }}
      >
        <Choices
          label="Decision"
          look="seg"
          options={[
            ["yes", "Move forward"],
            ["no", "Not now"],
          ]}
          value={forward ? "yes" : "no"}
          onChange={(value) => choose(value === "yes")}
        />
        <label className="f">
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
          <Button className="b p" busy={busy} doing="Saving your decision">
            {forward ? "Show and Move Forward" : "Show and Close"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
