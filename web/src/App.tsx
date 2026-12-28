import { useCallback, useEffect, useState } from "react";
import { Account } from "./Account";
import { get, LinkEnded, post, type Info } from "./api";
import { Notice, plural } from "./parts";
import { Room } from "./Room";
import { Welcome } from "./Welcome";

export function App({ interviewKey }: { interviewKey: string | null }) {
  const [info, setInfo] = useState<Info | null>(null);
  const [problem, setProblem] = useState<"link" | "server" | null>(interviewKey ? null : "link");
  const [step, setStep] = useState<"welcome" | "ready" | "room" | null>(null);

  async function ask(request: Promise<Info>): Promise<boolean> {
    try {
      setInfo(await request);
      setProblem(null);
      return true;
    } catch (error) {
      setProblem(error instanceof LinkEnded ? "link" : "server");
      return false;
    }
  }

  const reload = useCallback(() => {
    if (interviewKey) void ask(get<Info>(interviewKey, ""));
  }, [interviewKey]);
  useEffect(reload, [reload]);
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
          <button className="b p" onClick={reload}>
            Try Again
          </button>
        </div>
      </Notice>
    ) : (
      <Notice title="Opening your interview" />
    );

  const begun = info.status !== "ready";
  if (!begun && (!info.agreed || step === "welcome"))
    return (
      <Welcome
        info={info}
        failed={problem === "server"}
        onAgree={async (extraTime) => {
          if (await ask(post<Info>(interviewKey, "/agree", { extra_time: extraTime })))
            setStep("ready");
        }}
        onPerson={() => ask(post<Info>(interviewKey, "/person"))}
      />
    );
  if (info.account !== "ready" || !info.signed_in)
    return <Account interviewKey={interviewKey} info={info} onInfo={setInfo} />;
  if (begun || step === "room")
    return (
      <Room interviewKey={interviewKey} info={info} start={step === "room"} onSignIn={reload} />
    );
  return (
    <Notice title="Ready when you are" above={`${info.title} · ${info.company}`}>
      <p>
        {plural(info.questions, "question")}, up to{" "}
        {plural(info.extra_time ? Math.round(info.minutes * 1.5) : info.minutes, "minute")}. The
        clock starts when you press Start. If your connection drops, you get back up to 2 minutes.
      </p>
      <div className="row">
        <button className="b p wide" onClick={() => setStep("room")}>
          Start
        </button>
        <button className="b g" onClick={() => setStep("welcome")}>
          Back
        </button>
      </div>
    </Notice>
  );
}
