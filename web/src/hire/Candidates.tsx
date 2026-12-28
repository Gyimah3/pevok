import { useState } from "react";
import { download } from "../api";
import { Button, Loading, say } from "../feedback";
import { More, type Item } from "../inside/menu";
import { plural } from "../parts";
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
import { Choices, Dialog, go, Link, None, Page as Frame, Pages, Problem, useRun } from "./parts";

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

const Status = ({ c }: { c: Candidate }) => {
  const look = c.state === "review" ? " wait-for" : c.forward ? " mo" : "";
  return <span className={`tag${look}`}>{stateText(c)}</span>;
};

type Items = (c: Candidate) => Item[];

/** What can be done with a candidate, and the dialogs that belong to it. */
export function useCandidates({
  onChange,
  onGone = onChange,
  inside = false,
}: {
  onChange: () => void;
  onGone?: () => void;
  /** Whether the candidate's own page is the one that is open. */
  inside?: boolean;
}) {
  const [asking, setAsking] = useState<{ what: "link" | "delete"; c: Candidate } | null>(null);
  const items: Items = (c) => {
    const all: Item[] = [
      { name: "Open", icon: "right", run: () => go(`/hire/candidates/${c.id}`) },
      { name: "Make New Link", icon: "again", run: () => setAsking({ what: "link", c }) },
      {
        name: "End Link",
        icon: "close",
        done: "Link ended. Nobody can open it now",
        run: async () => {
          await api.post(`/interviews/${c.id}/end-link`);
          onChange();
        },
      },
      {
        name: "Download Copy",
        icon: "save",
        done: "Copy downloaded",
        run: async () =>
          download(`${c.name}.json`, await api.post<object>(`/interviews/${c.id}/export`)),
      },
      {
        name: "Delete Candidate",
        icon: "bin",
        bad: true,
        run: () => setAsking({ what: "delete", c }),
      },
    ];
    const useless = [
      inside && "Open",
      // Nothing is left to do with a link until someone decides.
      c.state === "review" && "Make New Link",
      (c.state !== "invited" || c.link_ended) && "End Link",
    ];
    return all.filter(({ name }) => !useless.includes(name));
  };
  const dialogs = (
    <>
      {asking?.what === "link" && (
        <NewLink
          id={asking.c.id}
          name={asking.c.name}
          onClose={() => {
            setAsking(null);
            onChange();
          }}
        />
      )}
      {asking?.what === "delete" && (
        <DeleteCandidate
          c={asking.c}
          onClose={() => setAsking(null)}
          onDone={() => {
            setAsking(null);
            onGone();
          }}
        />
      )}
    </>
  );
  return { items, dialogs };
}

function DeleteCandidate({
  c,
  onClose,
  onDone,
}: {
  c: Candidate;
  onClose: () => void;
  onDone: () => void;
}) {
  const { busy, problem, run } = useRun();
  return (
    <Dialog title={`Delete ${c.name}?`} onClose={onClose}>
      <p>
        This removes their answers, your decision and their link for everyone. Their account goes
        too, unless they have another interview. It cannot be undone.
      </p>
      <Problem text={problem} />
      <div>
        <Button
          className="b danger"
          busy={busy}
          doing="Deleting"
          onClick={() =>
            void run(async () => {
              await api.remove(`/interviews/${c.id}`);
              onDone();
              say("Candidate deleted");
            })
          }
        >
          Delete for Good
        </Button>
      </div>
    </Dialog>
  );
}

export function Candidates(props: { overview: Overview | null; onChange: () => void }) {
  const asked = new URLSearchParams(location.search).get("show");
  const [show, setShow] = useState<Show>(TABS.find(([key]) => key === asked)?.[0] ?? "all");
  const counts = props.overview?.counts;
  return (
    <Frame title="Candidates" about="Everyone you invited, newest first.">
      <Requests {...props} />
      <Choices
        label="Show"
        look="seg full"
        options={TABS.map(([key, name]) => [key, `${name} ${counts?.[key] ?? ""}`] as const)}
        value={show}
        onChange={setShow}
      />
      <CandidateList
        key={show}
        filter={`show=${show}`}
        empty={
          show === "all"
            ? ["Nobody yet", "Open an interview to invite someone."]
            : ["Nobody here", "Choose another group above."]
        }
        onChange={props.onChange}
      />
    </Frame>
  );
}

