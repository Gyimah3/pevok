import { useState } from "react";
import { Loading } from "../feedback";
import { More, type Item } from "../inside/menu";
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
import { DeleteDraft, Invite } from "./Invite";
import { NewLink } from "./NewLink";
import {
  Choices,
  Do,
  Find,
  go,
  Link,
  None,
  Page,
  Pages,
  Pickr,
  Problem,
  useSettled,
} from "./parts";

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

export function Interviews({ onChange }: { onChange: () => void }) {
  const [after, setAfter] = useState("");
  const [find, setFind] = useState("");
  const [show, setShow] = useState("all");
  const [view, setView] = useState<View>(() =>
    localStorage.getItem(VIEW) === "list" ? "list" : "grid",
  );
  const words = useSettled(find.trim());
  const filter = new URLSearchParams({ show, find: words });
  const path = `/templates?${filter}${after.replace("?", "&")}`;
  const { data: fresh, last: data, problem, load } = useLoad<Rows<TemplateRow>>(path);
  const filtered = words !== "" || show !== "all";
  const none = fresh?.rows.length === 0 && !after;
  /** Nothing to search or to show in another way. */
  const first = none && !filtered && !find;
  const { items, dialogs } = useInterviews(() => {
    void load();
    onChange();
  });
  const clear = () => {
    setFind("");
    setShow("all");
    setAfter("");
  };
  return (
    <Page
      title="Interviews"
      about="Questions you prepared, and how many people answered."
      beside={
        !first && (
          <Choices<View>
            label="Show as"
            look="seg icons"
            options={[
              ["grid", "Cards", "tiles"],
              ["list", "List", "lines"],
            ]}
            value={view}
            onChange={(next) => {
              localStorage.setItem(VIEW, next);
              setView(next);
            }}
          />
        )
      }
      actions={!first && <NewInterview />}
    >
      {!first && (
        <div className="bar2">
          <Find
            label="Search interviews"
            value={find}
            onChange={(words) => {
              setFind(words);
              setAfter("");
            }}
          />
          <Pickr
            label="Status"
            value={show}
            options={[
              ["all", "Any status"],
              ["open", "Open"],
              ["draft", "Draft"],
            ]}
            onChange={(next) => {
              setShow(next);
              setAfter("");
            }}
          />
        </div>
      )}
      <Problem text={problem} />
      {!data && !problem && <Loading rows={6} as={view === "grid" ? "grid" : "list"} />}
      {none &&
        (!first ? (
          <None title="No interviews match" about="Try other words or another status.">
            <button className="b" onClick={clear}>
              Clear Search and Filters
            </button>
          </None>
        ) : (
          <None
            title="Make your first interview"
            about="Write a few questions, then send someone a private link. They answer in their own time."
          >
            <NewInterview />
          </None>
        ))}
      {data && !none && (
        <div className={fresh ? undefined : "old"} aria-busy={!fresh}>
          {view === "grid" ? (
            <Grid rows={data.rows} items={items} />
          ) : (
            <Table rows={data.rows} items={items} />
          )}
        </div>
      )}
      <Pages after={after} next={fresh?.next ?? null} onMove={setAfter} />
      {dialogs}
    </Page>
  );
}

const nameOf = (row: TemplateRow) => row.title || "Untitled interview";
const everyone = (row: TemplateRow) => row.done + row.invited;
const finished = (row: TemplateRow) => `${row.done} of ${everyone(row)}`;
const summary = (row: TemplateRow) =>
  everyone(row) ? `${finished(row)} finished` : "Nobody invited";

const Status = ({ row }: { row: TemplateRow }) => {
  if (row.review) return <span className="tag wait-for">{row.review} to review</span>;
  return everyone(row) ? <span className="tag mo">Open</span> : <span className="tag">Draft</span>;
};

type Items = (row: TemplateRow) => Item[];

/** What can be done with an interview from a list, and the dialogs that belong to it. */
export function useInterviews(onChange: () => void) {
  const [inviting, setInviting] = useState<Template | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const items: Items = (row) => {
    const all: Item[] = [
      { name: "Open", icon: "right", run: () => go(`/hire/interviews/${row.id}`) },
      {
        name: "Invite Candidate",
        icon: "people",
        run: async () => setInviting(await api.get<Template>(`/templates/${row.id}`)),
      },
    ];
    if (!everyone(row))
      all.push({ name: "Delete Draft", icon: "bin", bad: true, run: () => setDeleting(row.id) });
    return all;
  };
  const dialogs = (
    <>
      {inviting && (
        <Invite
          template={inviting.id}
          missing={inviting.missing}
          onInvited={onChange}
          onClose={() => setInviting(null)}
        />
      )}
      {deleting && (
        <DeleteDraft
          id={deleting}
          onClose={() => setDeleting(null)}
          onDone={() => {
            setDeleting(null);
            onChange();
          }}
        />
      )}
    </>
  );
  return { items, dialogs };
}

const Grid = ({ rows, items }: { rows: TemplateRow[]; items: Items }) => (
  <ul className="grid">
    {rows.map((row) => (
      <li key={row.id} className="card tile">
        <h2>
          <Link className="go" href={`/hire/interviews/${row.id}`}>
            {nameOf(row)}
          </Link>
        </h2>
        <More of={nameOf(row)} items={items(row)} />
        <small>
          {plural(row.questions, "question")} · {row.minutes} min · {YEARS[row.level]}
        </small>
        <div className="row">
          <Status row={row} />
          <small>{summary(row)}</small>
        </div>
      </li>
    ))}
  </ul>
);

export const Table = ({ rows, items }: { rows: TemplateRow[]; items: Items }) => (
  <div className="card table">
    <table>
      <thead>
        <tr>
          <th>Interview</th>
          <th className="n">Status</th>
          <th className="n desk">Questions</th>
          <th className="n desk">Length</th>
          <th className="n desk">Finished</th>
          <th className="n desk">Made</th>
          <th className="k">
            <span className="hide">More</span>
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.id}>
            <td>
              <Link className="go" href={`/hire/interviews/${row.id}`}>
                {nameOf(row)}
              </Link>
              <small className="thin">{summary(row)}</small>
            </td>
            <td className="n">
              <Status row={row} />
            </td>
            <td className="n desk">{row.questions}</td>
            <td className="n desk">{row.minutes} min</td>
            <td className="n desk">{everyone(row) ? finished(row) : "None yet"}</td>
            <td className="n desk">{dayOf(row.made_at)}</td>
            <td className="k">
              <More of={nameOf(row)} items={items(row)} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);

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
        <div key={ask.id + ask.wants} className="ask">
          <span>
            <b>
              {ask.name} asked for a {ask.wants === "link" ? "new link" : "person"}
            </b>
            <small>
              {ask.title}, {ask.email}
              {ask.wants === "person" && ". They do not want an AI interview"}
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
