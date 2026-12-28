import { useState } from "react";
import { useLoad, when, type Change, type Page } from "./client";
import { Loading } from "../feedback";
import { Link, None, Page as Frame, Pages, Problem } from "./parts";

const SAID: Record<string, string> = {
  interview_made: "Made an interview",
  questions_changed: "Changed an interview",
  interview_deleted: "Deleted a draft",
  invited: "Invited a candidate",
  new_link: "Made a new link",
  link_ended: "Ended a link",
  person_arranged: "Arranged a person",
  moved_forward: "Decided to move forward",
  not_now: "Decided not now",
  exported: "Downloaded a copy",
  candidate_deleted: "Deleted a candidate",
  employer_invited: "Made an employer link",
  employer_joined: "Created an employer account",
  sign_in_reset: "Reset a sign-in",
  settings_changed: "Changed the settings",
  watched: "Watched an interview",
  hint_sent: "Sent the AI a hint",
};

const WHO: Record<string, string> = {
  candidate: "The candidate",
  "command line": "Whoever runs Pevok",
};
const who = ({ by }: Change) => WHO[by] ?? by;

/** Who or what it was done to. Empty when that is only the person who did it. */
function About({ row }: { row: Change }) {
  const about = row.about !== row.by && row.about;
  return (
    <>
      {row.interview_id && (
        <Link href={`/hire/candidates/${row.interview_id}`}>{row.name ?? "Candidate"}</Link>
      )}
      {row.interview_id && about && ", "}
      {about}
    </>
  );
}

export function Changes() {
  const [after, setAfter] = useState("");
  const { data, problem } = useLoad<Page<Change>>(`/changes${after}`);
  return (
    <Frame
      title="Changes"
      about="Who did what. When a candidate is deleted, their name goes from here too."
    >
      <Problem text={problem} />
      {!data && !problem && <Loading rows={6} as="list" />}
      {data?.rows.length === 0 && (
        <None title="Nothing yet" about="Every invitation, change and decision will appear here." />
      )}
      {!!data?.rows.length && (
        <div className="card table low">
          <table>
            <thead>
              <tr>
                <th>What</th>
                <th className="desk">About</th>
                <th className="desk">Who</th>
                <th className="n">When</th>
              </tr>
            </thead>
            <tbody>
              {data.rows.map((row, i) => (
                <tr key={i}>
                  <td>
                    <b>{SAID[row.action] ?? row.action}</b>
                    <small className="thin">
                      <About row={row} />
                    </small>
                    <small className="thin">{who(row)}</small>
                  </td>
                  <td className="desk">
                    <About row={row} />
                  </td>
                  <td className="desk">{who(row)}</td>
                  <td className="n">{when(row.at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Pages after={after} next={data?.next ?? null} onMove={setAfter} />
    </Frame>
  );
}
