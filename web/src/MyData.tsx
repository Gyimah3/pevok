import { useRef } from "react";
import { download, type Api } from "./api";
import { Do, useAction } from "./feedback";

/** A candidate's own answers: take a copy, or delete them. */
export function MyData({ api, onDeleted }: { api: Api; onDeleted: () => void }) {
  const { busy, problem, run } = useAction();
  const sure = useRef<HTMLDialogElement>(null);
  return (
    <>
      <div className="row">
        <Do
          work={async () => download("my-answers.json", await api.post<object>("/export"))}
          done="Your answers are downloaded"
          doing="Preparing your copy"
        >
          Download My Answers
        </Do>
        <button className="b g" disabled={busy} onClick={() => sure.current?.showModal()}>
          {busy ? "Deleting" : "Delete My Answers"}
        </button>
      </div>
      <div role="alert">{problem && <p className="bad">{problem}</p>}</div>
      <dialog ref={sure} aria-labelledby="sure">
        <h2 id="sure">Delete your answers for good?</h2>
        <p>
          The company can no longer read them, so it cannot decide from this interview. Copies it
          already downloaded are not deleted. This cannot be undone.
        </p>
        <form method="dialog" className="row">
          <button className="b p">Keep Them</button>
          <button
            className="b g"
            onClick={() =>
              void run(async () => {
                await api.post<null>("/delete");
                onDeleted();
              })
            }
          >
            Delete for Good
          </button>
        </form>
      </dialog>
    </>
  );
}
