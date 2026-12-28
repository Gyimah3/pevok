import { useCallback, useEffect, useMemo, useState } from "react";
import { Account } from "./Account";
import { candidateApi, LinkEnded, type Info } from "./api";
import { Brand, Notice, type Company } from "./brand";
import { MyData } from "./MyData";
import { Do, Loading } from "./feedback";
import { Icon, plural } from "./parts";
import { Room } from "./Room";
import { Welcome } from "./Welcome";

export function App(props: { interviewKey: string | null }) {
  const [company, setCompany] = useState<Company | null>(null);
  return (
    <Brand value={company}>
      <Candidate {...props} onCompany={setCompany} />
    </Brand>
  );
}

function Candidate({
  interviewKey,
  onCompany,
}: {
  interviewKey: string | null;
  onCompany: (company: Company) => void;
}) {
  const api = useMemo(() => candidateApi(interviewKey ?? ""), [interviewKey]);
  const [info, setInfo] = useState<Info | null>(null);
  const [problem, setProblem] = useState<"link" | "server" | null>(interviewKey ? null : "link");
  const [deleted, setDeleted] = useState(false);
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
    if (interviewKey) void ask(api.get<Info>(""));
  }, [api, interviewKey]);
  useEffect(reload, [reload]);
  useEffect(() => {
    if (!info) return;
    document.title = `${info.title} · ${info.company}`;
    onCompany({ name: info.company, logo: info.logo });
  }, [info, onCompany]);

  if (deleted)
    return (
      <Notice title="Your answers are deleted">
        <p>The company can no longer read them here. You can close this page.</p>
      </Notice>
    );
  if (problem === "link" || !interviewKey)
    return (
      <Notice title="This link does not work any more">
        <p>It may have expired, or part of it may be missing. Open the link you were sent again.</p>
        {interviewKey ? (
          <AskNewLink onAsk={() => api.post<null>("/new-link")} />
        ) : (
          <p>If it still does not work, ask the company for a new one.</p>
        )}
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
      <Notice title="Opening your interview">
        <Loading rows={2} />
      </Notice>
    );

  const begun = info.status !== "ready";
  if (!begun && (!info.agreed || step === "welcome"))
    return (
      <Welcome
        info={info}
        failed={problem === "server"}
        onAgree={async (extraTime) => {
          if (await ask(api.post<Info>("/agree", { extra_time: extraTime, ai: info.ai })))
            setStep("ready");
        }}
        onPerson={() => ask(api.post<Info>("/person"))}
      />
    );
  if (info.account !== "ready" || !info.signed_in)
    return (
      <Account
        api={api}
        who={info}
        above={info.title}
        why="You need this to start, to come back later, and to see the decision."
        lost={`Ask ${info.company} to reset your sign-in.`}
        onChange={setInfo}
      />
    );
  if (info.decision)
    return (
      <Notice
        title={
          info.decision.forward
            ? `${info.company} would like to move forward`
            : `${info.company} will not move forward this time`
        }
        above={info.title}
      >
        {info.decision.message && <p className="words">{info.decision.message}</p>}
        <p className="m">A person at {info.company} made this decision.</p>
        <MyData api={api} onDeleted={() => setDeleted(true)} />
      </Notice>
    );
  if (begun || step === "room")
    return (
      <Room
        interviewKey={interviewKey}
        info={info}
        start={step === "room"}
        onSignIn={reload}
        myData={<MyData api={api} onDeleted={() => setDeleted(true)} />}
      />
    );
  return (
    <Notice title="Ready when you are" above={info.title}>
      <p>
        {plural(info.questions, "question")}, up to{" "}
        {plural(info.extra_time ? Math.round(info.minutes * 1.5) : info.minutes, "minute")}. The
        clock starts when you press Start. If your connection drops, you get back up to 2 minutes.
      </p>
      {info.watch && (
        <div className="told">
          <Icon name="live" />
          <p>
            <b>A person may watch</b>
            You will see a sign while they do. They see your typing, even words you delete
            {info.ai.length > 0 && ", and may suggest something for the AI to ask"}.
          </p>
        </div>
      )}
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

function AskNewLink({ onAsk }: { onAsk: () => Promise<null> }) {
  const [asked, setAsked] = useState(false);
  return (
    <>
      <div>
        <Do
          className="b p"
          disabled={asked}
          doing="Asking"
          work={async () => {
            await onAsk();
            setAsked(true);
          }}
        >
          {asked ? "Asked" : "Ask for a New Link"}
        </Do>
      </div>
      <div role="status">
        {asked && (
          <p className="m">
            If this link was real, the company can see your request. They will send you a new one.
          </p>
        )}
      </div>
    </>
  );
}
