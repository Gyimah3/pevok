import { useState, type CSSProperties } from "react";
import { Loading } from "../feedback";
import { Icon, plural, type IconName } from "../parts";
import { People } from "./Candidates";
import { dayOf, useLoad, type Candidate, type Dashboard as Numbers, type Overview } from "./client";
import type { Page as Rows, TemplateRow } from "./client";
import { Requests } from "./Interviews";
import { Choices, Link, Page, Problem } from "./parts";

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
  } = useLoad<Numbers>(`/dashboard?days=${days}&zone=${zone}`);
  const people = useLoad<Rows<Candidate>>("/interviews", true);
  const interviews = useLoad<Rows<TemplateRow>>("/templates");
  const total = data && data.people.finished + data.people.answering + data.people.waiting;
  return (
    <Page path={[["Dashboard"]]}>
      <div className="head">
        <div>
          <h1>Dashboard</h1>
          <p className="m">Everyone you have invited, and what is waiting for you</p>
        </div>
      </div>
      <Problem text={problem} />
      <Requests {...props} />
      {!data ? (
        !problem && (
          <>
            <Loading rows={4} as="four" />
            <Loading rows={2} as="half" tall />
          </>
        )
      ) : (
        <>
          <div className="four">
            <Tile
              icon="people"
              name="To review"
              value={data.decisions.review}
              href="/hire/candidates?show=review"
              waiting={data.decisions.review > 0}
            />
            <Tile icon="chat" name="Open interviews" value={data.open_interviews} />
            <Tile icon="check" name="Finished" value={`${data.people.finished} of ${total}`} />
            <Tile
              icon="clock"
              name="Usual time"
              value={data.usual_minutes === null ? "None yet" : `${data.usual_minutes} min`}
            />
          </div>
          <div className="act">
            <h2>Activity</h2>
            <Choices
              label="Show the last"
              look="seg"
              options={RANGES}
              value={days}
              onChange={setDays}
            />
          </div>
          <div className={`half${fresh ? "" : " old"}`} aria-busy={!fresh}>
            <section className="card box">
              <h2>Interviews finished</h2>
              <Bars days={data.days} of="finished" />
            </section>
            <section className="card box">
              <h2>People invited</h2>
              <Bars days={data.days} of="invited" />
            </section>
          </div>
          <div className="third">
            <section className="card box">
              <h2>Where people are now</h2>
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
            </section>
            <section className="card box">
              <h2>Finished by interview</h2>
              {data.interviews.length ? (
                <Shares rows={data.interviews.map((i) => [i.title, i.finished, i.invited])} />
              ) : (
                <p className="m">Your interviews appear here once you invite someone.</p>
              )}
            </section>
            <section className="card box">
              <h2>What you decided</h2>
              {data.people.finished ? (
                <Shares
                  rows={[
                    ["Moved forward", data.decisions.forward, data.people.finished],
                    ["Not now", data.decisions.not_now, data.people.finished],
                    ["Waiting for you", data.decisions.review, data.people.finished],
                  ]}
                />
              ) : (
                <p className="m">Nobody has finished yet.</p>
              )}
            </section>
          </div>
        </>
      )}
      <section className="card box">
        <div className="over">
          <h2>Recent candidates</h2>
          <Link className="b g" href="/hire/candidates">
            View All
            <Icon name="right" />
          </Link>
        </div>
        {people.data ? (
          people.data.rows.length ? (
            <People rows={people.data.rows.slice(0, 4)} className="rows" />
          ) : (
            <p className="m">Nobody yet. Open an interview to invite someone.</p>
          )
        ) : (
          <Loading rows={3} />
        )}
      </section>
      <section className="card box">
        <div className="over">
          <h2>Recent interviews</h2>
          <Link className="b g" href="/hire/interviews">
            View All
            <Icon name="right" />
          </Link>
        </div>
        {interviews.data ? (
          <div className="rows">
            {interviews.data.rows.slice(0, 3).map((row) => (
              <Link key={row.id} className="per" href={`/hire/interviews/${row.id}`}>
                <span className="sp">
                  <b>{row.title || "Untitled interview"}</b>
                  <small>
                    {plural(row.questions, "question")}, {row.minutes} min
                  </small>
                </span>
                <span className="tag">
                  {row.done + row.invited
                    ? `${row.done} of ${row.done + row.invited} done`
                    : "Draft"}
                </span>
                <Icon name="right" />
              </Link>
            ))}
            {!interviews.data.rows.length && <p className="m">Press New Interview to start.</p>}
          </div>
        ) : (
          <Loading rows={3} />
        )}
      </section>
    </Page>
  );
}

function Tile({
  icon,
  name,
  value,
  href,
  waiting = false,
}: {
  icon: IconName;
  name: string;
  value: string | number;
  href?: string;
  waiting?: boolean;
}) {
  const inside = (
    <>
      <span className="ic">
        <Icon name={icon} />
      </span>
      <span>
        <small>{name}</small>
        <strong>{value}</strong>
      </span>
    </>
  );
  const look = `card stat${waiting ? " wait-for" : ""}`;
  return href ? (
    <Link className={look} href={href}>
      {inside}
    </Link>
  ) : (
    <div className={look}>{inside}</div>
  );
}

/** One bar for each day, or for each week when there are too many days. */
function Bars({ days, of }: { days: Numbers["days"]; of: "finished" | "invited" }) {
  const weekly = days.length > 31;
  const bars: { from: string; count: number }[] = [];
  days.forEach((day, i) => {
    if (!weekly || i % 7 === 0) bars.push({ from: day.day, count: day[of] });
    else bars.at(-1)!.count += day[of];
  });
  const most = Math.max(1, ...bars.map((b) => b.count));
  let step = 1;
  for (let n = 0; most / step > 4; n++) step *= n % 3 === 1 ? 2.5 : 2;
  const top = Math.ceil(most / step) * step;
  const every = Math.ceil(bars.length / 7);
  return (
    <div className="plot">
      {Array.from({ length: top / step + 1 }, (_, i) => (
        <div
          key={i}
          className="y"
          data-n={i * step}
          style={{ bottom: `${((i * step) / top) * 100}%` }}
          aria-hidden="true"
        />
      ))}
      <ol className={`cols ${of}`} aria-label={`People ${of}`}>
        {bars.map(({ from, count }, i) => {
          // The day has no time, so noon keeps it the same day everywhere.
          const day = dayOf(`${from}T12:00`);
          const words = `${count} ${of}, ${weekly ? `week of ${day}` : day}`;
          const edge = i < 2 ? " l" : i > bars.length - 3 ? " r" : "";
          return (
            <li
              key={from}
              className={`col${edge}`}
              tabIndex={count ? 0 : -1}
              aria-label={words}
              data-tip={words}
              style={{ "--h": `${(count / top) * 100}%` } as CSSProperties}
            >
              {count > 0 && <i />}
              {i % every === 0 && <span aria-hidden="true">{day}</span>}
            </li>
          );
        })}
      </ol>
    </div>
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
