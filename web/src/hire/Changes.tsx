import { useState } from "react";
import { useLoad, when, type Change, type Page } from "./client";
import { Pages } from "./Interviews";
import { Loading } from "../feedback";
import { Link, Page as Frame, Problem } from "./parts";

const SAID: Record<string, string> = {
  interview_made: "made an interview",
  questions_changed: "changed an interview",
  interview_deleted: "deleted a draft",
  invited: "invited a candidate",
  new_link: "made a new link",
  link_ended: "ended a link",
  person_arranged: "arranged a person",
  moved_forward: "decided to move forward",
  not_now: "decided not now",
  exported: "downloaded a copy",
  candidate_deleted: "deleted a candidate",
  employer_invited: "made an employer link for",
  employer_joined: "created an employer account",
  sign_in_reset: "reset a sign-in",
  settings_changed: "changed the settings",
};

const WHO: Record<string, string> = {
  "command line": "Whoever runs Pevok",
};

function said({ by, action }: Change) {
  if (by === "candidate" && action === "candidate_deleted")
    return "The candidate deleted their own answers";
  return `${WHO[by] ?? by} ${SAID[action] ?? action}`;
}

export function Changes() {
  const [after, setAfter] = useState("");
  const { data, problem } = useLoad<Page<Change>>(`/changes${after}`);
  return (
    <Frame path={[["Changes"]]}>
      <div>
        <h1>Change Log</h1>
        <p className="m">
          Who did what. When a candidate is deleted, their name goes from here too.
        </p>
      </div>
      <Problem text={problem} />
      {!data && !problem && <Loading rows={6} />}
      <div className="card people" hidden={!data?.rows.length}>
        {data?.rows.map((row, i) => (
          <div key={i} className="per plain">
            <span className="sp">
              <b>{said(row)}</b>
              <small>
                {row.interview_id && (
                  <>
                    <Link href={`/hire/candidates/${row.interview_id}`}>{row.name}</Link>
                    {row.about && " · "}
                  </>
                )}
                {row.about !== row.by && row.about}
              </small>
            </span>
            <span className="s">{when(row.at)}</span>
          </div>
        ))}
      </div>
      <Pages after={after} next={data?.next ?? null} onMove={setAfter} />
    </Frame>
  );
}
