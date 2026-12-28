import { useEffect, useRef, useState, useSyncExternalStore, type FormEvent } from "react";
import { explain, Refused } from "../api";
import { Button, Loading, say } from "../feedback";
import { Icon, Logo, Mark, type IconName } from "../parts";
import { api, SIGNED_OUT } from "./client";
import { Clock } from "./Clock";
import "./live.css";
import { Link, Problem, useRun } from "./parts";
import { WatchLine, type Snapshot, type View } from "./watching";

type Panel = "shown" | "answers" | "hint" | "activity";
const PANELS: [Panel, string, IconName][] = [
  ["shown", "Shown", "points"],
  ["answers", "Answers", "chat"],
  ["hint", "Hint", "hint"],
  ["activity", "Activity", "clock"],
];

const useWatch = (id: string) => {
  const [line] = useState(() => {
    const scheme = location.protocol === "https:" ? "wss" : "ws";
    return new WatchLine(`${scheme}://${location.host}/watch`, id);
  });
  useEffect(() => {
    line.open();
    addEventListener("offline", line.lost);
    addEventListener("online", line.open);
    return () => {
      removeEventListener("offline", line.lost);
      removeEventListener("online", line.open);
      line.close();
    };
  }, [line]);
  return [line, useSyncExternalStore(line.subscribe, line.read)] as const;
};

export function Watch({ id }: { id: string }) {
  const [line, now] = useWatch(id);
  const [panel, setPanel] = useState<Panel>("shown");
  // Kept here, so looking at another panel does not lose it.
  const [draft, setDraft] = useState<Draft>({ text: "", question: "" });
  const { status, view } = now;
  useEffect(() => {
    if (status === "signed_out") dispatchEvent(new Event(SIGNED_OUT));
  }, [status]);

  if (!view || status === "over" || status === "not_told" || status === "signed_out")
    return <Apart id={id} now={now} onTry={line.open} />;
  const first = view.name.split(" ")[0]!;
  const running = view.question !== null && view.online && status === "live";
  return (
    <main className="watch">
      <header>
        <Link className="back" href="/hire/live" aria-label="Back to Live">
          <Mark />
        </Link>
        <div>
          <h1>{view.name}</h1>
          <p>{view.title}</p>
        </div>
        <span className="eye" role="status">
          {status === "lost" ? (
            <span className="tag wait-for">Your connection was lost. Trying again</span>
          ) : view.online ? (
            <>
              <Icon name="live" />
              {first} can see that you are watching
            </>
          ) : (
            <span className="tag wait-for">{first} lost the connection</span>
          )}
          {view.asked_for_person && <span className="tag wait-for">Asked for a person</span>}
        </span>
      </header>
      <div className="both">
        <TheirPage now={now} view={view} running={running} />
        <aside aria-label={PANELS.find(([key]) => key === panel)?.[1]}>
          {panel === "shown" && <Shown view={view} />}
          {panel === "answers" && <Answers view={view} />}
          {panel === "hint" && <Hint id={id} view={view} draft={draft} onDraft={setDraft} />}
          {panel === "activity" && <Activity view={view} />}
        </aside>
      </div>
      <footer>
        <span className="time">
          <b>
            <Clock left={view.left} since={now.at} running={running} />
          </b>{" "}
          left <i /> Question {view.number} of {view.questions}
        </span>
        <div className="controls" role="group" aria-label="What to show">
          {PANELS.map(([key, name, icon]) => (
            <button key={key} aria-pressed={panel === key} onClick={() => setPanel(key)}>
              <Icon name={icon} />
              <span>{name}</span>
            </button>
          ))}
        </div>
        <Link className="stop" href="/hire/live">
          Stop Watching
        </Link>
      </footer>
    </main>
  );
}

/** Before there is anything to watch, or after. */
function Apart({ id, now, onTry }: { id: string; now: Snapshot; onTry: () => void }) {
  const { status, view } = now;
  const finished = view?.finished;
  return (
    <main className="watch apart">
      <Logo />
      {status === "not_told" ? (
        <>
          <h1>You cannot watch this one</h1>
          <p>This candidate was not told that someone may watch. New invitations tell them.</p>
        </>
      ) : status === "over" ? (
        <>
          <h1>{finished ? `${view.name} has finished` : "This interview is not going on now"}</h1>
          {finished && <p>Every answer is saved.</p>}
        </>
      ) : status === "signed_out" ? (
        <h1>Sign in to go on watching</h1>
      ) : status === "lost" ? (
        <>
          <h1>We cannot reach Pevok</h1>
          <p role="status">Trying again by itself.</p>
        </>
      ) : (
        <Loading rows={2} />
      )}
      <div className="row">
        {finished && (
          <Link className="b p" href={`/hire/candidates/${id}`}>
            Read Answers
          </Link>
        )}
        {status === "signed_out" && (
          <button className="b p" onClick={onTry}>
            Watch Again
          </button>
        )}
        <Link className="b" href="/hire/live">
          Back to Live
        </Link>
      </div>
    </main>
  );
}

