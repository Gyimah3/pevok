import { useState } from "react";
import type { Info } from "./api";
import { Icon, Panel, plural, Top } from "./parts";
import { candidatePath } from "./path";

const COMPANIES: Record<string, string> = {
  openai: "OpenAI",
  anthropic: "Anthropic",
  google_genai: "Google",
  openrouter: "OpenRouter",
};

function whoReads(ai: string | null): string {
  if (ai === null) return "";
  if (ai === "ollama") return " An AI model run by the company reads my answers.";
  return ` My answers are sent to ${COMPANIES[ai] ?? ai}.`;
}

interface Props {
  info: Info;
  failed: boolean;
  onAgree: (extraTime: boolean) => Promise<void>;
  onPerson: () => Promise<boolean>;
}

export function Welcome({ info, failed, onAgree, onPerson }: Props) {
  const [agreed, setAgreed] = useState(info.agreed);
  const [extraTime, setExtraTime] = useState(info.extra_time);
  const [busy, setBusy] = useState(false);
  const minutes = extraTime ? Math.round(info.minutes * 1.5) : info.minutes;

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    await action();
    setBusy(false);
  }

  return (
    <div className="split">
      <main className="solo">
        <Top about={`${info.title} · ${info.company}`} />
        <div>
          <h1>
            Your interviewer is an AI.
            <br />
            <span className="hl">A person decides.</span>
          </h1>
          <ul className="facts">
            <li>
              <Icon name="clock" />
              <span>
                <b>
                  {plural(info.questions, "question")}, up to {plural(minutes, "minute")}
                </b>
                If time runs out, the rest does not count against you.
              </span>
            </li>
            <li>
              <Icon name="type" />
              <span>
                <b>You type your answers</b>
                No camera, no microphone.
              </span>
            </li>
            <li>
              <Icon name="people" />
              <span>
                <b>A person at {info.company} reads them</b>
                They tell you what they decide.
              </span>
            </li>
          </ul>
          <details>
            <summary>What it checks and who sees it</summary>
            <p>
              <b>Checks:</b> {info.checks.join(". ")}.
            </p>
            <p>
              <b>Never uses:</b> your face, accent, age, or how long you pause.
            </p>
            <p>
              <b>If your connection drops:</b> your answers are saved, and the clock gives you back
              up to 2 minutes in total.
            </p>
            <p>
              <b>How long they are kept:</b>{" "}
              {info.keep_days
                ? `${plural(info.keep_days, "day")} after your interview ends. Then they are deleted.`
                : `until ${info.company} deletes them.`}{" "}
              You can download or delete them yourself once you finish.
            </p>
            {/ngrok/.test(location.hostname) && (
              <p>
                <b>On the way:</b> everything you send passes through a service called ngrok.
              </p>
            )}
          </details>
          <div className="choices">
            <label className="sw">
              <input
                type="checkbox"
                className="tick"
                checked={agreed}
                onChange={(e) => setAgreed(e.target.checked)}
              />
              <span>I agree to be interviewed by an AI.{whoReads(info.ai)}</span>
            </label>
            <label className="sw">
              <input
                type="checkbox"
                className="tick"
                checked={extraTime}
                onChange={(e) => setExtraTime(e.target.checked)}
              />
              <span>I need extra time (half as much again)</span>
            </label>
          </div>
          <div className="row">
            <button
              className="b p wide"
              disabled={!agreed || busy}
              onClick={() => void run(() => onAgree(extraTime))}
            >
              Continue
            </button>
            {!info.person_asked && (
              <button className="b g" disabled={busy} onClick={() => void run(onPerson)}>
                Ask for a Person Instead
              </button>
            )}
          </div>
          {info.account === "none" && (
            <p className="s">
              Next, you create an account so you can come back and see the decision.
            </p>
          )}
          <div role="status">
            {failed && (
              <p className="bad">That did not work. Check your connection and try again.</p>
            )}
            {info.person_asked && (
              <p className="m">You asked for a person. {info.company} can see your request.</p>
            )}
          </div>
        </div>
      </main>
      <Panel path={candidatePath(info, minutes)} />
    </div>
  );
}
