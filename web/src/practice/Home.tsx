import { useState } from "react";
import { Loading } from "../feedback";
import { Choices, Do, go, Link, Page, Problem } from "../inside/parts";
import { Icon, plural } from "../parts";
import { Rows } from "./Progress";
import {
  api,
  EXAMPLE_JOB,
  KINDS,
  pageOf,
  start,
  useLoad,
  type Bank,
  type Me,
  type Overview,
  type Practice,
  type Row,
} from "./client";
import type { Page as Pages } from "../inside/load";
import { kindsFor } from "./job";

const WARM_UP = ["s3", "p1", "k1"];

export function Home({ me }: { me: Me }) {
  const { data, problem, load } = useLoad<Overview>("/overview");
  const recent = useLoad<Pages<Row>>("/practices");
  const begun = !!recent.data?.rows.length;
  return (
    <Page path={[["Home"]]}>
      <div className="head">
        <h1>Hi {me.name.split(" ")[0]}</h1>
      </div>
      <Quick />
      <Problem text={problem ?? recent.problem} />
      {data?.open && (
        <CarryOn
          practice={data.open}
          onGone={async () => {
            await Promise.all([load(), recent.load()]);
          }}
        />
      )}
      {!recent.data ? (
        !recent.problem && <Loading rows={3} />
      ) : begun ? (
        <section className="card box">
          <div className="over">
            <h2>Recent practices</h2>
            <Link className="b g" href="/practice/progress">
              View All
              <Icon name="right" />
            </Link>
          </div>
          <Rows rows={recent.data.rows.slice(0, 3)} />
        </section>
      ) : (
        <WarmUp />
      )}
    </Page>
  );
}

function Quick() {
  const [title, setTitle] = useState("");
  const [minutes, setMinutes] = useState<number>(10);
  const [missing, setMissing] = useState(false);
  const [busy, setBusy] = useState(false);
  const begin = async () => {
    if (!title.trim()) {
      setMissing(true);
      document.getElementById("job")?.focus();
      return;
    }
    setBusy(true);
    try {
      go(pageOf(await start({ title, minutes, kinds: kindsFor(title) })));
    } finally {
      setBusy(false);
    }
  };
  return (
    <form
      className="card quick"
      onSubmit={(event) => {
        event.preventDefault();
        if (!busy) event.currentTarget.querySelector<HTMLButtonElement>(".b.p")?.click();
      }}
    >
      <label htmlFor="job">What job do you want to practise for?</label>
      <div className="go">
        <input
          id="job"
          maxLength={80}
          autoComplete="off"
          value={title}
          placeholder={EXAMPLE_JOB}
          aria-describedby={missing ? "nojob" : undefined}
          onChange={(e) => {
            setTitle(e.target.value);
            setMissing(false);
          }}
        />
        <Do className="b p" doing="Starting" work={begin}>
          Start Now
        </Do>
      </div>
      {missing && (
        <p id="nojob" className="bad" role="alert">
          Write a job first.
        </p>
      )}
      <div className="row">
        <Choices
          label="How long"
          options={[
            [5, "5 min"],
            [10, "10 min"],
            [20, "20 min"],
          ]}
          value={minutes}
          onChange={setMinutes}
        />
        <span className="sp" />
        <Link
          className="b g"
          href={`/practice/new${title.trim() ? `?job=${encodeURIComponent(title.trim())}` : ""}`}
        >
          Choose More
        </Link>
      </div>
    </form>
  );
}

function CarryOn({ practice, onGone }: { practice: Practice; onGone: () => Promise<void> }) {
  const { at, questions } = practice;
  return (
    <section className="card box carry">
      <h2>Carry on</h2>
      <p className="big">{questions[at]!.text}</p>
      {practice.draft && <p className="m words">{practice.draft}</p>}
      <div className="pb" aria-hidden="true">
        {questions.map((q, i) => (
          <i key={q.id} className={i < at ? "done" : i === at ? "now" : ""} />
        ))}
      </div>
      <div className="row">
        <small className="sp">
          {practice.title}, question {at + 1} of {questions.length}
        </small>
        <Do
          className="b g"
          doing="Ending"
          done="Practice finished. Your answers are kept"
          work={async () => {
            await api.post(`/practices/${practice.id}/end`);
            await onGone();
          }}
        >
          End It
        </Do>
        <Do
          className="b p"
          doing="Opening"
          work={async () => {
            await api.post(`/practices/${practice.id}/resume`);
            go(pageOf(practice));
          }}
        >
          Continue
        </Do>
      </div>
    </section>
  );
}

function WarmUp() {
  const { data, problem } = useLoad<Bank>("/questions");
  if (!data) return problem ? <Problem text={problem} /> : <Loading rows={3} />;
  return (
    <section className="card box">
      <h2>Or warm up with one question</h2>
      <div className="rows">
        {WARM_UP.map((id) => {
          const q = data.questions.find((found) => found.id === id)!;
          return (
            <Do
              key={id}
              className="per"
              doing="Starting"
              work={async () =>
                go(pageOf(await start({ title: "One question", question_ids: [id] })))
              }
            >
              <span className="sp">
                <b>{q.texts[0]}</b>
                <small>{KINDS[q.kind][0]}, about 4 min</small>
              </span>
              <Icon name="right" />
            </Do>
          );
        })}
      </div>
      <p className="s">
        {plural(data.questions.length, "question")} in all, under{" "}
        <Link href="/practice/questions">Questions</Link>.
      </p>
    </section>
  );
}
