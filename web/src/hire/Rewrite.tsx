import { PointList } from "./Points";
import { useState } from "react";
import { Button } from "../feedback";
import { Icon } from "../parts";
import type { Area } from "./client";
import { Dialog, Problem, useRun } from "./parts";

const directions = [
  ["Make it shorter", "Ask one concise question in plain language."],
  ["Use a scenario", "Give a short, realistic situation and ask what the person would do."],
  ["Make it neutral", "Remove hints about the expected answer and avoid assumptions."],
  ["Ask about reasoning", "Ask how the person would make the decision and why."],
] as const;

interface Props {
  area: Area;
  index: number;
  model: string | null | undefined;
  close: () => void;
  suggest: (guidance: string) => Promise<string>;
  accept: (question: string) => void;
}

export function Rewrite({ area, index, model, close, suggest, accept }: Props) {
  const [guidance, write] = useState("");
  const [suggested, show] = useState("");
  const { busy, problem, run } = useRun();
  const ask = () => void run(async () => show(await suggest(guidance.trim())));
  return (
    <Dialog title={"Rewrite question " + (index + 1)} onClose={close}>
      <div className="refinement">
        <h3>Original · {area.area}</h3>
        <p>{area.question}</p>
      </div>
      {suggested ? (
        <>
          <div className="refinement suggestion" role="status">
            <h3>Suggested question</h3>
            <p>{suggested}</p>
          </div>
          <p className="s">
            Only the opening changes. Check that it still asks for the same points.
          </p>
          <details>
            <summary>
              What a good answer shows <Icon name="chevron" />
            </summary>
            <PointList text={area.evidence} />
          </details>
          <div className="row">
            <button className="b g" onClick={close}>
              Keep Original
            </button>
            <button className="b" onClick={() => show("")}>
              Adjust Request
            </button>
            <button className="b p last" onClick={() => accept(suggested)}>
              Use This Question
            </button>
          </div>
        </>
      ) : (
        <>
          <div className="stack tight">
            <label className="f">
              What should change?
              <textarea
                rows={3}
                maxLength={500}
                disabled={busy}
                value={guidance}
                placeholder="For example, ask how they would check the charge before promising a refund."
                onChange={(e) => write(e.target.value)}
              />
            </label>
            <div className="row" aria-label="Quick suggestions" role="group">
              {directions.map(([name, text]) => (
                <button
                  key={name}
                  className="b"
                  disabled={busy || guidance.length + text.length + 1 > 500}
                  onClick={() => write((old) => [old.trim(), text].filter(Boolean).join(" "))}
                >
                  {name}
                </button>
              ))}
            </div>
          </div>
          <p className="s">
            {model
              ? "One request to " +
                model +
                " includes the job brief, this area, other openings and your instructions. It may cost money. Leave out personal details."
              : "Choose a Main AI in Company Settings first."}
          </p>
          {problem && <Problem text={problem} />}
          <div className="row">
            <button className="b" onClick={close}>
              Cancel
            </button>
            <Button
              className="b p last"
              busy={busy}
              doing="Rewriting"
              disabled={!guidance.trim() || !model}
              onClick={ask}
            >
              Suggest Rewrite
            </Button>
          </div>
        </>
      )}
    </Dialog>
  );
}
