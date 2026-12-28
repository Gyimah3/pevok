import { useEffect, useState, type ReactNode } from "react";
import { explain, Refused } from "../api";
import { Loading } from "../feedback";
import { noticeSignOut } from "../inside/load";
import { Link, Page, Problem } from "../inside/parts";
import { api, type Practice } from "./client";
import { Record } from "./Record";
import { Room } from "./Room";

/** One practice: the room while it is open, then what was said. */
export function One({ id, children }: { id: string; children: (page: ReactNode) => ReactNode }) {
  const [practice, setPractice] = useState<Practice | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    api
      .get<Practice>(`/practices/${id}`)
      .catch(noticeSignOut)
      .then(setPractice, (error: unknown) =>
        setProblem(
          error instanceof Refused && error.code === "not_found"
            ? "This practice does not exist any more."
            : explain(error),
        ),
      );
  }, [id]);
  if (practice?.state === "open") return <Room practice={practice} onChange={setPractice} />;
  if (practice) return children(<Record practice={practice} onChange={setPractice} />);
  return children(
    <Page path={[["Progress", "/practice/progress"], ["Practice"]]}>
      <Problem text={problem} />
      {problem ? (
        <div>
          <Link className="b" href="/practice">
            Go Home
          </Link>
        </div>
      ) : (
        <Loading rows={3} tall />
      )}
    </Page>,
  );
}
