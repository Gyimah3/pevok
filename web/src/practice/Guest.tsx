import { useEffect, useRef, useState } from "react";
import { Notice } from "../brand";
import { Loading } from "../feedback";
import { go, Link } from "../inside/parts";
import { Asking, Compare, RoomFrame } from "./Asking";
import { api, type Bank, type Practice, type Question } from "./client";

const PLACE = "pevok.guest";
const FIRST = "s3";

interface Given {
  question_id: string;
  text: string;
  seconds: number;
}

/** The answer waits in this tab only. The server gets it once there is an account. */
export const hasGuestAnswer = () => sessionStorage.getItem(PLACE) !== null;

export async function takeGuestAnswer(): Promise<Practice | null> {
  const given = sessionStorage.getItem(PLACE);
  if (!given) return null;
  const kept = await api.post<Practice>("/practices/keep", JSON.parse(given) as Given);
  sessionStorage.removeItem(PLACE);
  return kept;
}

function asked({ checks, questions }: Bank): Question {
  const { texts, ...found } = questions.find((q) => q.id === FIRST)!;
  return { ...found, text: texts[0], checks: found.checks.map((c) => checks[c]!), answers: [] };
}

/** One question before making an account. */
export function Guest() {
  const [question, setQuestion] = useState<Question | null>(null);
  const [failed, setFailed] = useState(false);
  const [text, setText] = useState(() => {
    const given = sessionStorage.getItem(PLACE);
    return given ? (JSON.parse(given) as Given).text : "";
  });
  const [sent, setSent] = useState(hasGuestAnswer);
  const began = useRef(Date.now());
  const load = async () => {
    setFailed(false);
    try {
      setQuestion(asked(await api.get<Bank>("/questions")));
      began.current = Date.now();
    } catch {
      setFailed(true);
    }
  };
  useEffect(() => void load(), []);
  if (!question)
    return (
      <Notice title={failed ? "We cannot reach Pevok" : "Getting your question"}>
        {failed ? (
          <div>
            <button className="b p" onClick={() => void load()}>
              Try Again
            </button>
          </div>
        ) : (
          <Loading rows={2} />
        )}
      </Notice>
    );
  const leave = (
    <Link className="b" href="/practice">
      Leave
    </Link>
  );
  return (
    <RoomFrame title="One question" at={0} of={1} buttons={leave}>
      {sent ? (
        <Compare question={question} answer={text} done="Only on this device so far">
          <button className="b" onClick={() => setSent(false)}>
            Try Again
          </button>
          <button className="b p" onClick={() => go("/practice/join")}>
            Create Account to Keep This
          </button>
        </Compare>
      ) : (
        <Asking
          question={question}
          text={text}
          onText={setText}
          sending={false}
          problem={null}
          hints
          onSend={() => {
            const seconds = Math.min(3600, Math.round((Date.now() - began.current) / 1000));
            const given: Given = { question_id: question.id, text, seconds };
            sessionStorage.setItem(PLACE, JSON.stringify(given));
            setSent(true);
          }}
        />
      )}
    </RoomFrame>
  );
}
