import { useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import type { Info } from "./api";
import { Badge, Notice } from "./brand";
import { Connection } from "./connection";
import { Button, Loading, say } from "./feedback";
import { clockText, Icon, Mark } from "./parts";
import type { Question } from "./state";

const LONGEST = 20_000;
const DRAFT = "pevok.draft.";

const PROBLEMS: Record<string, string> = {
  time_up: "Your last answer arrived after the time was up, so it was not saved.",
  not_this_question: "Your last answer was not saved, because that question had already closed.",
};

function useConnection(key: string, start: boolean) {
  const [connection] = useState(() => {
    const scheme = location.protocol === "https:" ? "wss" : "ws";
    return new Connection(`${scheme}://${location.host}/live`, key, sessionStorage);
  });
  useEffect(() => {
    connection.open();
    if (start) connection.start();
    addEventListener("offline", connection.lost);
    addEventListener("online", connection.tryNow);
    return () => {
      removeEventListener("offline", connection.lost);
      removeEventListener("online", connection.tryNow);
      connection.close();
    };
  }, [connection, start]);
  return [connection, useSyncExternalStore(connection.subscribe, connection.read)] as const;
}

function useTimeLeft(endsAt: number | null): number {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    if (endsAt === null) return;
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(timer);
  }, [endsAt]);
  return endsAt === null ? 0 : Math.max(0, endsAt - now);
}

export function Room({
  interviewKey,
  info,
  start,
  onSignIn,
  myData,
}: {
  interviewKey: string;
  info: Info;
  start: boolean;
  onSignIn: () => void;
  /** Shown once the answers are in. */
  myData: ReactNode;
}) {
  const [connection, { status, state, pending, problem, watchers }] = useConnection(
    interviewKey,
    start,
  );
  const [transcript, setTranscript] = useState(false);
  const left = useTimeLeft(state.endsAt);
  const leaving = useRef<HTMLDialogElement>(null);
  const { question } = state;
  const who = info.ai.length ? "AI interviewer" : "Interviewer";

  useEffect(() => {
    if (status === "signed_out") onSignIn();
  }, [status, onSignIn]);

  // Only once the server has it, so "saved" is always true.
  const waiting = useRef(false);
  useEffect(() => {
    if (pending === null && waiting.current && !problem) say("Answer saved");
    waiting.current = pending !== null;
  }, [pending, problem]);

  const skipped = useRef<number | null>(null);
  const turn = question?.turn;
  useEffect(() => {
    if (skipped.current === null || (turn === skipped.current && !state.finished)) return;
    skipped.current = null;
    say("Question skipped");
  }, [turn, state.finished]);

  if (status === "refused")
    return (
      <Notice title="This link has ended">
        <p>The answers you sent are saved.</p>
      </Notice>
    );
  if (status === "signed_out") return <Notice title="Sign in to continue" />;
  if (state.finished)
    return (
      <Notice title="Answers submitted" done>
        <p>Your answers are with {info.company}. A person reads them and decides, not an AI.</p>
        <p className="m">
          You can close this page. Open your link again later to see the decision.
        </p>
        {myData}
      </Notice>
    );
  const offline = status === "offline";
  if (offline && !question)
    return (
      <Notice title="You are offline">
        <p>
          Your answers are saved. You get back up to 2 minutes of lost time in total. We are trying
          to reconnect.
        </p>
        <div>
          <button className="b p" onClick={connection.tryNow}>
            Try Now
          </button>
        </div>
      </Notice>
    );

  return (
    <main className="solo sky room">
      <header>
        <Badge name={info.company} logo={info.logo} />
        <div className="sp">
          <b>
            {info.title}
            <span className="of"> · {info.company}</span>
          </b>
          {state.lastNumber > 0 && (
            <small>
              Question {state.lastNumber} of {info.questions}
            </small>
          )}
        </div>
        <span className="eye" role="status">
          {watchers.length > 0 && (
            <>
              <Icon name="live" />
              {whoWatches(watchers, info.company)}
            </>
          )}
        </span>
        {question && !offline && (
          <span className={`clock${left < 30_000 ? " warn" : ""}`} role="timer">
            <span className="hide">Time left for this question: </span>
            {clockText(left)}
          </span>
        )}
        <button
          className="b g"
          aria-expanded={transcript}
          onClick={() => setTranscript(!transcript)}
        >
          Transcript
        </button>
        <button className="b" disabled={offline} onClick={() => leaving.current?.showModal()}>
          End
        </button>
      </header>
      <div className="pb" aria-hidden="true">
        {Array.from({ length: info.questions }, (_, i) => (
          <i
            key={i}
            className={i + 1 < state.lastNumber ? "done" : i + 1 === state.lastNumber ? "now" : ""}
          />
        ))}
      </div>
      <div className="mid">
        <div className="talk">
          <div>
            <div role="status" className="notes">
              {problem && <p className="prev warn">{PROBLEMS[problem] ?? "That was not saved."}</p>}
              {state.timeWasUp && !problem && (
                <p className="prev">Time was up for the last question, so we moved on.</p>
              )}
              {state.skipped && question && !question.follow_up && (
                <p className="prev">
                  An optional question was skipped to save time. It does not count against you.
                </p>
              )}
            </div>
            {offline && (
              <div className="card off">
                <div>
                  <h2>You are offline</h2>
                  <p className="m">
                    Keep writing, your words are kept here. You get back up to 2 minutes of lost
                    time in total.
                  </p>
                </div>
                <button className="b" onClick={connection.tryNow}>
                  Try Now
                </button>
              </div>
            )}
            <p className="by">
              <Mark />
              {who}
              {question?.follow_up && " · follow-up"}
            </p>
            <div aria-live="polite">
              <h1>{question?.text ?? (state.started ? "One moment" : "Getting ready")}</h1>
              {question?.easier && (
                <p className="m">Not knowing is fine. Try this related one, or skip it.</p>
              )}
            </div>
            {!question && <Loading rows={2} />}
            {question && (
              <Answer
                key={question.turn}
                question={question}
                sending={pending !== null}
                problem={problem}
                offline={offline}
                timeUp={!offline && state.endsAt !== null && Date.now() >= state.endsAt}
                onType={(text) => connection.typing(question.turn, text)}
                onSend={(text) => connection.answer(question.turn, text)}
                onPass={() => {
                  skipped.current = question.turn;
                  connection.pass(question.turn);
                }}
              />
            )}
          </div>
        </div>
        {transcript && (
          <aside className="tr" aria-label="Transcript">
            <div className="row">
              <h2 className="sp">Transcript</h2>
              <button
                className="b g i"
                aria-label="Close transcript"
                onClick={() => setTranscript(false)}
              >
                <Icon name="close" />
              </button>
            </div>
            {state.lines.map((line, i) => (
              <div key={i}>
                <b>{line.who === "ai" ? who : "You"}</b>
                {line.text}
              </div>
            ))}
          </aside>
        )}
      </div>
      <dialog ref={leaving} aria-labelledby="leave">
        <h2 id="leave">End the interview now?</h2>
        <p>The answers you sent are kept. You cannot come back to the other questions.</p>
        <form method="dialog" className="row">
          <button className="b p">Keep Going</button>
          <button className="b g" onClick={() => connection.end()}>
            End Interview
          </button>
        </form>
      </dialog>
    </main>
  );
}

