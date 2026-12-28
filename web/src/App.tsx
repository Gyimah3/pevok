import { useEffect, useState } from "react";
import { call, LinkEnded, type Info } from "./api";
import { Notice } from "./parts";
import { Room } from "./Room";
import { Welcome } from "./Welcome";

export function App({ interviewKey }: { interviewKey: string | null }) {
  const [info, setInfo] = useState<Info | null>(null);
  const [problem, setProblem] = useState<"link" | "server" | null>(interviewKey ? null : "link");
  const [starting, setStarting] = useState(false);

  async function ask(path: "" | "/agree" | "/person", body?: object): Promise<boolean> {
    if (!interviewKey) return false;
    try {
      setInfo(await call(interviewKey, path, body));
      setProblem(null);
      return true;
    } catch (error) {
      setProblem(error instanceof LinkEnded ? "link" : "server");
      return false;
    }
  }

  useEffect(() => void ask(""), []);
  useEffect(() => {
    if (info) document.title = `${info.title} · ${info.company}`;
  }, [info]);

  if (problem === "link" || !interviewKey)
    return (
      <Notice title="This link does not work any more">
        <p>It may have expired, or part of it may be missing. Open the link you were sent again.</p>
        <p>If it still does not work, ask the company for a new one.</p>
      </Notice>
    );
  if (!info)
    return problem ? (
      <Notice title="We cannot reach the interview">
        <p>Check your internet connection. Nothing has started, so you lose no time.</p>
        <div>
          <button className="b p" onClick={() => void ask("")}>
            Try Again
          </button>
        </div>
      </Notice>
    ) : (
      <Notice title="Opening your interview" />
    );

  if (info.status !== "ready" || starting)
    return <Room interviewKey={interviewKey} info={info} start={starting} />;
  return (
    <Welcome
      info={info}
      failed={problem === "server"}
      onStart={async (extraTime) => {
        if (await ask("/agree", { extra_time: extraTime })) setStarting(true);
      }}
      onPerson={() => ask("/person")}
    />
  );
}
