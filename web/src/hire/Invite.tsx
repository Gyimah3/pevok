import { useState } from "react";
import { Button, say } from "../feedback";
import { api } from "./client";
import { DaysOpen, Dialog, PrivateLink, Problem, useRun } from "./parts";

export function gapText(gap: string): string {
  if (gap === "review_plan") return "Review and approve the proposed questions.";
  if (gap === "title") return "Write the job title.";
  if (gap === "company") return "Write the company name.";
  if (gap === "no_questions") return "Add at least one question.";
  if (gap === "too_long") return "The must-ask questions need more time than the interview has.";
  return `Question ${gap.split("_")[1]} needs a question and what a good answer shows.`;
}

export function Invite({
  template,
  missing,
  onInvited,
  onClose,
}: {
  template: string;
  missing: string[];
  onInvited: () => void;
  onClose: () => void;
}) {
  const { busy, problem, run } = useRun();
  const [done, setDone] = useState<{ link: string; name: string } | null>(null);
  if (missing.length)
    return (
      <Dialog title="Before you invite someone" onClose={onClose}>
        <ul>
          {missing.map((gap) => (
            <li key={gap}>{gapText(gap)}</li>
          ))}
        </ul>
      </Dialog>
    );
  return (
    <Dialog title={done ? "Invitation ready" : "Invite a candidate"} onClose={onClose}>
      {done ? (
        <PrivateLink {...done} />
      ) : (
        <form
          className="stack"
          onSubmit={(event) => {
            event.preventDefault();
            const given = new FormData(event.currentTarget);
            const name = String(given.get("name")).trim();
            void run(async () => {
              const body = { name, email: given.get("email"), days: Number(given.get("days")) };
              const made = await api.post<{ link: string }>(`/templates/${template}/invite`, body);
              setDone({ link: made.link, name });
              onInvited();
              say(`${name} is invited. Now send them the link`);
            });
          }}
        >
          <label className="f">
            Name
            <input
              name="name"
              required
              maxLength={200}
              pattern=".*\S.*"
              autoComplete="off"
              autoFocus
            />
          </label>
          <label className="f">
            Email
            <input name="email" type="email" required maxLength={254} autoComplete="off" />
          </label>
          <DaysOpen />
          <Problem text={problem} />
          <div>
            <Button className="b p" busy={busy} doing="Making the link">
              Make Link
            </Button>
          </div>
        </form>
      )}
    </Dialog>
  );
}

/** Only for an interview nobody was invited with. */
export function DeleteDraft({
  id,
  before,
  onClose,
  onDone,
}: {
  id: string;
  /** What must be finished first. */
  before?: () => Promise<unknown>;
  onClose: () => void;
  onDone: () => void;
}) {
  const { busy, problem, run } = useRun();
  return (
    <Dialog title="Delete this draft?" onClose={onClose}>
      <p>Its questions are gone for good. Nobody was invited with it.</p>
      <Problem text={problem} />
      <div>
        <Button
          className="b danger"
          busy={busy}
          doing="Deleting"
          onClick={() =>
            void run(async () => {
              await before?.();
              await api.remove(`/templates/${id}`);
              onDone();
              say("Draft deleted");
            })
          }
        >
          Delete Draft
        </Button>
      </div>
    </Dialog>
  );
}
