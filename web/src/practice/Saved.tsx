import { useState } from "react";
import { saveFile } from "../api";
import { Button, Loading, say } from "../feedback";
import { dayOf, type Page as Found } from "../inside/load";
import {
  Dialog,
  Do,
  Find,
  go,
  Link,
  Page,
  Pages,
  Pickr,
  Problem,
  useRun,
  useSettled,
} from "../inside/parts";
import { ANY_KIND, api, pageOf, start, useLoad, type Saved } from "./client";

export function SavedAnswers() {
  const [after, setAfter] = useState("");
  const [find, setFind] = useState("");
  const [kind, setKind] = useState("");
  const words = useSettled(find.trim());
  const filter = new URLSearchParams({ find: words, ...(kind && { kind }) });
  const {
    data: fresh,
    last: data,
    problem,
    load,
  } = useLoad<Found<Saved>>(`/saved?${filter}${after.replace("?", "&")}`);
  const filtered = words !== "" || kind !== "";
  const empty = fresh?.rows.length === 0 && !after;
  return (
    <Page path={[["Saved"]]}>
      <div className="head">
        <h1>Saved answers</h1>
        {!!data?.rows.length && (
          <Do
            doing="Preparing"
            done="Saved answers downloaded"
            work={async () => {
              const all = await api.get<{ saved_answers: Saved[] }>("/data");
              saveFile("pevok-saved-answers.txt", asText(all.saved_answers), "text/plain");
            }}
          >
            Download All
          </Do>
        )}
      </div>
      {(!empty || filtered) && (
        <div className="bar2">
          <Find
            label="Search saved answers"
            value={find}
            onChange={(next) => {
              setFind(next);
              setAfter("");
            }}
          />
          <Pickr
            label="Kind"
            value={kind}
            options={ANY_KIND}
            onChange={(next) => {
              setKind(next);
              setAfter("");
            }}
          />
        </div>
      )}
      <Problem text={problem} />
      {!data && !problem && <Loading rows={3} tall />}
      {empty &&
        (filtered ? (
          <div className="card none">
            <h2>No saved answer matches</h2>
            <button
              className="b"
              onClick={() => {
                setFind("");
                setKind("");
              }}
            >
              Clear Search and Filters
            </button>
          </div>
        ) : (
          <div className="card none">
            <h2>Nothing saved yet</h2>
            <p className="m">Save a good answer from any practice and it waits for you here.</p>
            <Link className="b" href="/practice/progress">
              Open My Practices
            </Link>
          </div>
        ))}
      {data && !empty && (
        <div className={`stack${fresh ? "" : " old"}`} aria-busy={!fresh}>
          {data.rows.map((saved) => (
            <One key={saved.id} saved={saved} onChange={load} />
          ))}
        </div>
      )}
      <Pages after={after} next={fresh?.next ?? null} onMove={setAfter} />
    </Page>
  );
}

const asText = (rows: Saved[]) =>
  rows
    .map((row) => [row.question, row.text, ...(row.note ? [`Note: ${row.note}`] : [])].join("\n\n"))
    .join("\n\n\n") + "\n";

function One({ saved, onChange }: { saved: Saved; onChange: () => Promise<void> }) {
  const [doing, setDoing] = useState<"edit" | "note" | "remove" | null>(null);
  const { busy, problem, run } = useRun();
  const [text, setText] = useState(saved.text);
  const [note, setNote] = useState(saved.note);
  const close = () => setDoing(null);
  const begin = (what: "edit" | "note") => {
    setText(saved.text);
    setNote(saved.note);
    setDoing(what);
  };
  return (
    <article className="card sec sv">
      <div className="over">
        <h2>{saved.question}</h2>
        <span className="tag li">{saved.skill}</span>
      </div>
      {doing === "edit" || doing === "note" ? (
        <form
          className="stack tight"
          onSubmit={(event) => {
            event.preventDefault();
            void run(async () => {
              await api.put(`/saved/${saved.id}`, { text, note });
              await onChange();
            }).then((worked) => {
              if (!worked) return;
              say(doing === "edit" ? "Answer changed" : "Note saved");
              close();
            });
          }}
        >
          {doing === "edit" ? (
            <label className="f">
              Your answer
              <textarea
                rows={5}
                maxLength={20_000}
                required
                autoFocus
                value={text}
                onChange={(e) => setText(e.target.value)}
              />
            </label>
          ) : (
            <label className="f">
              Note to yourself
              <input
                maxLength={200}
                autoComplete="off"
                autoFocus
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
            </label>
          )}
          <Problem text={problem} />
          <div className="row">
            <Button className="b p" busy={busy} disabled={!text.trim()} doing="Saving">
              {doing === "edit" ? "Save Changes" : "Save Note"}
            </Button>
            <button type="button" className="b g" onClick={close}>
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <>
          <p className="m words">{saved.text}</p>
          {saved.note && <p className="nt">{saved.note}</p>}
          <div className="row acts">
            <Do
              className="b g"
              doing="Starting"
              work={async () =>
                go(pageOf(await start({ title: "From memory", question_ids: [saved.question_id] })))
              }
            >
              Practise From Memory
            </Do>
            <button className="b g" onClick={() => begin("edit")}>
              Edit
            </button>
            <button className="b g" onClick={() => begin("note")}>
              {saved.note ? "Change Note" : "Add Note"}
            </button>
            <Do
              className="b g"
              doing="Copying"
              done="Answer copied"
              work={() => navigator.clipboard.writeText(saved.text)}
            >
              Copy
            </Do>
            <button className="b g" onClick={() => setDoing("remove")}>
              Remove
            </button>
            <span className="sp" />
            <small>Saved {dayOf(saved.saved_at)}</small>
          </div>
        </>
      )}
      {doing === "remove" && (
        <Dialog title="Remove this saved answer?" onClose={close}>
          <p>Any changes you made to it here go for good.</p>
          <div className="row">
            <Do
              className="b p"
              doing="Removing"
              done="Removed"
              work={async () => {
                await api.remove(`/saved/${saved.id}`);
                await onChange();
              }}
            >
              Remove Answer
            </Do>
            <button className="b g" onClick={close}>
              Keep It
            </button>
          </div>
        </Dialog>
      )}
    </article>
  );
}
