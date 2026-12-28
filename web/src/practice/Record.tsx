import { useState } from "react";
import { newId, saveFile } from "../api";
import { Button, say } from "../feedback";
import { noticeSignOut, when } from "../inside/load";
import { Dialog, Do, go, Page, Problem, useRun } from "../inside/parts";
import { Icon, plural } from "../parts";
import { Checks, Example } from "./Asking";
import { api, minutesOf, pageOf, start, type Practice, type Question } from "./client";
import { SaveIt } from "./SaveIt";

interface Props {
  practice: Practice;
  onChange: (practice: Practice) => void;
}

/** What was said in a finished practice, next to what good answers show. */
export function Record({ practice, onChange }: Props) {
  const [deleting, setDeleting] = useState(false);
  const { questions } = practice;
  const answered = questions.filter((q) => q.answers.length).length;
  return (
    <Page path={[["Progress", "/practice/progress"], [practice.title]]}>
      <div className="head">
        <div>
          <h1>{practice.title}</h1>
          <p className="m">
            {when(practice.made_at)}, {minutesOf(practice.used)}, {answered} of{" "}
            {plural(questions.length, "question")} answered
          </p>
        </div>
      </div>
      <div className="read">
        <div className="stack">
          {questions.map((question, number) => (
            <Answered
              key={question.id}
              question={question}
              number={number}
              practice={practice}
              onChange={onChange}
            />
          ))}
        </div>
        <aside className="stack stick tight">
          <section className="card box">
            <h2>How to use this</h2>
            <p className="m">
              Read your answer, then look for each of the three things in it. If one is missing,
              answer again.
            </p>
            <p className="s">No AI has read your answers, so there are no marks.</p>
          </section>
          <Do
            className="b p"
            doing="Starting"
            work={async () => {
              const { title, level, real } = practice;
              const question_ids = questions.map((q) => q.id);
              go(pageOf(await start({ title, level, real, question_ids })));
            }}
          >
            <Icon name="again" />
            Practise Again
          </Do>
          <button
            className="b"
            onClick={() => {
              saveFile("pevok-practice.txt", asText(practice), "text/plain");
              say("Practice downloaded");
            }}
          >
            <Icon name="save" />
            Download
          </button>
          <button className="b g bad" onClick={() => setDeleting(true)}>
            <Icon name="bin" />
            Delete This Practice
          </button>
        </aside>
      </div>
      {deleting && (
        <Dialog title="Delete this practice?" onClose={() => setDeleting(false)}>
          <p>Its answers go for good. Answers under Saved stay.</p>
          <div className="row">
            <Do
              className="b p"
              doing="Deleting"
              done="Practice deleted"
              work={async () => {
                await api.remove(`/practices/${practice.id}`);
                go("/practice/progress", true);
              }}
            >
              Delete Practice
            </Do>
            <button className="b g" onClick={() => setDeleting(false)}>
              Keep It
            </button>
          </div>
        </Dialog>
      )}
    </Page>
  );
}

function asText({ title, made_at, questions }: Practice): string {
  const parts = questions.map((q, i) => {
    const said = q.answers.map((a, n) => (n ? `Try ${n + 1}:\n${a.text}` : a.text));
    return `${i + 1}. ${q.text}\n\n${said.join("\n\n") || "(skipped)"}`;
  });
  return [`${title}, ${when(made_at)}`, ...parts].join("\n\n\n") + "\n";
}

function Answered({
  question,
  number,
  practice,
  onChange,
}: Props & { question: Question; number: number }) {
  const { busy, problem, run } = useRun();
  const [text, setText] = useState<string | null>(null);
  const last = question.answers.at(-1);
  const earlier = question.answers.slice(0, -1);
  // A resend after a lost connection keeps its name; other words are another answer.
  const [message, setMessage] = useState("");
  const send = () => {
    const message_id = message || newId();
    setMessage(message_id);
    return run(async () => {
      const body = { number, text, message_id };
      const path = `/practices/${practice.id}/answer`;
      onChange(await api.post<Practice>(path, body).catch(noticeSignOut));
      setText(null);
      setMessage("");
      say("Answer saved");
    });
  };
  return (
    <article className="card a said">
      <h2 className="asked">
        <span className="n">{number + 1}</span>
        <span>{question.text}</span>
      </h2>
      {last ? (
        <blockquote className="words">{last.text}</blockquote>
      ) : (
        <p className="m">You skipped this one. That is fine.</p>
      )}
      {earlier.length > 0 && (
        <details className="eg">
          <summary>
            {earlier.length === 1 ? "1 earlier try" : `${earlier.length} earlier tries`}
            <Icon name="chevron" />
          </summary>
          {earlier.map((a) => (
            <p key={a.message_id} className="words">
              {a.text}
            </p>
          ))}
        </details>
      )}
      <div className="look">
        <small>A good answer shows</small>
        <Checks checks={question.checks} />
        <Example words={question.example} />
      </div>
      {text === null ? (
        <div className="row">
          <button className="b" onClick={() => setText(last?.text ?? "")}>
            {last ? "Answer Again" : "Answer It Now"}
          </button>
          {last && <SaveIt practice={practice} number={number} answer={last} onChange={onChange} />}
        </div>
      ) : (
        <form
          className="stack tight"
          onSubmit={(event) => {
            event.preventDefault();
            void send();
          }}
        >
          <label className="f">
            Your new answer
            <textarea
              rows={6}
              maxLength={20_000}
              autoFocus
              required
              value={text}
              onChange={(e) => {
                setText(e.target.value);
                setMessage("");
              }}
            />
          </label>
          <Problem text={problem} />
          <div className="row">
            <Button
              className="b p"
              busy={busy}
              disabled={!text.trim() || text === last?.text}
              doing="Saving"
            >
              Save New Answer
            </Button>
            <button type="button" className="b g" onClick={() => setText(null)}>
              Cancel
            </button>
          </div>
        </form>
      )}
    </article>
  );
}
