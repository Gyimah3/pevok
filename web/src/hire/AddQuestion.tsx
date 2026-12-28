import { useState } from "react";
import { Button } from "../feedback";
import type { Area, Draft } from "./client";
import { Dialog, Problem, useRun } from "./parts";
import { better, each } from "./planTime";
import { PointList } from "./Points";

interface Props {
  draft: Draft;
  /** How many questions there are now */
  count: number;
  model: string | null | undefined;
  close: () => void;
  suggest: (about: string) => Promise<Area>;
  add: (area: Area, minutes: number) => void;
}

/** One more question from the AI. The employer sees it, and what it does to the time, first. */
export function AddQuestion({ draft, count, model, close, suggest, add }: Props) {
  const [about, write] = useState("");
  const [area, show] = useState<Area | null>(null);
  const { busy, problem, run } = useRun();
  const { minutes, follow_ups } = draft;
  const now = each(minutes, count, follow_ups);
  const then = each(minutes, count + 1, follow_ups);
  const longer = better(minutes, count + 1, follow_ups);
  const fits = then >= 0.5;
  return (
    <Dialog title="Add a question" onClose={close}>
      {area ? (
        <>
          <div className="refinement suggestion" role="status">
            <h3>{area.area}</h3>
            <p>{area.question}</p>
          </div>
          <div>
            <h3>What a good answer shows</h3>
            <PointList text={area.evidence} />
          </div>
          <div className="refinement">
            <h3>Time</h3>
            <p>
              {!fits
                ? `${count + 1} questions do not fit in ${minutes} minutes.`
                : longer
                  ? `In ${minutes} minutes, each answer gets ${then} min instead of ${now}. For more room to think, we suggest ${longer} minutes. If you want a quick interview, keep ${minutes}.`
                  : `This fits in your ${minutes} minutes. Each answer gets ${then} min instead of ${now}.`}
            </p>
          </div>
          <div className="row">
            <button className="b g" onClick={() => show(null)}>
              Ask Again
            </button>
            {longer && fits && (
              <button className="b last" onClick={() => add(area, minutes)}>
                Add at {minutes} Min
              </button>
            )}
            <button
              className={longer && fits ? "b p" : "b p last"}
              onClick={() => add(area, longer ?? minutes)}
            >
              {longer ? `Add at ${longer} Min` : "Add This Question"}
            </button>
          </div>
        </>
      ) : (
        <>
          <label className="f">
            What should it be about? (optional)
            <textarea
              rows={3}
              maxLength={500}
              disabled={busy}
              value={about}
              placeholder="For example, how they work with people who disagree. Leave it empty to let the AI choose."
              onChange={(e) => write(e.target.value)}
            />
          </label>
          <p className="s">
            One request to {model} includes the job details, the other questions and your words. It
            may cost money. Leave out personal details.
          </p>
          <Problem text={problem} />
          <div className="row">
            <button className="b" onClick={close}>
              Cancel
            </button>
            <Button
              className="b p last"
              busy={busy}
              doing="Writing"
              onClick={() => void run(async () => show(await suggest(about.trim())))}
            >
              Suggest Question
            </Button>
          </div>
        </>
      )}
    </Dialog>
  );
}
