import { useEffect, useRef, useState } from "react";
import { Rewrite } from "./Rewrite";
import { Button, say, Spinner } from "../feedback";
import {
  api,
  useLoad,
  YEARS,
  type Area,
  type Draft,
  type Preparation,
  type Template,
  type Settings,
} from "./client";
import { Dialog, Link, Problem, Section, useRun } from "./parts";
import { PointList, Points } from "./Points";
import type { Saver } from "./saver";

interface Props {
  id: string;
  draft: Draft;
  brief: Preparation;
  change: (patch: Partial<Draft>) => void;
  saver: Saver<Draft>;
  approved: (template: Template) => void;
  setPlanning: (active: boolean) => void;
}

const labels: Record<keyof Area, string> = {
  area: "Area",
  why: "Why this matters",
  question: "Opening question",
  evidence: "What a good answer shows",
};

export function Assistant({ id, draft, brief, change, saver, approved, setPlanning }: Props) {
  const settings = useLoad<Settings>("/settings");
  const model = settings.data?.model;
  const { busy, problem, run } = useRun();
  const [working, setWorking] = useState("");
  const [rewrite, refine] = useState<number | null>(null);
  const [editing, edit] = useState<number | null>(null);
  const [preview, view] = useState<number | null>(null);
  const [reset, confirmReset] = useState(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const patch = (changes: Partial<Preparation>) =>
    change({ preparation: { ...brief, ...changes } });
  const { areas } = brief;
  const auto = brief.mode === "run";
  const reviewing = areas.length > 0;
  const minutes = Math.min(
    60,
    Math.floor((draft.minutes / (areas.length || 3) - draft.follow_ups) * 2) / 2,
  );
  const action = async (kind: "plan" | "approve") => {
    if (busy) return;
    setPlanning(true);
    setWorking(kind === "approve" ? "Checking the plan" : "Drafting questions");
    try {
      await run(async () => {
        if (!(await saver.flush())) throw Error();
        if (!mounted.current) return;
        const version = saver.revision();
        if (kind === "approve") {
          const updated = await api.post<Template>("/templates/" + id + "/approve", { version });
          if (mounted.current) {
            approved(updated);
            say("Questions approved. No invitations sent.");
          }
          return;
        }
        const proposal = await api
          .post<{ areas: Area[] }>("/templates/" + id + "/plan", { version, model })
          .catch((error) => {
            void settings.load();
            throw error;
          });
        if (!mounted.current) return;
        patch({ areas: proposal.areas });
        edit(null);
        if (!(await saver.flush())) throw Error();
        say("Draft ready for review");
      });
    } finally {
      setPlanning(false);
    }
  };
  const about = (
    <p className="s">
      Only the job details and any earlier openings go to {model || "your Main AI"}. Each draft or
      rewrite uses one request and may cost money. Leave out personal details.
    </p>
  );
  const generate = (
    <Button className="b p" disabled={!model || busy} onClick={() => void action("plan")}>
      {reviewing ? "Rewrite All" : auto ? "Build Plan" : "Draft Questions"}
    </Button>
  );
  const question = preview === null ? null : areas[preview];
  return (
    <div className="read">
      <div className="stack" inert={busy}>
        {!reviewing ? (
          <Section
            title="About the job"
            about="Describe the work in plain language. Pevok will ask for anything missing."
          >
            <div className="card pad stack">
              <div className="two">
                <label className="f">
                  Job title
                  <input
                    maxLength={200}
                    value={draft.title}
                    onChange={(e) => change({ title: e.target.value })}
                  />
                </label>
                <label className="f">
                  Company
                  <input
                    maxLength={200}
                    value={draft.company}
                    onChange={(e) => change({ company: e.target.value })}
                  />
                </label>
              </div>
              <label className="f">
                Field
                <input
                  value={brief.field}
                  maxLength={200}
                  placeholder="For example, customer support"
                  onChange={(e) => patch({ field: e.target.value })}
                />
              </label>
              <label className="f">
                Job description
                <textarea
                  rows={4}
                  value={brief.description}
                  maxLength={6000}
                  onChange={(e) => patch({ description: e.target.value })}
                  placeholder="What does a typical day involve? Include the decisions, tools and constraints."
                />
              </label>
              <label className="f">
                What must the person demonstrate?
                <textarea
                  rows={3}
                  value={brief.priorities}
                  maxLength={1000}
                  onChange={(e) => patch({ priorities: e.target.value })}
                  placeholder="For example, trace a duplicate payment and explain the next step without sharing private details."
                />
              </label>
              <div className="two">
                <label className="f">
                  Years of experience
                  <select
                    value={draft.level}
                    onChange={(e) => change({ level: Number(e.target.value) })}
                  >
                    {YEARS.map((label, i) => (
                      <option key={label} value={i}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="f">
                  Role level
                  <select
                    value={brief.seniority}
                    onChange={(e) =>
                      patch({ seniority: e.target.value as Preparation["seniority"] })
                    }
                  >
                    <option value="junior">Junior</option>
                    <option value="intermediate">Intermediate</option>
                    <option value="senior">Senior</option>
                  </select>
                </label>
                <label className="f">
                  Tone
                  <select
                    value={brief.tone}
                    onChange={(e) => patch({ tone: e.target.value as Preparation["tone"] })}
                  >
                    <option value="friendly">Conversational</option>
                    <option value="direct">Direct</option>
                    <option value="formal">Formal</option>
                  </select>
                </label>
                <label className="f">
                  Length
                  <select
                    value={draft.minutes}
                    onChange={(e) => change({ minutes: Number(e.target.value) })}
                  >
                    {[...new Set([10, 15, 20, 30, 45, 60, 90, draft.minutes])]
                      .sort((a, b) => a - b)
                      .map((n) => (
                        <option value={n} key={n}>
                          {n} minutes
                        </option>
                      ))}
                  </select>
                </label>
                <label className="f">
                  Follow-ups
                  <select
                    value={draft.follow_ups}
                    onChange={(e) => change({ follow_ups: Number(e.target.value) })}
                  >
                    {[0, 1, 2, 3].map((n) => (
                      <option value={n} key={n}>
                        {n ? "Up to " + n + " each" : "None"}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            </div>
          </Section>
        ) : (
          <>
            <Section
              title={auto ? "Interview plan" : "Draft questions"}
              side={
                <button className="b" onClick={() => view(0)}>
                  Preview Interview
                </button>
              }
            >
              <p className="s">
                {draft.minutes} minutes · {areas.length} areas ·{" "}
                {draft.follow_ups
                  ? "Up to " + draft.follow_ups + " follow-ups each"
                  : "No follow-ups"}
              </p>
            </Section>
            {areas.map((a, i) => (
              <section key={i} className="card pad stack" aria-label={"Area " + (i + 1)}>
                <div className="row">
                  <span className="num">{i + 1}</span>
                  <h2 className="sp">{a.area}</h2>
                  <button
                    className="b"
                    aria-label={(editing === i ? "Done editing area " : "Edit area ") + (i + 1)}
                    onClick={() => edit(editing === i ? null : i)}
                  >
                    {editing === i ? "Done" : "Edit"}
                  </button>
                </div>
                {editing === i ? (
                  (Object.keys(labels) as (keyof Area)[]).map((key) =>
                    key === "evidence" ? (
                      <Points
                        key={key}
                        text={a.evidence}
                        followUps={draft.follow_ups > 0}
                        onEdit={(evidence) =>
                          patch({
                            areas: areas.map((row, j) => (j === i ? { ...row, evidence } : row)),
                          })
                        }
                      />
                    ) : (
                      <label key={key} className="f">
                        {labels[key]}
                        <textarea
                          rows={key === "area" ? 1 : 3}
                          maxLength={key === "area" ? 200 : 1000}
                          value={a[key]}
                          onChange={(e) =>
                            patch({
                              areas: areas.map((row, j) =>
                                j === i ? { ...row, [key]: e.target.value } : row,
                              ),
                            })
                          }
                        />
                      </label>
                    ),
                  )
                ) : (
                  <>
                    <p className="s">{a.why}</p>
                    <b>{a.question}</b>
                    <div>
                      <h3>What a good answer shows</h3>
                      <PointList text={a.evidence} />
                    </div>
                    {draft.follow_ups > 0 && (
                      <p className="s">If an answer misses one, the AI can ask about it.</p>
                    )}
                  </>
                )}
                <div className="row">
                  <button
                    className="b"
                    disabled={!model}
                    aria-label={"Rewrite area " + (i + 1)}
                    onClick={() => refine(i)}
                  >
                    Rewrite
                  </button>
                  {areas.length > 1 && (
                    <button
                      className="b"
                      aria-label={"Remove area " + (i + 1)}
                      onClick={() => {
                        patch({ areas: areas.filter((_, j) => j !== i) });
                        edit(null);
                      }}
                    >
                      Remove
                    </button>
                  )}
                  <span className="s last">{minutes} min to answer</span>
                </div>
              </section>
            ))}
            <div className="row">
              <button className="b" onClick={() => confirmReset(true)}>
                Change Details
              </button>
              {generate}
            </div>
          </>
        )}
      </div>
      <aside className="stack near">
        <section className="card pad stack">
          <h2>
            {reviewing
              ? "Review before use"
              : auto
                ? "How Pevok will run it"
                : "How the draft works"}
          </h2>
          <p>
            {auto
              ? "Everyone starts with the same questions. Pevok can ask about missing evidence, then moves on when the time or follow-up limit is reached."
              : "Start with three questions. Edit, rewrite or remove any of them before adding them to your interview."}
          </p>
          {reviewing && (
            <p className="s">
              Check for unfair assumptions and personal questions. Candidates can see what a good
              answer shows. Approval saves the questions without inviting anyone.
            </p>
          )}
          {reviewing && (
            <details>
              <summary>Compare with the job brief</summary>
              <p>{brief.description}</p>
              <h3>What matters most</h3>
              <p>{brief.priorities}</p>
            </details>
          )}
          {model ? (
            about
          ) : settings.data ? (
            <p>
              Choose a Main AI in <Link href="/hire/company/ai">Company Settings</Link> to draft
              questions.
            </p>
          ) : (
            <Problem text={settings.problem} />
          )}
          {busy && (
            <div className="row" role="status">
              <Spinner />
              {working}…
            </div>
          )}
          <Problem text={problem} />
          {reviewing ? (
            <Button
              className="b p"
              disabled={busy || (!model && auto)}
              onClick={() => void action("approve")}
            >
              {auto ? "Approve Plan" : "Approve Questions"}
            </Button>
          ) : (
            generate
          )}
        </section>
      </aside>
      {rewrite !== null && areas[rewrite] && (
        <Rewrite
          area={areas[rewrite]}
          index={rewrite}
          model={model}
          close={() => refine(null)}
          suggest={async (guidance) => {
            if (!(await saver.flush())) throw Error();
            const result = await api
              .post<{ areas: Area[] }>("/templates/" + id + "/plan", {
                version: saver.revision(),
                model,
                rewrite,
                guidance,
              })
              .catch((error) => {
                void settings.load();
                throw error;
              });
            return result.areas[0]!.question;
          }}
          accept={(opening) => {
            patch({
              areas: areas.map((row, i) => (i === rewrite ? { ...row, question: opening } : row)),
            });
            refine(null);
            edit(null);
            say("Question rewritten");
          }}
        />
      )}
      {question && preview !== null && (
        <Dialog title="Candidate preview" onClose={() => view(null)}>
          <p className="s">
            Question {preview + 1} of {areas.length} · {minutes} min
          </p>
          <h2>{question.question}</h2>
          <p className="s">Shown before the interview</p>
          <PointList text={question.evidence} />
          {draft.follow_ups > 0 && <p className="s">The actual follow-up depends on the answer.</p>}
          <div className="row">
            {preview > 0 && (
              <button className="b" onClick={() => view(preview - 1)}>
                Previous
              </button>
            )}
            {preview + 1 < areas.length && (
              <button className="b last" onClick={() => view(preview + 1)}>
                Next Question
              </button>
            )}
          </div>
        </Dialog>
      )}
      {reset && (
        <Dialog title="Change the job details?" onClose={() => confirmReset(false)}>
          <p>This clears the suggested questions and keeps the job details.</p>
          <button
            className="b"
            onClick={() => {
              patch({ areas: [] });
              confirmReset(false);
              edit(null);
            }}
          >
            Clear Suggestions
          </button>
        </Dialog>
      )}
    </div>
  );
}
