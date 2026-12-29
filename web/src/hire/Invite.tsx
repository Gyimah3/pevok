import { useState } from "react";
import { Button, say } from "../feedback";
import { explain, Refused } from "../api";
import { api, checkConnection, useLoad } from "./client";
import { DaysOpen, Dialog, Link, PrivateLink, Problem, useRun } from "./parts";

export function gapText(gap: string): string {
  if (gap === "review_plan") return "Review and approve the proposed questions.";
  if (gap === "title") return "Write the job title.";
  if (gap === "company") return "Write the company name.";
  if (gap === "no_questions") return "Add at least one question.";
  if (gap === "too_long") return "The must-ask questions need more time than the interview has.";
  if (gap.startsWith("follow_up_"))
    return `The follow-up for question ${gap.split("_")[2]} must ask one thing, about the work only.`;
  return `Question ${gap.split("_")[1]} needs a question and what a good answer shows.`;
}

interface Connections {
  models: string[];
  pending: string[];
  problem: string | null;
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
  return <InvitationForm template={template} onClose={onClose} onInvited={onInvited} />;
}

function InvitationForm({
  template,
  onClose,
  onInvited,
}: {
  template: string;
  onClose: () => void;
  onInvited: () => void;
}) {
  const { busy, problem, run } = useRun();
  const [done, setDone] = useState<{ link: string; name: string } | null>(null);
  const status = useLoad<Connections>(`/templates/${template}/connections`, true);
  const connection = status.data;
  const pending = connection?.pending[0];
  const ready = connection && !pending && !connection.problem && !status.problem;
  const testing = useRun();
  return (
    <Dialog title={done ? "Invitation ready" : "Invite a candidate"} onClose={onClose}>
      {done ? (
        <PrivateLink {...done} />
      ) : (
        <form
          className="stack"
          onSubmit={(event) => {
            event.preventDefault();
            if (!ready || busy || testing.busy) return;
            const given = new FormData(event.currentTarget);
            const name = String(given.get("name")).trim();
            void run(async () => {
              const body = { name, email: given.get("email"), days: Number(given.get("days")) };
              const made = await api
                .post<{ link: string }>(`/templates/${template}/invite`, body)
                .catch((error) => {
                  void status.load();
                  throw error;
                });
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
          {status.problem ? (
            <div>
              <Problem text={status.problem} />
              <button type="button" className="b" onClick={() => void status.load()}>
                Check Again
              </button>
            </div>
          ) : !connection ? (
            <p role="status">Checking interview settings…</p>
          ) : connection.problem ? (
            <div>
              <Problem text={explain(new Refused(connection.problem, 0))} />
              <Link href="/hire/company/ai">Company Settings</Link>
            </div>
          ) : (
            connection.models.length > 0 && (
              <section className="stack tight" aria-label="AI connection">
                <h3>
                  {pending
                    ? "Check AI before inviting"
                    : connection.models.length === 1
                      ? "Connection verified"
                      : "Connections verified"}
                </h3>
                {connection.models.map((model, i) => (
                  <div key={model}>
                    <b>{i === 0 ? "Main AI" : "Backup"}</b> · {model}
                    {!connection.pending.includes(model) && <span className="s"> · Passed</span>}
                  </div>
                ))}
                {pending ? (
                  <>
                    <p className="s">
                      Test the {pending === connection.models[0] ? "main AI" : "backup"} with a
                      made-up answer. No candidate details are sent. The provider may charge for
                      this test.
                    </p>
                    <Problem text={testing.problem} />
                    <div className="row">
                      <Button
                        type="button"
                        className="b"
                        busy={testing.busy}
                        doing="Testing connection"
                        onClick={() =>
                          void testing.run(async () => {
                            try {
                              await checkConnection(pending);
                            } finally {
                              await status.load();
                            }
                          })
                        }
                      >
                        Test Connection
                      </Button>
                      <Link href="/hire/company/ai">Company Settings</Link>
                    </div>
                  </>
                ) : (
                  <p className="s">Each connection passed a test in the last 10 minutes.</p>
                )}
              </section>
            )
          )}
          <Problem text={problem} />
          <div>
            <Button
              className="b p"
              disabled={!ready || testing.busy}
              busy={busy}
              doing="Making the link"
            >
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
