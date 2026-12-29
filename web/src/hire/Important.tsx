import { useState } from "react";
import type { DraftQuestion, Important } from "./client";
import { Dialog } from "./parts";
import "./report.css";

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

/** What the results show first. We suggest them, so nobody has to choose. */
export function MostImportant({
  questions,
  chosen,
  onChoose,
}: {
  questions: DraftQuestion[];
  chosen: Important[];
  onChoose: (chosen: Important[]) => void;
}) {
  const [choosing, setChoosing] = useState(false);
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
      <button className="b" onClick={() => setChoosing(true)}>
        Change
      </button>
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
