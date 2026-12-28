import { useEffect, useMemo, useRef } from "react";
import { Loading } from "../feedback";
import { plural } from "../parts";
import { Clock, Steps } from "./Clock";
import { useLoad, type LiveCard, type Page } from "./client";
import "./live.css";
import { Link, None, Page as Frame, Problem } from "./parts";
import { useInSight, useWatch } from "./useWatch";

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
          ? `${plural(count, "interview")} ${count === 1 ? "is" : "are"} going on now. Candidates can see that you are watching.`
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
  const box = useRef<HTMLElement>(null);
  const page = useRef<HTMLDivElement>(null);
  const [, now] = useWatch(row.id, useInSight(box));
  const open = now.status === "live" ? now.view?.question : null;
  const typed = open && now.typing?.turn === open.turn ? now.typing.text : "";
  useEffect(() => {
    if (page.current) page.current.scrollTop = page.current.scrollHeight;
  }, [typed]);
  const clock = <Clock left={row.left} since={since} running={row.running} />;
  return (
    <article ref={box} className="card livecard">
      <div className="small" aria-hidden="true">
        <div>
          <div className="top">
            <b>{row.company}</b>
            <span>{place}</span>
          </div>
          <p className="q">{open?.text ?? row.question ?? "The next question is on its way"}</p>
          {row.question && row.away === null && (
            <div className={typed ? "typed" : "typed m"} ref={page}>
              {typed || (open ? "Nothing written yet" : "Connecting")}
              {open && <i className="caret" />}
            </div>
          )}
        </div>
      </div>
      <div className="body">
        <h2>
          <Link href={`/hire/live/${row.id}`}>{row.name}</Link>
        </h2>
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
      </div>
    </article>
  );
}
