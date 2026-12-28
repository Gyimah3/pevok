import { useEffect, useRef, useState, type ReactNode } from "react";
import { Button } from "../feedback";
import { Icon, Mark } from "../parts";
import type { Check, Question } from "./client";
import { clockWords } from "./job";

const LONGEST = 20_000;

/** The top of the room, and one thing in the middle. */
export function RoomFrame({
  title,
  at,
  of,
  clock,
  buttons,
  children,
}: {
  title: string;
  at: number;
  of: number;
  clock?: { seconds: number; used: number; real: boolean };
  buttons: ReactNode;
  children: ReactNode;
}) {
  const low = clock?.real && clock.seconds - clock.used < 30;
  return (
    <main className="solo sky room">
      <header>
        <div className="sp">
          <b>{title}</b>
          <small>
            Question {at + 1} of {of}
          </small>
        </div>
        {clock && (
          <span className={`clock${low ? " warn" : ""}`} role="timer">
            <span className="hide">
              {clock.used > clock.seconds ? "Over the planned time: " : "Time left: "}
            </span>
            {clockWords(clock.seconds, clock.used)}
          </span>
        )}
        {buttons}
      </header>
      <div className="pb" aria-hidden="true">
        {Array.from({ length: of }, (_, i) => (
          <i key={i} className={i < at ? "done" : i === at ? "now" : ""} />
        ))}
      </div>
      <div className="mid">
        <div className="talk">
          <div>{children}</div>
        </div>
      </div>
    </main>
  );
}

export function Asking({
  question,
  text,
  onText,
  sending,
  problem,
  hints,
  onSend,
  children,
}: {
  question: Question;
  text: string;
  onText: (text: string) => void;
  sending: boolean;
  problem: string | null;
  /** Whether someone who is stuck may ask for help. */
  hints: boolean;
  onSend: () => void;
  /** Buttons on the right, such as Skip. */
  children?: ReactNode;
}) {
  const box = useRef<HTMLTextAreaElement>(null);
  const [hint, setHint] = useState(false);
  useEffect(() => {
    const at = box.current;
    at?.focus();
    at?.setSelectionRange(at.value.length, at.value.length);
  }, []);
  const ready = text.trim() !== "" && !sending;
  return (
    <>
      <p className="by">
        <Mark />
        Interviewer
      </p>
      <h1>{question.text}</h1>
      {hint && (
        <div className="hint card" role="status">
          <b>You could begin with</b>
          <p>“{question.opening}”</p>
        </div>
      )}
      <div className="ans card">
        <textarea
          ref={box}
          aria-label="Your answer"
          placeholder="Type your answer"
          maxLength={LONGEST}
          value={text}
          readOnly={sending}
          onChange={(e) => onText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && ready) onSend();
          }}
        />
        <div className="row">
          <small className="sp">Ctrl or ⌘ + Enter sends</small>
          <Button className="b p" busy={sending} disabled={!ready} doing="Saving" onClick={onSend}>
            Send Answer
          </Button>
        </div>
      </div>
      <div role="alert">{problem && <p className="bad">{problem}</p>}</div>
      <div className="row">
        {hints && !hint && (
          <button className="b g" onClick={() => setHint(true)}>
            Give Me a Hint
          </button>
        )}
        <span className="sp" />
        {children}
      </div>
    </>
  );
}

/** What a good answer to this question shows, for the person to compare with their own. */
export const Checks = ({ checks }: { checks: Check[] }) => (
  <ul className="checks">
    {checks.map(({ name, advice }) => (
      <li key={name}>
        <Icon name="aim" />
        <span>
          <b>{name}</b>
          <span className="m">{advice}</span>
        </span>
      </li>
    ))}
  </ul>
);

export const Example = ({ words }: { words: string | null }) =>
  words && (
    <details className="eg">
      <summary>
        See an example answer
        <Icon name="chevron" />
      </summary>
      <p>{words}</p>
    </details>
  );

/** After an answer: the person's own words, next to what a good answer shows. */
export function Compare({
  question,
  answer,
  done = "Answer saved",
  children,
}: {
  question: Question;
  answer: string;
  done?: string;
  children: ReactNode;
}) {
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => title.current?.focus(), []);
  return (
    <>
      <p className="by">
        <Icon name="check" />
        {done}
      </p>
      <h1 ref={title} tabIndex={-1}>
        Does your answer show these three things?
      </h1>
      <section className="card cmp">
        <Checks checks={question.checks} />
        <div className="mine">
          <small>{question.text}</small>
          <p className="words">{answer}</p>
        </div>
        <Example words={question.example} />
      </section>
      <div className="row ends">{children}</div>
    </>
  );
}
