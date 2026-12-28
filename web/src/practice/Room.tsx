import { useCallback, useEffect, useRef, useState } from "react";
import { explain, newId, Refused } from "../api";
import { Notice } from "../brand";
import { say } from "../feedback";
import { noticeSignOut } from "../inside/load";
import { Do, go } from "../inside/parts";
import { plural } from "../parts";
import { Asking, Compare, RoomFrame } from "./Asking";
import { api, type Practice } from "./client";
import { SaveIt } from "./SaveIt";

const CHECK_IN = 10_000;
const AFTER_TYPING = 1_000;
const TRY_AGAIN = 3_000;

/** Counts on from what the server last said. The server's count is the one that is kept. */
function useUsed(practice: Practice): [used: number, correct: (used: number) => void] {
  const [base, setBase] = useState(() => ({ used: practice.used, at: Date.now() }));
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    setBase({ used: practice.used, at: Date.now() });
    setNow(Date.now());
  }, [practice]);
  useEffect(() => {
    if (!practice.running) return;
    const timer = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(timer);
  }, [practice.running]);
  const passed = practice.running ? Math.max(0, now - base.at) / 1000 : 0;
  const correct = useCallback((used: number) => setBase({ used, at: Date.now() }), []);
  return [base.used + passed, correct];
}

export function Room({
  practice,
  onChange,
}: {
  practice: Practice;
  onChange: (practice: Practice) => void;
}) {
  const { id, at, real, running } = practice;
  const question = practice.questions[at]!;
  const last = question.answers.at(-1);
  const place = `pevok.practice.${id}.${at}`;
  const base = `/practices/${id}`;

  const [again, setAgain] = useState(false);
  const [text, setText] = useState(() => sessionStorage.getItem(place) ?? practice.draft);
  const [sending, setSending] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const message = useRef("");
  const ending = useRef<HTMLDialogElement>(null);
  const [used, correct] = useUsed(practice);

  const post = <T,>(path: string, body?: object) =>
    api.post<T>(base + path, body).catch(noticeSignOut);

  function write(words: string) {
    setText(words);
    sessionStorage.setItem(place, words);
    // Other words are another answer, so they need another name.
    message.current = "";
  }

  // The page checks in with the words so far: it keeps them, and it keeps the clock right.
  const words = useRef(text);
  words.current = text;
  useEffect(() => {
    if (!running) return;
    const checkIn = () =>
      void api.post<{ number: number }>(`${base}/draft`, { draft: words.current }).then(
        ({ number }) => correct(number),
        () => undefined, // The next one tries again, and the words are also in this tab.
      );
    const timer = setInterval(checkIn, CHECK_IN);
    return () => clearInterval(timer);
  }, [running, base, correct]);
  useEffect(() => {
    if (!running || sending || text === practice.draft) return;
    const timer = setTimeout(
      () => void api.post(`${base}/draft`, { draft: text }).catch(() => undefined),
      AFTER_TYPING,
    );
    return () => clearTimeout(timer);
  }, [text, running, sending, base, practice.draft]);

  /** Shows what the server now has. A new question starts empty. */
  function show(next: Practice) {
    if (next.at !== at || next.state === "finished") {
      sessionStorage.removeItem(place);
      setText("");
    }
    setAgain(false);
    onChange(next);
  }

  async function send(): Promise<"saved" | "refused" | "unsent"> {
    setSending(true);
    setProblem(null);
    message.current ||= newId();
    try {
      const body = { number: at, text, message_id: message.current };
      const next = await post<Practice>("/answer", body);
      sessionStorage.removeItem(place);
      setText("");
      say("Answer saved");
      show(next);
      return "saved";
    } catch (error) {
      setProblem(explain(error));
      return error instanceof Refused ? "refused" : "unsent";
    } finally {
      setSending(false);
    }
  }

  const finish = async () => {
    show(await post<Practice>("/end"));
    say("Practice finished");
  };

  // Like the real one: when the time is up, what is there is sent and the practice ends.
  const over = real && used >= practice.seconds;
  const closing = useRef(false);
  const close = async () => {
    if (closing.current) return;
    closing.current = true;
    try {
      const sent = text.trim() ? await send() : "saved";
      // Ending now would lose these words, so they wait for the connection.
      if (sent === "unsent") throw new TypeError();
      show(await post<Practice>("/end"));
      if (sent === "saved") say("Time is up. Your answers are saved");
      else say("Time is up. Your last answer came too late to be saved", true);
    } catch (error) {
      setProblem(explain(error));
      closing.current = false;
      setTimeout(() => setCloses((n) => n + 1), TRY_AGAIN);
    }
  };
  const [closes, setCloses] = useState(0);
  useEffect(() => {
    if (over) void close();
  }, [over, closes]);

  if (!running)
    return (
      <Notice title="Paused" above={practice.title}>
        <p>The clock has stopped and your words are kept.</p>
        <div className="row">
          <Do
            className="b p"
            doing="Opening"
            work={async () => onChange(await post<Practice>("/resume"))}
          >
            Continue
          </Do>
          <button className="b" onClick={() => go("/practice")}>
            Go Home
          </button>
        </div>
      </Notice>
    );

  const more = at + 1 < practice.questions.length;
  const move = async () => show(await post<Practice>("/next", { number: at }));
  return (
    <RoomFrame
      title={practice.title}
      at={at}
      of={practice.questions.length}
      clock={{ seconds: practice.seconds, used, real }}
      buttons={
        <>
          {!real && (
            <Do
              className="b g"
              doing="Pausing"
              work={async () => onChange(await post<Practice>("/pause", { draft: text }))}
            >
              Pause
            </Do>
          )}
          <button className="b" onClick={() => ending.current?.showModal()}>
            End
          </button>
        </>
      }
    >
      {last && !again ? (
        <Compare key={`${at}-${last.message_id}`} question={question} answer={last.text}>
          <SaveIt practice={practice} number={at} answer={last} onChange={onChange} />
          <span className="sp" />
          <button
            className="b"
            onClick={() => {
              write(last.text);
              setAgain(true);
            }}
          >
            Try Again
          </button>
          <Do className="b p" doing="Opening" work={move}>
            {more ? "Next Question" : "Finish"}
          </Do>
        </Compare>
      ) : (
        <Asking
          key={at}
          question={question}
          text={text}
          onText={write}
          sending={sending || over}
          problem={problem}
          hints={!real}
          onSend={() => void send()}
        >
          {again ? (
            <button
              className="b g"
              onClick={() => {
                write("");
                setAgain(false);
              }}
            >
              Keep the First One
            </button>
          ) : (
            <Do
              className="b g"
              doing="Skipping"
              done="Skipped. You can still answer it afterwards"
              work={move}
            >
              Skip
            </Do>
          )}
        </Asking>
      )}
      <dialog ref={ending} aria-labelledby="ending">
        <h2 id="ending">End this practice?</h2>
        <p>
          The answers you sent are kept.{" "}
          {more &&
            `You can still answer the other ${plural(practice.questions.length - at - 1, "question")} afterwards. `}
          {text.trim() && "What you are writing now is not sent."}
        </p>
        <form method="dialog" className="row">
          <button className="b p">Keep Going</button>
          <Do className="b g" doing="Ending" work={finish}>
            End Practice
          </Do>
        </form>
      </dialog>
    </RoomFrame>
  );
}
