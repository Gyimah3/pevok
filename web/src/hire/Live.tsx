import { useMemo } from "react";
import { Loading } from "../feedback";
import { plural } from "../parts";
import { Clock, Steps } from "./Clock";
import { useLoad, type LiveCard, type Page } from "./client";
import "./live.css";
import { Link, None, Page as Frame, Problem } from "./parts";

const LOOK_AGAIN = 4_000;

export function Live() {
  const { data, problem } = useLoad<Pick<Page<LiveCard>, "rows">>("/live", LOOK_AGAIN);
  const since = useMemo(() => Date.now(), [data]);
  const count = data?.rows.length ?? 0;
  return (
    <Frame
      title="Live Interviews"
      about={
        count
          ? `${plural(count, "interview")} ${count === 1 ? "is" : "are"} going on now.`
          : "Interviews that are going on now."
      }
    >
      <Problem text={problem} />
      {!data && !problem && <Loading rows={2} tall as="grid" />}
      {data && !count && (
        <None
          title="Nobody is being interviewed now"
          about="When a candidate starts, their interview appears here by itself."
        />
      )}
      <div className="lives">
        {data?.rows.map((row) => (
          <Card key={row.id} row={row} since={since} />
        ))}
      </div>
    </Frame>
  );
}

function Card({ row, since }: { row: LiveCard; since: number }) {
  const place = `Question ${row.number} of ${row.questions}`;
  const clock = <Clock left={row.left} since={since} running={row.running} />;
  return (
    <article className="card livecard">
      <div className="small" aria-hidden="true">
        <div>
          <div className="top">
            <b>{row.company}</b>
            <span>{place}</span>
          </div>
          <p className="q">{row.question ?? "The next question is on its way"}</p>
          {row.question && row.away === null && (
            <p className="m">
              Answering now
              <i className="caret" />
            </p>
          )}
        </div>
      </div>
      <div className="body">
        <h2>{row.may_watch ? <Link href={`/hire/live/${row.id}`}>{row.name}</Link> : row.name}</h2>
        <p className="s">{row.title}</p>
        <Steps number={row.number} of={row.questions} />
        <div className="foot">
          <span className="s">{place}</span>
          <span className="s">{clock} left</span>
          {row.away !== null ? (
            <span className="tag wait-for">Connection lost</span>
          ) : (
            row.asked_for_person && <span className="tag wait-for">Asked for a person</span>
          )}
        </div>
        {!row.may_watch && (
          <p className="s">Not open for watching, because this candidate was not told about it.</p>
        )}
      </div>
    </article>
  );
}