function whoWatches(names: string[], company: string): string {
  const known = names.filter(Boolean);
  if (!known.length)
    return names.length > 1
      ? `People from ${company} are watching`
      : `Someone from ${company} is watching`;
  if (known.length === 1 && names.length === 1) return `${known[0]} is watching`;
  if (known.length === 2 && names.length === 2) return `${known.join(" and ")} are watching`;
  return `${known[0]} and others are watching`;
}

function Answer({
  question,
  sending,
  problem,
  timeUp,
  offline,
  onType,
  onSend,
  onPass,
}: {
  question: Question;
  sending: boolean;
  problem: string | null;
  timeUp: boolean;
  offline: boolean;
  onType: (text: string) => void;
  onSend: (text: string) => void;
  onPass: () => void;
}) {
  const place = DRAFT + question.turn;
  const [text, setText] = useState(() => sessionStorage.getItem(place) ?? "");
  const box = useRef<HTMLTextAreaElement>(null);
  const sent = useRef(false);
  const skipping = useRef<HTMLDialogElement>(null);

  useEffect(() => box.current?.focus(), []);
  useEffect(() => onType(text), [text]);

  function send() {
    if (!text.trim() || sending || offline || sent.current) return;
    sent.current = true;
    onSend(text);
  }

  // An answer that was refused may be sent again.
  useEffect(() => {
    if (problem) sent.current = false;
  }, [problem]);

  // When the time runs out, send what is there instead of losing it.
  useEffect(() => {
    if (timeUp) send();
  }, [timeUp]);

  return (
    <>
      <div className="ans card">
        <textarea
          ref={box}
          aria-label="Your answer"
          placeholder="Type your answer"
          maxLength={LONGEST}
          value={text}
          readOnly={sending || timeUp}
          onChange={(e) => {
            setText(e.target.value);
            sessionStorage.setItem(place, e.target.value);
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) send();
          }}
        />
        <div className="row">
          <small className="sp">Ctrl or ⌘ + Enter sends</small>
          <Button
            className="b p"
            busy={sending}
            disabled={!text.trim() || timeUp || offline}
            doing="Saving"
            onClick={send}
          >
            Send Answer
          </Button>
        </div>
      </div>
      <div className="row">
        <span className="sp" />
        <button
          className="b g"
          disabled={sending || timeUp || offline}
          onClick={() => skipping.current?.showModal()}
        >
          Skip Question
        </button>
      </div>
      <dialog ref={skipping} aria-labelledby="skip">
        <h2 id="skip">Skip this question?</h2>
        <p>You cannot come back to it.{text.trim() && " What you wrote here is not sent."}</p>
        <form method="dialog" className="row">
          <button className="b p">Keep Answering</button>
          <button className="b g" disabled={offline} onClick={onPass}>
            Skip It
          </button>
        </form>
      </dialog>
    </>
  );
}
