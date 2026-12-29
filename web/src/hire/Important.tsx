import { useState } from "react";
import { Button } from "../feedback";
import { useLoad, type DraftQuestion, type Important, type Settings } from "./client";
import { Dialog, Problem, useRun } from "./parts";
import "./report.css";

/** Follow-ups kept ready: for each question, by the words of the point. */
export type Ready = Record<string, Record<string, string>>;

/** The same number as MOST_IMPORTANT on the server. */
const MOST = 5;

/** The points of a question, as the server reads them. */
const pointsOf = (q: DraftQuestion) =>
  [
    ...new Set(
      q.looking_for.split("\n").map((line) =>
        line
          .trim()
          .replace(/^[-*•]+/, "")
          .trim(),
      ),
    ),
  ]
    .filter(Boolean)
    .slice(0, 6);

const same = (a: Important, b: Important) => a.question === b.question && a.point === b.point;

/** After an edit, a chosen point keeps its place under its new words. */
export function follow(
  chosen: Important[],
  before: DraftQuestion,
  after: DraftQuestion,
): Important[] {
  const [old, now] = [pointsOf(before), pointsOf(after)];
  if (old.length !== now.length) return chosen;
  return chosen.map((i) => {
    const at = i.question === before.id ? old.indexOf(i.point) : -1;
    return at < 0 || now.includes(i.point) ? i : { ...i, point: now[at]! };
  });
}

/** After an edit, a follow-up kept ready stays with its point. */
export function keep(before: DraftQuestion, after: DraftQuestion): DraftQuestion {
  const [old, now] = [pointsOf(before), pointsOf(after)];
  if (!after.deeper || old.length !== now.length) return after;
  const deeper = Object.entries(after.deeper).map(([point, ask]) => {
    const at = old.indexOf(point);
    return [at < 0 || now.includes(point) ? point : now[at]!, ask];
  });
  return { ...after, deeper: Object.fromEntries(deeper) };
}

/** The questions with these follow-ups kept ready. An empty one is taken away. */
export const withReady = (questions: DraftQuestion[], ready: Ready): DraftQuestion[] =>
  questions.map((q) => {
    if (!ready[q.id]) return q;
    const all = Object.entries({ ...q.deeper, ...ready[q.id] });
    return { ...q, deeper: Object.fromEntries(all.filter(([, ask]) => ask.trim())) };
  });

/** What the results show first. We suggest them, so nobody has to choose. */
export function MostImportant({
  questions,
  chosen,
  onChoose,
  followUps,
  write,
  onReady,
}: {
  questions: DraftQuestion[];
  chosen: Important[];
  onChoose: (chosen: Important[]) => void;
  followUps: boolean;
  /** One request to the Main AI. It changes nothing until the employer saves. */
  write: (model: string) => Promise<Ready>;
  onReady: (ready: Ready) => void;
}) {
  const [choosing, setChoosing] = useState(false);
  const [preparing, setPreparing] = useState(false);
  const all = questions.flatMap((q) => pointsOf(q).map((point) => ({ question: q.id, point })));
  const shown = all.filter((one) => chosen.some((other) => same(one, other)));
  if (!all.length) return null;
  return (
    <section className="card pad">
      <h2>Shown first in results</h2>
      <ul className="first">
        {shown.map((i) => (
          <li key={`${i.question} ${i.point}`}>{i.point}</li>
        ))}
      </ul>
      <p className="s">Every result starts with these. Pick what matters most to you.</p>
      <div className="row">
        <button className="b" onClick={() => setChoosing(true)}>
          Change
        </button>
        {followUps && (
          <button className="b" onClick={() => setPreparing(true)}>
            Follow-Ups
          </button>
        )}
      </div>
      {preparing && (
        <FollowUps
          questions={questions}
          points={shown}
          write={write}
          onClose={() => setPreparing(false)}
          onSave={(ready) => {
            onReady(ready);
            setPreparing(false);
          }}
        />
      )}
      {choosing && (
        <Choose
          questions={questions}
          start={shown}
          onClose={() => setChoosing(false)}
          onSave={(next) => {
            onChoose(next);
            setChoosing(false);
          }}
        />
      )}
    </section>
  );
}

