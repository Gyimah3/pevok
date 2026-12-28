import { useState } from "react";
import { Icon, plural } from "../parts";
import { api, useLoad, type Overview, type Page, type Template, type TemplateRow } from "./client";
import { NewLink } from "./NewLink";
import { go, Link, Problem, useRun } from "./parts";

export function Interviews(props: { overview: Overview | null; onChange: () => void }) {
  const [after, setAfter] = useState("");
  const { data, problem } = useLoad<Page<TemplateRow>>(`/templates${after}`);
  const { busy, problem: failed, run } = useRun();
  const none = data?.rows.length === 0 && !after;
  const create = (
    <button
      className="b p"
      disabled={busy}
      onClick={() =>
        void run(async () => go(`/hire/interviews/${(await api.post<Template>("/templates")).id}`))
      }
    >
      <Icon name="plus" />
      New Interview
    </button>
  );
  return (
    <div className="w">
      <div className="row">
        <h1 className="sp">Interviews</h1>
        {!none && create}
      </div>
      <Problem text={problem ?? failed} />
      <Requests {...props} />
      {none && (
        <div className="empty">
          <h2>Make your first interview</h2>
          <p>
            Write a few questions, then send someone a private link. They answer in their own time.
          </p>
          {create}
        </div>
      )}
      <div className="list">
        {data?.rows.map((row) => (
          <Link key={row.id} className="li" href={`/hire/interviews/${row.id}`}>
            <span className="sp">
              <b>{row.title || "Untitled interview"}</b>
              <small>
                {plural(row.questions, "question")} · {row.minutes} min
              </small>
            </span>
            {row.review > 0 && <span className="chip look">{row.review} to review</span>}
            <span className="s">
              {row.done + row.invited ? `${row.done} done, ${row.invited} invited` : "Draft"}
            </span>
          </Link>
        ))}
      </div>
      <Pages after={after} next={data?.next ?? null} onMove={setAfter} />
    </div>
  );
}

/** Older rows, one page at a time. */
export function Pages({
  after,
  next,
  onMove,
}: {
  after: string;
  next: string | null;
  onMove: (after: string) => void;
}) {
  if (!after && !next) return null;
  return (
    <div className="row">
      {after && (
        <button className="b" onClick={() => onMove("")}>
          Back to Newest
        </button>
      )}
      {next && (
        <button className="b" onClick={() => onMove(`?after=${encodeURIComponent(next)}`)}>
          Show Older
        </button>
      )}
    </div>
  );
}

/** Candidates waiting for an answer from a person. */
export function Requests({
  overview,
  onChange,
}: {
  overview: Overview | null;
  onChange: () => void;
}) {
  const { busy, problem, run } = useRun();
  const [linkFor, setLinkFor] = useState<{ id: string; name: string } | null>(null);
  return (
    <>
      {overview?.requests.map((ask) => (
        <div key={ask.id + ask.wants} className="ask row">
          <span className="sp">
            <b>
              {ask.name} asked for a {ask.wants === "link" ? "new link" : "person"}
            </b>
            <small>
              {ask.title} · {ask.email}
              {ask.wants === "person" && " · They do not want an AI interview"}
            </small>
          </span>
          {ask.wants === "link" ? (
            <button className="b" onClick={() => setLinkFor(ask)}>
              Make New Link
            </button>
          ) : (
            <button
              className="b"
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  await api.post(`/interviews/${ask.id}/arranged`);
                  onChange();
                })
              }
            >
              Mark Arranged
            </button>
          )}
        </div>
      ))}
      <Problem text={problem} />
      {linkFor && (
        <NewLink
          id={linkFor.id}
          name={linkFor.name}
          onClose={() => {
            setLinkFor(null);
            onChange();
          }}
        />
      )}
    </>
  );
}
