import { useEffect, useRef } from "react";
import { Icon } from "../parts";

/** The same number as MOST_POINTS on the server. */
const MOST = 6;

/** One thing on each line. The interviewer checks them one by one, so a list beats a paragraph. */
export function Points({
  text,
  followUps,
  onEdit,
}: {
  text: string;
  followUps: boolean;
  onEdit: (text: string) => void;
}) {
  const rows = text.split("\n");
  const list = useRef<HTMLOListElement>(null);
  const next = useRef<number | null>(null);
  useEffect(() => {
    if (next.current === null) return;
    const box = list.current?.querySelectorAll("textarea")[next.current];
    box?.focus();
    box?.setSelectionRange(box.value.length, box.value.length);
    next.current = null;
  });

  const change = (changed: string[], focus?: number) => {
    if (focus !== undefined) next.current = focus;
    onEdit(changed.join("\n").slice(0, 2000));
  };
  const add = (after: number) =>
    rows.length < MOST && change(rows.toSpliced(after + 1, 0, ""), after + 1);
  const remove = (at: number) =>
    rows.length > 1 ? change(rows.toSpliced(at, 1), Math.max(0, at - 1)) : change([""], 0);
  const write = (at: number, value: string) => {
    if (!value.includes("\n")) return change(rows.with(at, value));
    // A pasted list becomes one point for each line. What does not fit stays in the last one.
    const lines = value
      .split("\n")
      .map((line) => line.replace(/^\s*(?:[-*•]|\d+[.)])\s+/, "").trim())
      .filter(Boolean);
    const all = rows.toSpliced(at, 1, ...(lines.length ? lines : [""]));
    const fits = all.slice(0, MOST - 1);
    if (all.length >= MOST)
      fits.push(
        all
          .slice(MOST - 1)
          .filter(Boolean)
          .join(", "),
      );
    change(fits, Math.min(at + Math.max(lines.length, 1) - 1, fits.length - 1));
  };

  return (
    <div className="f points" role="group" aria-label="What a good answer shows">
      <span aria-hidden="true">What a good answer shows</span>
      <ol ref={list}>
        {rows.map((row, at) => (
          <li key={at}>
            <span className="dot" aria-hidden="true" />
            <textarea
              rows={1}
              aria-label={`Point ${at + 1}`}
              placeholder={at === 0 ? "For example: how they found the cause" : "One more thing"}
              value={row}
              onChange={(e) => write(at, e.target.value)}
              onKeyDown={(e) => {
                if (e.nativeEvent.isComposing) return;
                if (e.key === "Enter") {
                  e.preventDefault();
                  add(at);
                } else if (e.key === "Backspace" && !row && rows.length > 1) {
                  e.preventDefault();
                  remove(at);
                }
              }}
            />
            {(rows.length > 1 || row) && (
              <button
                type="button"
                className="b g i"
                aria-label={`Remove point ${at + 1}`}
                onClick={() => remove(at)}
              >
                <Icon name="close" />
              </button>
            )}
          </li>
        ))}
        {rows.length < MOST && (
          <li>
            <button type="button" className="onemore" onClick={() => add(rows.length - 1)}>
              <Icon name="plus" /> Add Point
            </button>
          </li>
        )}
      </ol>
      <small>
        {followUps && "If an answer misses one, the AI can ask about it. "}Candidates can read these
        before they start.
      </small>
    </div>
  );
}

export const PointList = ({ text }: { text: string }) => (
  <ul className="bullets">
    {text
      .split("\n")
      .filter((line) => line.trim())
      .map((line) => (
        <li key={line}>{line}</li>
      ))}
  </ul>
);