/** One question kept ready for each point, for when the AI has no good one of its own. */
function FollowUps({
  questions,
  points,
  write,
  onClose,
  onSave,
}: {
  questions: DraftQuestion[];
  points: Important[];
  write: (model: string) => Promise<Ready>;
  onClose: () => void;
  onSave: (ready: Ready) => void;
}) {
  const model = useLoad<Settings>("/settings").data?.model;
  const { busy, problem, run } = useRun();
  const [asks, setAsks] = useState(() =>
    points.map((i) => questions.find((q) => q.id === i.question)?.deeper?.[i.point] ?? ""),
  );
  const empty = asks.some((ask) => !ask.trim());
  const fill = () =>
    run(async () => {
      const ready = await write(model!);
      setAsks((now) =>
        now.map((ask, n) => ask.trim() || (ready[points[n]!.question]?.[points[n]!.point] ?? "")),
      );
    });
  return (
    <Dialog title="Follow-ups" onClose={onClose}>
      <p className="m">
        Everyone gets a follow-up on these questions when there is time. The AI writes it from their
        answer. If it has no good one, Pevok asks yours.
      </p>
      <div className="choose">
        {questions.map((q, number) => (
          <fieldset key={q.id} hidden={!points.some((i) => i.question === q.id)}>
            <legend>
              {number + 1}. {q.text}
            </legend>
            {points.map(
              (i, n) =>
                i.question === q.id && (
                  <label key={i.point} className="f">
                    {i.point}
                    <textarea
                      rows={1}
                      maxLength={400}
                      disabled={busy}
                      value={asks[n]}
                      placeholder="For example: What made you sure of that?"
                      onChange={(e) => setAsks(asks.with(n, e.target.value))}
                    />
                  </label>
                ),
            )}
          </fieldset>
        ))}
      </div>
      {empty && model && (
        <p className="s">
          Write with AI sends these questions to {model} once. It may cost money. Your own words
          stay.
        </p>
      )}
      <Problem text={problem} />
      <div className="row">
        {empty && model && (
          <Button className="b" busy={busy} doing="Writing" onClick={() => void fill()}>
            Write with AI
          </Button>
        )}
        <button
          className="b p last"
          disabled={busy}
          onClick={() => {
            const ready: Ready = {};
            points.forEach((i, n) => {
              ready[i.question] = { ...ready[i.question], [i.point]: asks[n]! };
            });
            onSave(ready);
          }}
        >
          Save
        </button>
      </div>
    </Dialog>
  );
}

function Choose({
  questions,
  start,
  onClose,
  onSave,
}: {
  questions: DraftQuestion[];
  start: Important[];
  onClose: () => void;
  onSave: (chosen: Important[]) => void;
}) {
  const [picked, setPicked] = useState(start);
  const full = picked.length >= MOST;
  return (
    <Dialog title="What matters most?" onClose={onClose}>
      <p className="m">
        Choose up to {MOST}. Results show these first. The rest stay inside each question.
      </p>
      <div className="choose">
        {questions.map((q, i) => (
          <fieldset key={q.id} hidden={!pointsOf(q).length}>
            <legend>
              {i + 1}. {q.text || "New question"}
            </legend>
            {pointsOf(q).map((point) => {
              const one = { question: q.id, point };
              const on = picked.some((other) => same(one, other));
              return (
                <label key={point} className="ck">
                  <input
                    type="checkbox"
                    checked={on}
                    disabled={!on && full}
                    onChange={() =>
                      setPicked(on ? picked.filter((o) => !same(o, one)) : [...picked, one])
                    }
                  />
                  <span>{point}</span>
                </label>
              );
            })}
          </fieldset>
        ))}
      </div>
      <div className="row">
        <span className="s sp" role="status">
          {picked.length} of {MOST} chosen{full && ". Remove one to choose another"}
        </span>
        <button className="b p" disabled={!picked.length} onClick={() => onSave(picked)}>
          Save
        </button>
      </div>
    </Dialog>
  );
}
