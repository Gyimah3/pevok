import { useState, type CSSProperties } from "react";
import type { Info } from "./api";
import { MadeWith, Top } from "./brand";
import { Button } from "./feedback";
import { Icon, plural } from "./parts";

const COMPANIES: Record<string, string> = {
  openai: "OpenAI",
  anthropic: "Anthropic",
  google_genai: "Google",
  openrouter: "OpenRouter",
};

function whoReads(ai: string): string {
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
  const [busy, setBusy] = useState<"agree" | "person" | null>(null);
  const minutes = extraTime ? Math.round(info.minutes * 1.5) : info.minutes;

  async function run(which: "agree" | "person", action: () => Promise<unknown>) {
    setBusy(which);
    await action();
    setBusy(null);
  }

  return (
    <main className="solo sky" style={{ "--at": 0.62 } as CSSProperties}>
      <Top />
      <div className="offer">
        <div>
          <h1>
            {info.ai
              ? "Your interviewer is an AI. A\u00a0person decides."
              : "Your words. A\u00a0person decides."}
          </h1>
          <p>
            You answer in writing. Someone at {info.company} reads every answer and tells you what
            they decide. If time runs out, the rest does not count against you.
          </p>
          <details>
            <summary>
              What it checks and who sees it
              <Icon name="chevron" />
            </summary>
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
        </div>
        <div className="card">
          <div className="job">
            <span className="m">{info.company}</span>
            <h2>{info.title}</h2>
            <div className="tags">
              <span className="tag">{plural(info.questions, "question")}</span>
              <span className="tag">Up to {plural(minutes, "minute")}</span>
              <span className="tag">No camera or microphone</span>
            </div>
          </div>
          <div className="yes">
            <label className="ck">
              <input
                type="checkbox"
                checked={agreed}
                onChange={(e) => setAgreed(e.target.checked)}
              />
              <span>
                {info.ai
                  ? `I agree to be interviewed by an AI.${whoReads(info.ai)}`
                  : `I agree to be interviewed online by ${info.company}. No AI reads my answers.`}
              </span>
            </label>
            <label className="ck">
              <input
                type="checkbox"
                checked={extraTime}
                onChange={(e) => setExtraTime(e.target.checked)}
              />
              <span>I need extra time (half as much again)</span>
            </label>
            <Button
              className="b p wide"
              busy={busy === "agree"}
              disabled={!agreed || busy !== null}
              doing="Opening"
              onClick={() => void run("agree", () => onAgree(extraTime))}
            >
              Continue
              <Icon name="right" />
            </Button>
            {!info.person_asked && (
              <Button
                className="b g"
                busy={busy === "person"}
                disabled={busy !== null}
                doing="Asking"
                onClick={() => void run("person", onPerson)}
              >
                Ask for a Person Instead
              </Button>
            )}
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
        </div>
      </div>
      <MadeWith />
    </main>
  );
}
