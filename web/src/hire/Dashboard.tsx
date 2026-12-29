import { useState, type ReactNode } from "react";
import { Loading } from "../feedback";
import { Chart } from "../inside/Chart";
import { People, useCandidates } from "./Candidates";
import { dayOf, useLoad, type Candidate, type Dashboard as Numbers, type Overview } from "./client";
import type { Page as Rows, TemplateRow } from "./client";
import { Requests, Table, useInterviews } from "./Interviews";
import { Choices, Link, None, Page, Problem, Section } from "./parts";

const RANGES = [
  [7, "7 days"],
  [30, "30 days"],
  [91, "3 months"],
] as const;
const zone = encodeURIComponent(Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC");

export function Dashboard(props: { overview: Overview | null; onChange: () => void }) {
  const [days, setDays] = useState<number>(30);
  const {
    last: data,
    data: fresh,
    problem,
    load,
  } = useLoad<Numbers>(`/dashboard?days=${days}&zone=${zone}`);
  const people = useLoad<Rows<Candidate>>("/interviews", true);
  const interviews = useLoad<Rows<TemplateRow>>("/templates");
  const changed = () => {
    for (const again of [load, people.load, interviews.load]) void again();
    props.onChange();
  };
  const candidate = useCandidates({ onChange: changed });
  const interview = useInterviews(changed);
  const total = data && data.people.finished + data.people.answering + data.people.waiting;
  return (
    <Page title="Dashboard" about="Who is waiting for you, and what happened lately.">
      <Problem text={problem} />
      <Requests overview={props.overview} onChange={changed} />
      {!data ? (
        !problem && (
          <>
            <Loading rows={1} />
            <Loading rows={2} as="half" />
          </>
        )
      ) : (
        <>
          <div className="card four">
            <Link href="/hire/candidates?show=review">
              <small>To review</small>
              <b>{data.decisions.review}</b>
            </Link>
            <Figure name="Open interviews" value={data.open_interviews} />
            <Figure name="Finished" value={`${data.people.finished} of ${total}`} />
            <Figure
              name="Usual time"
              value={data.usual_minutes === null ? "None yet" : `${data.usual_minutes} min`}
            />
          </div>
          <Section
            title="Activity"
            side={
              <Choices
                label="Show the last"
                look="seg"
                options={RANGES}
                value={days}
                onChange={setDays}
              />
            }
          >
            <div className={`half${fresh ? "" : " old"}`} aria-busy={!fresh}>
              <Panel title="Interviews finished">
                <Bars days={data.days} of="finished" />
              </Panel>
              <Panel title="People invited">
                <Bars days={data.days} of="invited" />
              </Panel>
            </div>
          </Section>
          <div className="third">
            <Panel title="Where people are now">
              {total ? (
                <Ring
                  parts={[
                    ["Finished", data.people.finished, "var(--s1)"],
                    ["Answering", data.people.answering, "var(--s2)"],
                    ["Not started", data.people.waiting, "var(--s0)"],
                  ]}
                />
              ) : (
                <p className="m">Nobody invited yet.</p>
              )}
            </Panel>
            <Panel title="Finished by interview">
              {data.interviews.length ? (
                <Shares rows={data.interviews.map((i) => [i.title, i.finished, i.invited])} />
              ) : (
                <p className="m">Your interviews appear here once you invite someone.</p>
              )}
            </Panel>
            <Panel title="What you decided">
              {data.people.finished ? (
                <Shares
                  rows={[
                    ["Moved forward", data.decisions.forward, data.people.finished],
                    ["Turned down", data.decisions.not_now, data.people.finished],
                    ["Waiting for you", data.decisions.review, data.people.finished],
                  ]}
                />
              ) : (
                <p className="m">Nobody has finished yet.</p>
              )}
            </Panel>
          </div>
        </>
      )}
      <Section title="Recent candidates" side={<ViewAll of="candidates" />}>
        <Problem text={people.problem} />
        {!people.data && !people.problem && <Loading rows={4} as="list" />}
        {people.data?.rows.length === 0 && (
          <None title="Nobody yet" about="Open an interview to invite someone." />
        )}
        {!!people.data?.rows.length && (
          <People rows={people.data.rows.slice(0, 4)} items={candidate.items} />
        )}
      </Section>
      <Section title="Recent interviews" side={<ViewAll of="interviews" />}>
        <Problem text={interviews.problem} />
        {!interviews.data && !interviews.problem && <Loading rows={3} as="list" />}
        {interviews.data?.rows.length === 0 && (
          <None title="No interviews yet" about="Press New Interview to start." />
        )}
        {!!interviews.data?.rows.length && (
          <Table rows={interviews.data.rows.slice(0, 3)} items={interview.items} />
        )}
      </Section>
      {candidate.dialogs}
      {interview.dialogs}
    </Page>
  );
}

const ViewAll = ({ of }: { of: "candidates" | "interviews" }) => (
  <Link className="b" href={`/hire/${of}`} aria-label={`View All ${of}`}>
    View All
  </Link>
);

const Figure = ({ name, value }: { name: string; value: string | number }) => (
  <div>
    <small>{name}</small>
    <b>{value}</b>
  </div>
);

const Panel = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="card pad">
    <h3>{title}</h3>
    {children}
  </section>
);

/** One bar for each day, or for each week when there are too many days. */
function Bars({ days, of }: { days: Numbers["days"]; of: "finished" | "invited" }) {
  const weekly = days.length > 31;
  const bars: { from: string; count: number }[] = [];
  days.forEach((day, i) => {
    if (!weekly || i % 7 === 0) bars.push({ from: day.day, count: day[of] });
    else bars.at(-1)!.count += day[of];
  });
  return (
    <Chart
      name={`People ${of}`}
      look={of}
      bars={bars.map(({ from, count }) => {
        // The day has no time, so noon keeps it the same day everywhere.
        const day = dayOf(`${from}T12:00`);
        return { count, below: day, words: `${count} ${of}, ${weekly ? `week of ${day}` : day}` };
      })}
    />
  );
}

const ROUND = 2 * Math.PI * 42;

function Ring({ parts }: { parts: [name: string, count: number, colour: string][] }) {
  const total = parts.reduce((sum, [, count]) => sum + count, 0);
  let before = 0;
  return (
    <>
      <div className="ring">
        <svg viewBox="0 0 100 100" aria-hidden="true">
          {parts.map(([name, count, colour]) => {
            const length = (count / total) * ROUND;
            const start = before;
            before += length;
            if (!count) return null;
            const gap = count === total ? 0 : 1.2;
            return (
              <circle
                key={name}
                cx="50"
                cy="50"
                r="42"
                stroke={colour}
                strokeWidth="8"
                strokeLinecap="butt"
                strokeDasharray={`${Math.max(length - gap, 1)} ${ROUND}`}
                strokeDashoffset={-start}
              />
            );
          })}
        </svg>
        <div>
          <strong>{total}</strong>
          <small>{total === 1 ? "person" : "people"}</small>
        </div>
      </div>
      <div className="key">
        {parts.map(([name, count, colour]) => (
          <span key={name}>
            <i style={{ background: colour }} />
            {name} <b>{count}</b>
          </span>
        ))}
      </div>
    </>
  );
}

function Shares({ rows }: { rows: [name: string, part: number, whole: number][] }) {
  return (
    <div className="shares">
      {rows.map(([name, part, whole], i) => (
        <div key={i}>
          <p>
            <span>{name}</span>
            <span>
              {part} of {whole}
            </span>
          </p>
          <div className="track">
            <i style={{ width: `${(part / whole) * 100}%` }} />
          </div>
        </div>
      ))}
    </div>
  );
}