/** The candidate's own page as it is for them, drawn from small messages. */
function TheirPage({ now, view, running }: { now: Snapshot; view: View; running: boolean }) {
  const { question } = view;
  const typed = question && now.typing?.turn === question.turn ? now.typing.text : "";
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [typed]);
  return (
    <section className="theirs" aria-label="Their page">
      <div className="top">
        <b>{view.company}</b>
        <span>
          Question {view.number} of {view.questions}
        </span>
        {question && (
          <span className="tick">
            <Clock left={question.left} since={now.at} running={running} />
          </span>
        )}
      </div>
      <div className="inner">
        {question ? (
          <>
            {question.follow_up && <span className="tag li">Follow-up</span>}
            <h2>{question.text}</h2>
            <div className="box" ref={box}>
              {typed ? (
                <span className="words">{typed}</span>
              ) : (
                <span className="m">Nothing written yet</span>
              )}
              {running && <i className="caret" />}
            </div>
            <p className="s">
              Not sent yet. These words are not saved, and the AI never gets them.
            </p>
          </>
        ) : (
          <>
            <h2>The next question is on its way</h2>
            <Loading rows={2} />
          </>
        )}
      </div>
    </section>
  );
}

const POINT = {
  shown: ["Shown", "tag mo"],
  asked: ["Asked", "tag li"],
  not_yet: ["Not yet", "tag"],
} as const;

function Shown({ view }: { view: View }) {
  return (
    <>
      <h2>What they have shown</h2>
      <p className="s">
        {view.no_hint === "no_ai"
          ? "No AI takes part in this interview, so nothing is marked here."
          : "Found by the AI in their own words. It can miss things, and it is not a score."}
      </p>
      {view.shown.map((q, i) => (
        <details key={`${q.id}${i + 1 === view.number}`} open={i + 1 === view.number}>
          <summary>
            <span>{q.text}</span>
            {i + 1 === view.number && <span className="tag li">Now</span>}
          </summary>
          <ul>
            {q.points.map((point) => (
              <li key={point.text}>
                <span>
                  {point.text}
                  {point.words && <q>{point.words}</q>}
                </span>
                <span className={POINT[point.state][1]}>{POINT[point.state][0]}</span>
              </li>
            ))}
          </ul>
        </details>
      ))}
    </>
  );
}

function Answers({ view }: { view: View }) {
  const said = view.said.filter((turn) => turn.answer !== null);
  return (
    <>
      <h2>Answers so far</h2>
      {!said.length && <p className="m">Each answer appears here once they send it.</p>}
      {said.map((turn, i) => (
        <div key={i} className="turn">
          <h3>{turn.asked}</h3>
          <p className="words">{turn.answer}</p>
        </div>
      ))}
    </>
  );
}

const HINT = {
  waiting: "Used after this answer, if it still helps",
  asked: "The AI asked about it",
  answered: "They had already said it",
  not_used: "Not used",
} as const;

interface Draft {
  text: string;
  /** The question that was open when they began to write. */
  question: string;
}

function Hint({
  id,
  view,
  draft,
  onDraft,
}: {
  id: string;
  view: View;
  draft: Draft;
  onDraft: (draft: Draft) => void;
}) {
  const open = view.shown[view.number - 1]?.id ?? "";
  const { busy, problem, run } = useRun();
  const given = view.shown.flatMap((q) => q.hints).reverse();
  async function send(event: FormEvent) {
    event.preventDefault();
    if (await run(() => api.post(`/interviews/${id}/hint`, draft))) {
      onDraft({ text: "", question: "" });
      say("Hint sent to the AI");
    } else {
      onDraft({ ...draft, question: open });
    }
  }
  return (
    <>
      <h2>Hint to the AI interviewer</h2>
      {view.no_hint ? (
        <p className="m">{explain(new Refused(view.no_hint, 0))}</p>
      ) : (
        <form onSubmit={(event) => void send(event)}>
          <textarea
            aria-label="Hint"
            placeholder="Something to ask about, like: how they tested it"
            value={draft.text}
            maxLength={300}
            onChange={(e) =>
              onDraft({ text: e.target.value, question: draft.text ? draft.question : open })
            }
          />
          <p className="s">
            Only the AI sees it, never the candidate. It is checked for fairness first.
          </p>
          <Problem text={problem} />
          <Button className="b p" busy={busy} doing="Sending" disabled={!draft.text.trim()}>
            Send Hint
          </Button>
        </form>
      )}
      <ul className="given">
        {given.map((hint, i) => (
          <li key={given.length - i}>
            {hint.text}
            <small>{HINT[hint.state]}</small>
          </li>
        ))}
      </ul>
    </>
  );
}

const STEP: Record<string, string> = {
  question: "Question asked",
  follow_up: "The AI asked a follow-up",
  answer: "Answer sent",
  time_up: "Time was up",
  passed: "They skipped the question",
  skipped: "Left out to save time",
  hint: "You or a colleague sent a hint",
  follow_up_failed: "The AI could not answer, so we went on",
  finished: "Finished",
};

function Activity({ view }: { view: View }) {
  return (
    <>
      <h2>What happened</h2>
      <ul>
        {view.steps.map((step, i) => (
          <li key={view.steps.length - i}>
            <span>
              {STEP[step.kind] ?? step.kind}
              {step.number && <small>Question {step.number}</small>}
            </span>
            <time dateTime={step.at}>
              {new Date(step.at).toLocaleTimeString(undefined, {
                hour: "numeric",
                minute: "2-digit",
              })}
            </time>
          </li>
        ))}
      </ul>
    </>
  );
}
