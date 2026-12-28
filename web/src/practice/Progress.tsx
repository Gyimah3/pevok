import { useState } from "react";
import { Loading } from "../feedback";
import { Chart } from "../inside/Chart";
import { dayOf, type Page as Found } from "../inside/load";
import { Find, Link, None, Page, Pages, Problem, Section, useSettled } from "../inside/parts";
import { Icon, plural } from "../parts";
import { minutesOf, pageOf, useLoad, type Overview, type Row } from "./client";
import { weeksOf } from "./job";

export const Rows = ({ rows }: { rows: Row[] }) => (
  <div className="card people">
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

const ABOUT = "How often you practised, and every practice so far.";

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
      <Page title="Progress" about={ABOUT}>
        <None title="No practices yet" about="Your first one shows up here.">
          <Link className="b p" href="/practice/new">
            New Practice
          </Link>
        </None>
      </Page>
    );
  const weeks = overview.data && weeksOf(overview.data.times, new Date());
  return (
    <Page title="Progress" about={ABOUT}>
      <Problem text={problem ?? overview.problem} />
      <Section title="Minutes practised each week">
        <div className="card pad">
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
        </div>
      </Section>
      <Section
        title="All practices"
        className="all"
        side={
          <Find
            label="Search by job"
            value={find}
            onChange={(next) => {
              setFind(next);
              setAfter("");
            }}
          />
        }
      >
        {!data && !problem && <Loading rows={4} as="list" />}
        {empty && (
          <None title="No practice matches">
            <button className="b" onClick={() => setFind("")}>
              Clear Search
            </button>
          </None>
        )}
        {data && !empty && (
          <div className={fresh ? undefined : "old"} aria-busy={!fresh}>
            <Rows rows={data.rows} />
          </div>
        )}
        <Pages after={after} next={fresh?.next ?? null} onMove={setAfter} />
      </Section>
    </Page>
  );
}
