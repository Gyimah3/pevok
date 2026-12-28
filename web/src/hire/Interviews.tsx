import { useEffect, useState } from "react";
import { Loading } from "../feedback";
import { Icon, plural } from "../parts";
import {
  api,
  dayOf,
  useLoad,
  YEARS,
  type Overview,
  type Page as Rows,
  type Template,
  type TemplateRow,
} from "./client";
import { NewLink } from "./NewLink";
import { Choices, Do, go, Link, Page, Problem } from "./parts";

const VIEW = "pevok.view";
type View = "grid" | "list";

export const NewInterview = ({ className = "b p" }: { className?: string }) => (
  <Do
    className={className}
    doing="Opening"
    work={async () => go(`/hire/interviews/${(await api.post<Template>("/templates")).id}`)}
  >
    <Icon name="plus" />
    <span>New Interview</span>
  </Do>
);

/** What someone typed, once they pause, so every letter is not a request. */
function useSettled(words: string): string {
  const [settled, setSettled] = useState(words);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(words), 250);
    return () => clearTimeout(timer);
  }, [words]);
  return settled;
}

export function Interviews(props: { overview: Overview | null; onChange: () => void }) {
  const [after, setAfter] = useState("");
  const [find, setFind] = useState("");
  const [show, setShow] = useState("all");
  const [view, setView] = useState<View>(() =>
    localStorage.getItem(VIEW) === "list" ? "list" : "grid",
  );
  const words = useSettled(find.trim());
  const filter = new URLSearchParams({ show, find: words });
  const path = `/templates?${filter}${after.replace("?", "&")}`;
  const { data: fresh, last: data, problem } = useLoad<Rows<TemplateRow>>(path);
  const filtered = words !== "" || show !== "all";
  const none = fresh?.rows.length === 0 && !after;
  const clear = () => {
    setFind("");
    setShow("all");
    setAfter("");
  };
  return (
    <Page path={[["Interviews"]]}>
      <div className="head">
        <h1>Interviews</h1>
        <Choices<View>
          label="Show as"
          look="view"
          options={[
            ["grid", "Grid", "tiles"],
            ["list", "List", "lines"],
          ]}
          value={view}
          onChange={(next) => {
            localStorage.setItem(VIEW, next);
            setView(next);
          }}
        />
        <NewInterview />
      </div>
      <Requests {...props} />
      <div className="bar2">
        <div className="find">
          <Icon name="find" />
          <input
            type="search"
            aria-label="Search interviews"
            placeholder="Search interviews"
            value={find}
            maxLength={200}
            onChange={(e) => {
              setFind(e.target.value);
              setAfter("");
            }}
          />
        </div>
        <div className="pickr">
          <select
            aria-label="Status"
            className={show === "all" ? undefined : "set"}
            value={show}
            onChange={(e) => {
              setShow(e.target.value);
              setAfter("");
            }}
          >
            <option value="all">Any status</option>
            <option value="open">Open</option>
            <option value="draft">Draft</option>
          </select>
          <Icon name="chevron" />
        </div>
      </div>
      <Problem text={problem} />
      {!data && !problem && (
        <Loading rows={6} tall={view === "grid"} as={view === "grid" ? "grid" : ""} />
      )}
      {none && (
        <div className="card none">
          <h2>{filtered ? "No interviews match" : "Make your first interview"}</h2>
          {filtered ? (
            <button className="b" onClick={clear}>
              Clear Search and Filters
            </button>
          ) : (
            <p className="m">
              Write a few questions, then send someone a private link. They answer in their own
              time.
            </p>
          )}
        </div>
      )}
      {data && !none && (
        <div className={fresh ? undefined : "old"} aria-busy={!fresh}>
          {view === "grid" ? <Grid rows={data.rows} /> : <Table rows={data.rows} />}
        </div>
      )}
      <Pages after={after} next={fresh?.next ?? null} onMove={setAfter} />
    </Page>
  );
}

const nameOf = (row: TemplateRow) => row.title || "Untitled interview";
const open = (row: TemplateRow) => row.done + row.invited > 0;
const Status = ({ row }: { row: TemplateRow }) =>
  row.review ? (
    <span className="tag li">{row.review} to review</span>
  ) : (
    <span className={`tag${open(row) ? " mo" : ""}`}>{open(row) ? "Open" : "Draft"}</span>
  );

const Grid = ({ rows }: { rows: TemplateRow[] }) => (
  <div className="grid">
    {rows.map((row) => (
      <Link
        key={row.id}
        className={`card tile${row.review ? " wait-for" : ""}`}
        href={`/hire/interviews/${row.id}`}
      >
        <small>{open(row) ? `${row.done} done, ${row.invited} invited` : "Draft"}</small>
        <h2>{nameOf(row)}</h2>
        <span className="tags">
          <span className="tag">{plural(row.questions, "question")}</span>
          <span className="tag">{row.minutes} min</span>
          <span className="tag">{YEARS[row.level]}</span>
        </span>
        <span className="foot">
          {row.review ? `${row.review} to review` : <small>Made {dayOf(row.made_at)}</small>}
          <span className="to">
            <Icon name="right" />
          </span>
        </span>
      </Link>
    ))}
  </div>
);

const Table = ({ rows }: { rows: TemplateRow[] }) => (
  <div className="card table">
    <table>
      <thead>
        <tr>
          <th>Interview</th>
          <th>Status</th>
          <th className="x">Questions</th>
          <th className="x">Length</th>
          <th className="x">Finished</th>
          <th className="x">Made</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.id}>
            <td>
              <Link href={`/hire/interviews/${row.id}`}>{nameOf(row)}</Link>
            </td>
            <td>
              <Status row={row} />
            </td>
            <td className="x">{row.questions}</td>
            <td className="x">{row.minutes} min</td>
            <td className="x">
              {open(row) ? `${row.done} of ${row.done + row.invited}` : "None yet"}
            </td>
            <td className="x">{dayOf(row.made_at)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);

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
  const [linkFor, setLinkFor] = useState<{ id: string; name: string } | null>(null);
  return (
    <>
      {overview?.requests.map((ask) => (
        <div key={ask.id + ask.wants} className="card ask row">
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
            <Do
              doing="Saving"
              done={`${ask.name} is marked as arranged`}
              work={async () => {
                await api.post(`/interviews/${ask.id}/arranged`);
                onChange();
              }}
            >
              Mark Arranged
            </Do>
          )}
        </div>
      ))}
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
