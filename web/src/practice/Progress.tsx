import { useState } from "react";
import { Loading } from "../feedback";
import { Chart } from "../inside/Chart";
import { dayOf, type Page as Found } from "../inside/load";
import { Find, Link, Page, Pages, Problem, useSettled } from "../inside/parts";
import { Icon, plural } from "../parts";
import { minutesOf, pageOf, useLoad, type Overview, type Row } from "./client";
import { weeksOf } from "./job";

export const Rows = ({ rows }: { rows: Row[] }) => (
  <div className="rows">
    {rows.map((row) => (
      <Link key={row.id} className="per" href={pageOf(row)}>
        <span className="sp">
          <b>{row.title}</b>
          <small>
            {row.answered} of {plural(row.questions, "question")} answered, {dayOf(row.made_at)}
          </small>
        </span>
        {row.state === "open" ? (
          <span className="tag li">Not finished</span>
        ) : (
          <small>{minutesOf(row.used)}</small>
        )}
        <Icon name="right" />
      </Link>
    ))}
  </div>
);

export function Progress() {
  const [after, setAfter] = useState("");
  const [find, setFind] = useState("");
  const words = useSettled(find.trim());
  const path = `/practices?${new URLSearchParams({ find: words })}${after.replace("?", "&")}`;
  const { data: fresh, last: data, problem } = useLoad<Found<Row>>(path);
  const overview = useLoad<Overview>("/overview");
  const empty = fresh?.rows.length === 0 && !after;
  if (empty && !words)
    return (
      <Page path={[["Progress"]]}>
        <h1>Progress</h1>
        <div className="card none">
          <h2>No practices yet</h2>
          <p className="m">Your first one shows up here.</p>
          <Link className="b p" href="/practice/new">
            New Practice
          </Link>
        </div>
      </Page>
    );
  const weeks = overview.data && weeksOf(overview.data.times, new Date());
  return (
    <Page path={[["Progress"]]}>
      <h1>Progress</h1>
      <Problem text={problem ?? overview.problem} />
      <section className="card box">
        <h2>Minutes practised each week</h2>
        {weeks ? (
          <Chart
            name="Minutes practised each week"
            bars={weeks.map(({ from, minutes }) => {
              const day = dayOf(from.toISOString());
              return { count: minutes, below: day, words: `${minutes} min, week of ${day}` };
            })}
          />
        ) : (
          !overview.problem && <Loading rows={1} tall />
        )}
      </section>
      <section className="card box">
        <div className="over all">
          <h2>All practices</h2>
          <Find
            label="Search by job"
            value={find}
            onChange={(next) => {
              setFind(next);
              setAfter("");
            }}
          />
        </div>
        {!data && !problem && <Loading rows={4} />}
        {empty && (
          <div className="none">
            <h3>No practice matches</h3>
            <button className="b" onClick={() => setFind("")}>
              Clear Search
            </button>
          </div>
        )}
        {data && !empty && (
          <div className={fresh ? undefined : "old"} aria-busy={!fresh}>
            <Rows rows={data.rows} />
          </div>
        )}
        <Pages after={after} next={fresh?.next ?? null} onMove={setAfter} />
      </section>
    </Page>
  );
}