export function CandidateList({
  filter,
  empty,
  one = false,
  onChange,
}: {
  filter: string;
  empty: readonly [title: string, about: string];
  /** Whether they are all from one interview, so its name is not repeated. */
  one?: boolean;
  onChange: () => void;
}) {
  const [after, setAfter] = useState("");
  const { data, problem, load } = useLoad<Page<Candidate>>(
    `/interviews?${filter}${after.replace("?", "&")}`,
    true,
  );
  const { items, dialogs } = useCandidates({
    onChange: () => {
      void load();
      onChange();
    },
  });
  return (
    <>
      <Problem text={problem} />
      {!data && !problem && <Loading rows={4} as="list" />}
      {data?.rows.length === 0 && <None title={empty[0]} about={empty[1]} />}
      {!!data?.rows.length && <People rows={data.rows} items={items} one={one} />}
      <Pages after={after} next={data?.next ?? null} onMove={setAfter} />
      {dialogs}
    </>
  );
}

const lastStep = (c: Candidate) =>
  c.finished_at ? `Finished ${when(c.finished_at)}` : `Invited ${when(c.invited_at)}`;

export const People = ({
  rows,
  items,
  one = false,
}: {
  rows: Candidate[];
  items: Items;
  one?: boolean;
}) => (
  <div className="card table">
    <table>
      <thead>
        <tr>
          <th>Candidate</th>
          {!one && <th className="desk">Interview</th>}
          <th className="n">Status</th>
          <th className="n desk">Last step</th>
          <th className="k">
            <span className="hide">More</span>
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map((c) => (
          <tr key={c.id}>
            <td>
              <Link className="go" href={`/hire/candidates/${c.id}`}>
                {c.name}
              </Link>
              <small className="desk">{c.email}</small>
              <small className="thin">{one ? lastStep(c) : c.title}</small>
            </td>
            {!one && <td className="desk">{c.title}</td>}
            <td className="n">
              <Status c={c} />
            </td>
            <td className="n desk">{lastStep(c)}</td>
            <td className="k">
              <More of={c.name} items={items(c)} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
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
  const changed = () => {
    void load();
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
  return (
    <Frame
      from={["Candidates", "/hire/candidates"]}
      title={c?.name}
      about={c && `${c.title}, ${c.email}`}
      beside={c && <More of={c.name} items={items(c)} />}
      actions={
        c?.state === "review" && (
          <>
            <span className="saved">Pevok never decides. You do.</span>
            <button className="b" onClick={() => setDeciding(false)}>
              Not Now
            </button>
            <button className="b p" onClick={() => setDeciding(true)}>
              Move Forward
            </button>
          </>
        )
      }
    >
      <Problem text={problem} />
      {!c && !problem && <Loading rows={4} tall />}
      {c && (
        <div className="read">
          {c.state === "invited" ? (
            <None title="No answers yet" about="They appear here when this person starts." />
          ) : (
            <div className="card">
              {c.questions.map((q, i) => (
                <section key={q.id} className="a" aria-label={`Question ${i + 1}`}>
                  <span className="num">{i + 1}</span>
                  <h2>{q.text}</h2>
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
                            <p className="s">No answer.</p>
                          ) : (
                            <blockquote className="words">{part.answer}</blockquote>
                          )}
                        </div>
                      ),
                  )}
                  {q.state !== "answered" && <p className="aside">{NO_ANSWER[q.state]}</p>}
                  <p className="s">
                    A good answer shows: {q.looking_for.split("\n").filter(Boolean).join(" · ")}
                  </p>
                </section>
              ))}
            </div>
          )}
          <aside className="stack near">
            {c.decision && (
              <section className="card pad">
                <h2>{c.decision.forward ? "Moved forward" : "Not now"}</h2>
                <p className="s">
                  {c.decision.by}, {when(c.decision.at)}
                </p>
                {c.decision.message && <p className="words">{c.decision.message}</p>}
                <p className="s">
                  They see this when they open their link and sign in. No email was sent.
                </p>
                <button className="b" onClick={() => setDeciding(c.decision!.forward)}>
                  Change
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
