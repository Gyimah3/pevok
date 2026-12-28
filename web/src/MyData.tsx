import { download, type Api } from "./api";
import { Do } from "./feedback";

/** A candidate's own answers. Only the company can delete them, so it can still read them. */
export function MyData({ api, company }: { api: Api; company: string }) {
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
      </div>
      <p className="s">To have your answers deleted, ask {company}.</p>
    </>
  );
}
